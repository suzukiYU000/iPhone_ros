"""Only the local usbmuxd socket and a single USB-connected iPhone on port 49200."""
import hashlib
import plistlib
import socket
import struct
import uuid
from xml.parsers.expat import ExpatError

PATH = '/var/run/usbmuxd'
HEADER = struct.Struct('<IIII')


def _read(s, size):
    data = bytearray()
    while len(data) < size:
        block = s.recv(size-len(data))
        if not block:
            raise ConnectionError('usbmuxd からの応答が途中で切れました。')
        data.extend(block)
    return bytes(data)


def _request(s, message, **options):
    data = plistlib.dumps(dict(MessageType=message,ProgName='PhoneROS',**options))
    s.sendall(HEADER.pack(len(data)+HEADER.size,1,8,1)+data)
    n,version,kind,tag = HEADER.unpack(_read(s,HEADER.size))
    if not HEADER.size < n <= 1024*1024 or (version,kind,tag) != (1,8,1):
        raise ConnectionError('usbmuxd の応答形式エラー')
    # Read exactly the plist: the TCP challenge may follow in the same packet.
    try:
        result = plistlib.loads(_read(s,n-HEADER.size))
    except (ValueError,ExpatError,plistlib.InvalidFileException):
        raise ConnectionError('usbmuxd の応答を解析できません。') from None
    if not isinstance(result,dict):
        raise ConnectionError('usbmuxd の応答が不正です。')
    return result


def usb_device():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listing:
        listing.settimeout(4)
        listing.connect(PATH)
        devices = _request(listing,'ListDevices').get('DeviceList')
    if not isinstance(devices,list):
        raise ConnectionError('usbmuxd が端末一覧を返しませんでした。')
    usb = [d for d in devices if d.get('Properties',{}).get('ConnectionType') == 'USB']
    if not usb:
        raise ConnectionError('USB端末が0台です。iPhoneをロック解除し、USBを挿し直してください。')
    if len(usb) != 1 or not isinstance(usb[0].get('DeviceID'),int):
        raise ConnectionError('対象のiPhoneをUSBで1台だけ接続してください。')
    serial = usb[0]['Properties'].get('SerialNumber')
    tag = None
    if isinstance(serial, str) and serial.strip():
        tag = hashlib.sha256(('PhoneROS USB: ' + serial.strip().upper()).encode()).hexdigest()
    return usb[0]['DeviceID'], tag


def device_id():
    return usb_device()[0]


def connect(report=False, *, expected=None, device=None):
    target, tag = device or usb_device()
    if expected is not None and tag != expected:
        raise ConnectionError('別のiPhoneが接続されています。元のiPhoneを接続してください。')
    if report:
        print('USB端末 1台を検出',flush=True)
    client = socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    try:
        client.settimeout(6)
        client.connect(PATH)
        result = _request(client,'Connect',DeviceID=target,PortNumber=socket.htons(49200))
        code = result.get('Number')
        if code == 3:
            raise ConnectionError('iPhoneが接続を拒否しました。PhoneROSを前面にし「ROS通信」→「接続を待ち受ける」を押してください。')
        if code != 0:
            raise ConnectionError('usbmuxd が転送できません。USBの信頼と接続を確認してください。')
        return client
    except BaseException:
        client.close()
        raise


def probe():
    # PhoneROS expires an unauthenticated socket in ten seconds. Close this
    # diagnostic socket before typing and get a fresh challenge for real login.
    device = usb_device()
    with connect(report=True,device=device) as client,client.makefile('rb') as data:
        challenge = data.readline(128)
        if not challenge.endswith(b'\n'):
            raise ConnectionError('PhoneROSが応答しません。他の受信処理を停止し「接続待ち」を確認してください。')
        try:
            uuid.UUID(challenge.strip().decode('ascii'))
        except ValueError:
            raise ConnectionError('PhoneROSの応答を確認できません。') from None
    print('PhoneROS 待受 OK。',flush=True)
    return device[1]
