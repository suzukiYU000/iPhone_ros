"""Loopback-only smoke test for both transports and the in-view switching flow."""
import base64
from contextlib import redirect_stdout
import hmac
import io
import json
from pathlib import Path
import runpy
import secrets
import socket
import sys
import tempfile
import threading
import time
import uuid
from unittest.mock import patch

archive = str(Path(__file__).resolve().parents[1] / 'build' / 'PhoneROS-3D.zip')
sys.path.insert(0,archive)
import bridge, connect_window, example3d, network_window, phone_network as net, receiver3d

key=secrets.token_hex(10).upper()
tag='1'*64
peer=net.Peer('2'*64,'100.77.88.99','test-phone',True,'192.168.1.81')
other=net.Peer('3'*64,'100.77.88.98','other-phone',True,'192.168.1.82')
jpg,depth=example3d.sample()
verified=[]
names=[]
failures=[]

with tempfile.TemporaryDirectory() as root, patch.object(net,'SETTINGS',Path(root)/'state.json'), \
     patch.object(net,'iphones',return_value=[peer,other]), patch.object(net,'local_route',return_value=True):
    net.register(peer,tag,peer.lan)
    assert key not in net.SETTINGS.read_text()
    assert net.SETTINGS.stat().st_mode & 0o077 == 0
    assert net.resolve('tailscale').device==tag
    assert net.resolve('tailscale',other.address).device==''
    assert net.resolve('host',peer.address).device==''
    assert net.resolve('wifi').device==''
    assert net.resolve('wifi',other.lan).device==''
    for x in ('127.0.0.1','224.0.0.1','100.77.88.99','localhost','192.168.1.81:49200'):
        try: net.resolve('wifi',x)
        except ValueError: pass
        else: raise AssertionError('invalid Wi-Fi destination accepted')
    with patch.object(net,'_json',return_value=[{'dev':'eth0'}]):
        try: net.resolve('tailscale').open()
        except (ConnectionError, ValueError): pass
        else: raise AssertionError('unexpected route')
    active=net.resolve('tailscale')
    with patch.object(net,'iphones',return_value=[other]):
        try: active.open()
        except (ConnectionError, ValueError): pass
        else: raise AssertionError('substituted peer accepted')

    with socket.socket() as server:
        server.bind(('127.0.0.1',0))
        server.listen()
        server.settimeout(8)
        def simulate():
            try:
                for _ in range(2):
                    conn,_=server.accept()
                    with conn,conn.makefile('rb') as f:
                        conn.settimeout(4)
                        nonce=str(uuid.uuid4()).encode()
                        conn.sendall(nonce+b'\n')
                        assert f.readline().strip()==base64.b64encode(hmac.digest(key.encode(),nonce,'sha256'))
                        conn.sendall(b'["hello",1,[1]]\n')
                        try:
                            for j in range(25):
                                conn.sendall(b''.join((json.dumps(packet)+'\n').encode() for packet in
                                    (['jpeg',float(j),jpg],['depth',float(j),depth])))
                                time.sleep(.095)
                        except (ConnectionError, ValueError): pass
            except Exception as exc:
                failures.append(exc)

        thread=threading.Thread(target=simulate,daemon=True)
        thread.start()
        real_dial=socket.create_connection
        def dial(endpoint,timeout):
            names.append(endpoint)
            return real_dial(server.getsockname(),timeout=timeout)
        class Picker(network_window.Chooser):
            def __init__(self,*a,**kw):
                super().__init__(*a,**kw)
                self.root.attributes('-alpha',0)
                self.root.after(80,self.run_pick)
            def run_pick(self):
                self.buttons['usb'].invoke()
                self.buttons['wifi'].invoke()
                self.address.set('bad')
                self.submit()
                assert self.result is None
                self.address.set(peer.lan)
                if not verified:
                    self.buttons['tailscale'].invoke()
                self.go.invoke()
        class Window(receiver3d.Viewer):
            def __init__(self,*a,**kw):
                super().__init__(*a,**kw)
                self.root.attributes('-alpha',0)
                self.root.after(1650,self.finish)
            def finish(self):
                assert self.cloud and self.cloud.count==49152 and 'Hz' in self.status['text']
                verified.append(self.root.title())
                if len(verified)==1: self.switch()
                else: self.close()
        log=io.StringIO()
        with patch.object(net,'_json',return_value=[{'dev':'tailscale0'}]), \
             patch('socket.create_connection',side_effect=dial), \
             patch.object(receiver3d,'Viewer',Window), patch.object(network_window,'Chooser',Picker), \
             patch.object(connect_window,'ask',return_value=key) as prompt, \
             patch('phone_keys.lookup',side_effect=lambda token: key if token==tag else None), \
             patch('phone_usb.probe',side_effect=AssertionError('unexpected USB request')), \
             patch.object(sys,'argv',[archive,'--gui']), redirect_stdout(log):
            try: runpy.run_path(archive,run_name='__main__')
            except SystemExit as stop: assert stop.code==0,stop
        thread.join(4)
        assert not thread.is_alive() and not failures,failures
        assert key not in log.getvalue()
        assert names==[(peer.address,49200),(peer.lan,49200)],names
        assert len(verified)==2 and 'Tailscale' in verified[0] and 'Wi-Fi' in verified[1],verified
        prompt.assert_called_once_with(None,transport='Wi-Fi')
        print('Tailscale → Wi-Fi GUI switch, loopback auth & RGB-D, peer and route safeguards: OK')

# A transient Tailscale failure must not trigger Wi-Fi or USB access.
from types import SimpleNamespace
receiver=receiver3d.Receiver(SimpleNamespace(target=active,ros=False,legacy_rear=False))
sock_a,sock_b=socket.socketpair()
def resumed(name,port,secret,*args,**kwargs):
    assert name=='Tailscale' and port==49200 and secret==key
    assert kwargs['require_uuid'] and kwargs['connection'] is sock_a
    receiver.stop.set()
with sock_a, sock_b, patch.object(net.Target,'open',side_effect=[ConnectionRefusedError(),sock_a]) as called, \
     patch.object(receiver.stop,'wait',return_value=False), patch.object(bridge,'stream',side_effect=resumed), \
     patch('phone_usb.connect',side_effect=AssertionError('USB fallback')), redirect_stdout(io.StringIO()):
    receiver.worker(key)
    assert not receiver.error and called.call_count==2 and receiver.done()
print('Automatic reconnect stays on Tailscale: OK')

# A new installation must explicitly opt into reusing its USB credential.
import phone_keys
with tempfile.TemporaryDirectory() as root, patch.object(net,'SETTINGS',Path(root)/'state.json'), \
     patch.object(net,'iphones',return_value=[peer,other]), patch('phone_usb.usb_device',return_value=(1,tag)), \
     patch.object(phone_keys,'lookup',return_value=key), redirect_stdout(io.StringIO()):
    try: phone_keys.pair_tailscale('')
    except SystemExit: pass
    else: raise AssertionError('ambiguous pairing accepted')
    with patch('builtins.input',return_value='n'):
        assert phone_keys.pair_tailscale(peer.address)==0 and not net.SETTINGS.exists()
    with patch('builtins.input',return_value='yes'):
        assert phone_keys.pair_tailscale(peer.name)==0 and net.resolve('tailscale').device==tag
    assert key not in net.SETTINGS.read_text()
    assert net.resolve('wifi',peer.lan).device==''
    with patch.object(net,'local_route',return_value=False):
        try: net.resolve('wifi',peer.lan).open()
        except (ConnectionError, ValueError): pass
        else: raise AssertionError('non-LAN Wifi route accepted')
print('Explicit USB pairing, private key storage and LAN route checks: OK')
