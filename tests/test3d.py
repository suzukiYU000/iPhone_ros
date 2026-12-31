from pathlib import Path
import tempfile
BASE=Path(__file__).resolve().parents[1]
import sys, subprocess, os, time, threading, socket, base64, hmac, json, queue, uuid
sys.path.insert(0, str(BASE/'build'/'PhoneROS-3D.zip'))
import numpy as np
from types import SimpleNamespace
from unittest.mock import patch
import bridge, cloud3d, receiver3d, example3d
from geometry3d import Cloud, Camera, BACKGROUND
from rgbd import Frame
frame=example3d.frame()
cloud=Cloud(frame,1.25)
assert cloud.count==256*192
app=cloud3d.Viewer(demo=True)
app.root.attributes("-alpha",0)
app.root.update()
app.show(cloud)
app.camera.yaw, app.camera.pitch = -.43,-.20
def redraw():
    app.tick()
    app.root.update()
    return app.image.get(545,330)
redraw()
assert app.image.width() > 0 and app.image.height() > 0
old=app.camera.yaw
canvas=app.canvas
canvas.event_generate('<ButtonPress-1>', x=160,y=280)
canvas.event_generate('<B1-Motion>', x=250,y=300)
canvas.event_generate('<ButtonRelease-1>', x=250,y=300)
redraw()
assert app.camera.yaw < old
old=app.camera.yaw
time.sleep(.04)
redraw()
assert app.camera.yaw < old
canvas.event_generate('<ButtonPress-3>', x=310,y=280)
canvas.event_generate('<B3-Motion>', x=390,y=300)
canvas.event_generate('<ButtonRelease-3>', x=390,y=300)
canvas.event_generate('<Button-4>',x=390,y=310)
redraw()
assert app.camera.pan[0]>0 and app.camera.zoom > 1
app.reset_btn.invoke()
redraw()
assert app.camera.yaw==0 and app.camera.zoom==1
rgb=redraw()
app.depth_btn.invoke()
assert redraw()!=rgb
app.turn()
redraw()
assert app.camera.roll==1
app.hold()
app.show(Cloud(frame,5))
assert app.cloud.stamp==1.25
app.hold()
app.show(Cloud(frame,5))
assert app.cloud.stamp==5
temp=tempfile.TemporaryDirectory()
path=Path(temp.name)/'point3d.ply'
with patch('cloud3d.filedialog.asksaveasfilename', return_value=path):
    app.export.invoke()
app.close()
data=path.read_bytes().split(b'end_header\n')[1]
temp.cleanup()
vertices=np.frombuffer(data,dtype=[('xyz','<f4',3),('rgb','u1',3)])
assert np.array_equal(vertices['xyz'],cloud.xyz) and np.array_equal(vertices['rgb'],cloud.rgb)
print('GUI tests, PLY roundtrip OK')
# Invalid and overlapping points
frame.z=np.zeros((frame.h,frame.w),dtype='<f4')
frame.valid[:]=False
invalid=Cloud(frame,0)
assert not invalid.count and np.all(Camera().render(invalid,70,90)==BACKGROUND)
testcam=Camera()
testcam.pivot=np.zeros(3,dtype='f')
testcam.distance=5.
for ids in ([0,1],[1,0]):
    cloud.xyz=np.array([[0,0,1],[0,0,2]],dtype='f')[ids]
    cloud.count=2
    cloud.rgb=np.array([[1,2,3],[9,9,8]],dtype='u1')[ids]
    assert np.all(testcam.render(cloud,70,90)[45,35]==[1,2,3])
print('depth ordering and invalid pixels OK')
# Check the paired RGB-D path across fragmented USB-like socket, isolated to this process.
jpeg,depth=example3d.sample()
for tag, legacy, matched, expected in [(True,False,True,True),(True,False,False,False),(False,True,True,True),(False,False,True,False),('front',True,True,False)]:
    client, server=socket.socketpair()
    client.settimeout(4)
    server.settimeout(4)
    key=uuid.uuid4().hex[:20]
    recv=receiver3d.Receiver(SimpleNamespace(ros=False, legacy_rear=legacy, host=None))
    recv.start_session()
    ack=[]
    def feed():
        with server,server.makefile('rb') as f:
            nonce=str(uuid.uuid4()).encode()
            server.sendall(nonce+b'\n')
            ack.append(f.readline().strip()==base64.b64encode(hmac.digest(key.encode(),nonce,'sha256')))
            j=jpeg.copy()
            if tag=='front':
                j[6]='front'
            elif not tag:
                del j[6]
            raw=b''.join((json.dumps(x)+'\n').encode() for x in [
              ['hello',2,[1]],['jpeg',2.5,j],['depth',2.5 if matched else 2.6,depth],['event',3,['tap']]])
            for i in range(0,len(raw),997):
                server.sendall(raw[i:i+997])
    thread=threading.Thread(target=feed)
    thread.start()
    def sink(k,t,v):
        recv.receive(k,t,v)
        if k=='event':
            recv.stop.set()
    recv.feedback.put('test')
    bridge.stream('TEST',49200,key,sink,recv.done,recv.feedback,connection=client,legacy_rear=legacy)
    thread.join(5)
    assert ack==[True] and bool(recv.latest)==expected
    if expected:
        assert recv.latest[0].count==49152 and recv.latest[0].stamp==2.5
print('Paired RGB-D v1.2, legacy, rejection of untagged, front & unequal timestamps OK')
