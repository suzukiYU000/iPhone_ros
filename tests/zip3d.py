from pathlib import Path
import tempfile
BASE=Path(__file__).resolve().parents[1]
import base64,hmac,io,json,plistlib,runpy,secrets,socket,subprocess,sys,tempfile,threading,time,uuid
from unittest.mock import patch
from contextlib import redirect_stdout
archive=str(BASE/'build'/'PhoneROS-3D.zip')
sys.path.insert(0,archive)
import receiver3d, phone_usb, example3d, connect_window

def check(*argv, stored=False):
    demo='--demo' in argv
    desktop='--gui' in argv
    verified=[]
    saved=receiver3d.Viewer
    class TestWindow(saved):
        def __init__(self,*a,**kw):
            super().__init__(*a,**kw)
            self.root.attributes("-alpha",0)
            self.root.after(1900, self.finish)
        def finish(self):
            if not self.cloud or not hasattr(self,'image'):
                self.close()
                return
            if demo:
                assert 'テストデータ' in self.status['text']
                assert self.image.width() > 0 and self.image.height() > 0
            else:
                assert 'Hz' in self.status['text']
            verified.append(self.cloud.count)
            self.close()
    out=io.StringIO()
    with patch('phone_keys.lookup',return_value=key if stored else None) as saved_key, patch.object(connect_window, 'ask',side_effect=[key]) as ask, patch('getpass.getpass',return_value=' '.join(key[i:i+4] for i in range(0,20,4))) as prompt, patch.object(receiver3d,'Viewer',TestWindow),patch('sys.argv',[archive,*argv]),redirect_stdout(out):
        try:
            runpy.run_path(archive,run_name='__main__')
        except SystemExit as exc:
            assert exc.code==0,exc
    assert verified==[49152],verified
    assert prompt.call_count==int(not demo and not desktop and not stored)
    assert ask.call_count==int(desktop and not stored)
    if demo:
        saved_key.assert_not_called()
    else:
        import hashlib
        saved_key.assert_called_once_with(hashlib.sha256(('PhoneROS USB: '+serial.upper()).encode()).hexdigest())
    text=out.getvalue()
    assert key not in text and serial not in text
    assert demo or ('Connected USB' in text and 'rgbd' in text and 'Hz' in text)
    print('zipapp entry point + real window: offline test passed' if demo else ('stored key ' if stored else 'manual key ')+('GUI' if desktop else 'CLI')+' + mocked usbmuxd + window + live updates passed')
key=secrets.token_hex(10).upper()
serial='mock_serial'
check('--demo')
jpg,depth=example3d.sample()
for legacy, desktop, stored in [(False,True,True),(False,False,True),(False,True,False),(True,False,False)]:
  if legacy:
    del jpg[6]
  with tempfile.TemporaryDirectory() as t, socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as daemon:
    phone_usb.PATH=t+'/mux'
    daemon.bind(phone_usb.PATH)
    daemon.listen()
    daemon.settimeout(8)
    def handle():
        for attempt in range(2):
            for kind in ('ListDevices','Connect'):
                conn,_=daemon.accept()
                with conn:
                    conn.settimeout(8)
                    n,_,_,tag=phone_usb.HEADER.unpack(phone_usb._read(conn,16))
                    request=plistlib.loads(phone_usb._read(conn,n-16))
                    assert request['MessageType']==kind
                    nonce=str(uuid.uuid4()).encode()
                    if kind=='ListDevices':
                        answer={'DeviceList':[{'DeviceID':9,'Properties':{'SerialNumber':serial,'ConnectionType':'USB'}}]}
                    else:
                        assert socket.ntohs(request['PortNumber'])==49200 and request['DeviceID']==9
                        answer={'MessageType':'Result','Number':0}
                    body=plistlib.dumps(answer)
                    packet=phone_usb.HEADER.pack(len(body)+16,1,8,tag)+body
                    if kind=='Connect': packet+=nonce+b'\n'
                    conn.sendall(packet[:9])
                    conn.sendall(packet[9:])
                    if kind=='Connect':
                        with conn.makefile('rb') as f:
                            if attempt==0:
                                assert not f.readline()
                                continue
                            assert f.readline().strip()==base64.b64encode(hmac.digest(key.encode(),nonce,'sha256'))
                            conn.sendall(b'["hello",1,[1]]\n')
                            try:
                                for idx in range(23):
                                    raw=b''.join((json.dumps(x)+'\n').encode() for x in [
                                        ['jpeg',float(idx),jpg],['depth',float(idx),depth]])
                                    conn.sendall(raw)
                                    time.sleep(.105)
                            except ConnectionError:
                                pass
    worker=threading.Thread(target=handle,daemon=True)
    worker.start()
    check(*(['--legacy-rear'] if legacy else ['--gui','--usb'] if desktop else []), stored=stored)
    worker.join(4)
    assert not worker.is_alive()
