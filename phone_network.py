"""PhoneROS wireless targets. Only a selected endpoint is contacted, never a subnet."""
from dataclasses import dataclass
import hashlib
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile

PORT = 49200
LABEL = {'tailscale': 'Tailscale', 'wifi': 'Wi-Fi', 'usb': 'USB', 'host': 'TCP'}
SETTINGS = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config') / 'phoneros-3d' / 'connections.json'
LAN = tuple(IPv4Network(s) for s in ['10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'])


def private_ip(value):
    try:
        return isinstance(value, str) and any(IPv4Address(value) in net for net in LAN)
    except ValueError:
        return False


def _json(command):
    try:
        proc = subprocess.run(command, capture_output=True, text=True, check=True, timeout=3)
        return json.loads(proc.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def local_route(address):
    if not private_ip(address):
        return False
    routes = _json(['ip', '-j', '-4', 'route', 'get', address])
    if not routes:
        return False
    route = routes[0]
    return bool(route.get('dev') and route['dev'] not in ('lo','tailscale0') and
                not route.get('gateway') and route.get('type') != 'local')


@dataclass(frozen=True)
class Peer:
    node: str
    address: str
    name: str
    online: bool
    lan: str = ''

    @property
    def label(self):
        return f'{self.name}   ·   {self.address}' + ('' if self.online else '   ·   オフライン')


def iphones():
    """Read the local client’s peer inventory, excluding shared and foreign devices."""
    state = _json(['tailscale', 'status', '--json'])
    if not state or state.get('BackendState') != 'Running':
        return []
    owner = (state.get('Self') or {}).get('UserID')
    result = []
    for peer in (state.get('Peer') or {}).values():
        if not owner or peer.get('UserID') != owner or peer.get('OS','').lower() != 'ios':
            continue
        node = peer.get('ID')
        address = next((ip for ip in (peer.get('TailscaleIPs') or []) if '.' in ip), '')
        try:
            if not node or IPv4Address(address) not in IPv4Network('100.64.0.0/10'):
                continue
        except ValueError:
            continue
        token = hashlib.sha256(('PhoneROS node: '+node).encode()).hexdigest()
        name = (peer.get('DNSName') or '').split('.')[0] or peer.get('HostName') or 'iPhone'
        direct = (peer.get('CurAddr') or '').rpartition(':')[0]
        lan = direct if peer.get('Online') and local_route(direct) else ''
        result.append(Peer(token, address, name, bool(peer.get('Online')), lan))
    return sorted(result,key=lambda p:(not p.online,p.name))


def profile():
    try:
        data = json.loads(SETTINGS.read_text())
        if not isinstance(data,dict) or not all(isinstance(data.get(k),str) and
                re.fullmatch('[a-f0-9]{64}',data[k]) for k in ('node','device')):
            return {}
        return {'node':data['node'], 'device':data['device'],
                'wifi':data.get('wifi') if private_ip(data.get('wifi')) else ''}
    except (OSError, ValueError):
        return {}


def register(peer, device, lan=''):
    """Record opaque references only. The actual key stays in Secret Service."""
    if not all(re.fullmatch('[a-f0-9]{64}',v) for v in (peer.node,device)):
        raise ValueError('Invalid pairing reference')
    if lan and not private_ip(lan):
        raise ValueError('Invalid Wi-Fi address')
    SETTINGS.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=SETTINGS.parent,delete=False) as temp:
        json.dump(dict(node=peer.node,device=device,wifi=lan),temp)
        temp.write('\n')
    os.replace(temp.name, SETTINGS)


def preferred(peers, bound):
    matched = next((p for p in peers if p.node==bound.get('node')),None)
    if matched:
        return matched
    return peers[0] if len(peers)==1 and not bound else None


@dataclass(frozen=True)
class Target:
    mode: str
    address: str
    node: str = ''
    device: str = ''

    @property
    def label(self):
        return LABEL[self.mode]

    def open(self):
        address = self.address
        if self.mode=='tailscale':
            # Match the same Tailscale node on every retry, even after a peer/IP change.
            peer = next((p for p in iphones() if p.node==self.node),None)
            if not peer:
                raise ConnectionError('Tailscale で選択した iPhone が見つかりません。')
            address = peer.address
            route = _json(['ip','-j','-4','route','get',address])
            if not route or route[0].get('dev') != 'tailscale0':
                raise ConnectionError('Tailscale の接続を確認してください。')
        elif self.mode=='wifi' and not local_route(address):
            raise ConnectionError('同じ LAN で iPhone の Wi-Fi アドレスを確認してください。')
        return socket.create_connection((address, PORT), timeout=6)


def resolve(mode, address='', *, peers=None):
    if mode=='host':
        # Backwards compatible manual endpoint, never tied to a stored USB key.
        return Target('host',address)
    bound=profile()
    if peers is None:
        peers=iphones() if mode=='tailscale' or not address else []
    match=preferred(peers,bound)
    if mode=='tailscale':
        if address:
            candidates=[p for p in peers if address in (p.address,p.name,p.node)]
            match=candidates[0] if len(candidates)==1 else None
        if not match:
            raise ValueError('Tailscale で同じアカウントの iPhone を選択してください。')
        device=bound.get('device','') if match.node==bound.get('node') else ''
        return Target('tailscale',match.address,match.node,device)
    if mode!='wifi':
        raise ValueError('接続方法を選択してください。')
    direct=match.lan if match and match.node==bound.get('node') else ''
    address=address or direct or bound.get('wifi','')
    if not private_ip(address):
        raise ValueError('iPhone の Wi-Fi 用 IPv4 アドレスを入力してください。')
    if not local_route(address):
        raise ValueError("Wi-Fi では同じ LAN にある iPhone のアドレスを指定してください。")
    # A DHCP address can be reassigned. Never use it to retrieve a stored key.
    return Target('wifi',address)
