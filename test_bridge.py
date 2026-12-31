"""Run python3 test_bridge.py. Optional ROS 1 serialization check needs rosbags."""
import unittest, queue, socket, threading, json, hmac, base64, sys, types, math
from unittest.mock import patch
import bridge
import secrets
import io, struct, plistlib
import phone_usb

blob = base64.b64encode(bytes(4)).decode()
samples = dict(light=[1000,6500],imu=[0,0,0,1,1,2,3,1,0,0,0,0,-1],accel=[1,0,0],gyro=[1,2,3],
               mag=[30,0,0],baro=[101.325,4],gps=[35,139,10,1,2,3,4],pose=[0,0,0,0,0,0,1],
               jpeg=[1,1,2,2,0,0,blob],depth=[1,1,blob],confidence=[2,2,blob],
               audio=[48000,blob],device=[0.8,1,0,0],heading=[0,0,1],event=['tap'],steps=[5]*6,altitude=[3,2,1])

class Tests(unittest.TestCase):
    def test_usb_handshake(self):
        client,daemon = socket.socketpair()
        head = phone_usb.HEADER
        body = plistlib.dumps(dict(MessageType='Result',Number=0))
        with client,daemon:
            daemon.sendall(head.pack(len(body)+16,1,8,1)+body+b'next\n')
            self.assertEqual(phone_usb._request(client,'Connect',DeviceID=2,
                PortNumber=socket.htons(49200))['Number'],0)
            self.assertEqual(client.recv(5),b'next\n')
            size,version,kind,tag = head.unpack(daemon.recv(16))
            self.assertEqual((version,kind,tag),(1,8,1))
            req = plistlib.loads(daemon.recv(size-16))
            self.assertEqual(socket.ntohs(req['PortNumber']),49200)

    def test_exact_pairs(self):
        jpeg = samples['jpeg']
        tagged = jpeg[:-1]+['sceneDepth',blob]
        front = jpeg[:-1]+['rgb',blob]
        d = samples['depth']
        events = [('jpeg',1,tagged),('depth',1,d),('depth',1,d),
                  ('jpeg',2,tagged),('depth',2.001,d),('jpeg',3,front),('depth',3,d),
                  ('jpeg',4,jpeg),('depth',4,d),('event',5,['done'])]
        for legacy in (False,True):
            seen = []
            client,daemon = socket.socketpair()
            with client,daemon:
                block = ''.join(json.dumps(item)+'\n' for item in events)
                daemon.sendall(b'nonce\n["hello",0,[1]]\n'+block.encode())
                bridge.stream('USB',49200,'ABC',lambda k,t,v:seen.append((k,t,v)),
                              lambda:bool(seen and seen[-1][0]=='event'),queue.Queue(),
                              connection=client,legacy_rear=legacy)
            self.assertEqual([t for k,t,v in seen if k=='rgbd'],[1,4] if legacy else [1])
            self.assertEqual([r for r in seen if r[0]!='rgbd'],events)

    def test_read_key(self):
        sample = secrets.token_hex(10)
        grouped = sample[:4] + '-' + sample[4:12] + ' ' + sample[12:]
        with patch('getpass.getpass',side_effect=['123', 'x'*20, grouped]) as get:
            self.assertEqual(bridge.read_key(),sample.upper())
            self.assertEqual(get.call_count,3)

    def test_disconnect_during_auth(self):
        # Closing after the challenge must not consume queued feedback.
        q = queue.Queue()
        q.put('private')
        with socket.socket() as server:
            server.bind(('127.0.0.1',0))
            server.listen()
            def close_after_digest():
                conn,_ = server.accept()
                with conn, conn.makefile('rb') as f:
                    conn.settimeout(5)
                    conn.sendall(b'nonce\n')
                    f.readline()
            thread = threading.Thread(target=close_after_digest,daemon=True)
            thread.start()
            with self.assertRaises(bridge.HandshakeClosed):
                bridge.stream(*server.getsockname(),'ABC',self.fail,lambda:False,q)
            thread.join(6)
            self.assertEqual(q.get_nowait(),'private')

    def test_socket(self):
        q = queue.Queue()
        q.put("received")
        seen = {}
        replies = []
        with socket.socket() as server:
            server.bind(('127.0.0.1',0))
            server.listen()
            def mock_phone():
                conn,_ = server.accept()
                with conn, conn.makefile('rb') as f:
                    conn.settimeout(5)
                    conn.sendall(b'nonce\n')
                    replies.append(f.readline().strip())
                    conn.sendall(b'["hello",1800000000.0,[1]]\n')
                    replies.append(f.readline().strip())
                    conn.sendall(b'["heartbeat",1800000000.0,[]]\n')
                    block = ''.join(json.dumps([k,1800000000.25,v])+'\n' for k,v in samples.items()).encode()
                    for i in range(0,len(block),13):
                        conn.sendall(block[i:i+13])
            thread = threading.Thread(target=mock_phone,daemon=True)
            thread.start()
            bridge.stream(*server.getsockname(),'ABC',lambda k,t,v:seen.update({k:v}),lambda:len(seen)==len(samples),q)
            thread.join(6)
        self.assertEqual(replies,[base64.b64encode(hmac.digest(b'ABC',b'nonce','sha256')),b'msg received'])
        self.assertEqual(seen,samples)

    def test_wire(self):
        try:
            from rosbags.typesys import Stores,get_typestore
            import numpy as np
        except ImportError:
            self.skipTest("install rosbags for ROS 1 serialization check")
        store = get_typestore(Stores.ROS1_NOETIC)
        modules = {}
        def make(name, /, *args, **kwargs):
            names = store.fielddefs[name][1]
            values = dict(zip([k for k,_ in names],args),**kwargs)
            for k,field in names:
                tag,v = field
                if tag.name=='NAME':
                    if k not in values: values[k]=make(v)
                elif tag.name=='BASE':
                    values.setdefault(k,'' if v[0]=='string' else 0)
                else:
                    inner,n=v
                    if inner[0].name=='BASE' and inner[1][0]!='string':
                        values.setdefault(k,np.zeros(n or 0,dtype=inner[1][0]))
                    else: values.setdefault(k,[])
            return store.types[name](**values)
        for name in store.types:
            if '/msg/' in name:
                pkg,cls = name.split('/msg/')
                mod=modules.setdefault(pkg+'.msg',types.ModuleType(pkg+'.msg'))
                setattr(mod,cls,lambda *a,_n=name,**kw:make(_n,*a,**kw))
        published={}
        def normalize(m):
            if not hasattr(m,'__msgtype__'):return
            for k,field in store.fielddefs[m.__msgtype__][1]:
                value=getattr(m,k)
                if field[0].name in ('ARRAY','SEQUENCE') and field[1][0][0].name=='BASE' and field[1][0][1][0]!='string':
                    setattr(m,k,np.asarray(list(value),dtype=field[1][0][1][0]))
                else: normalize(value)
        def emit(topic,m):
            normalize(m)
            raw=store.serialize_ros1(m,m.__msgtype__)
            published[topic]=store.deserialize_ros1(raw,m.__msgtype__)
        noop=lambda *a,**kw:None
        modules['rospy']=types.SimpleNamespace(init_node=noop,Subscriber=noop,is_shutdown=noop,
            Publisher=lambda topic,*a,**kw:types.SimpleNamespace(publish=lambda m:emit(topic,m),
                get_num_connections=lambda:1),
            Time=types.SimpleNamespace(from_sec=lambda t:make('builtin_interfaces/msg/Time',int(t),int(t%1*1e9))))
        with patch.dict(sys.modules,modules):
            sink,_,_=bridge.ros_sink('/iphone',queue.Queue())
            sink('device',1800000000.0,[-1,0,1,-1])
            self.assertEqual(set(published),{'/iphone/device'})
            self.assertEqual(json.loads(published['/iphone/device'].data)['values'][2],1)
            for k,v in samples.items():sink(k,1800000000.25,v)
            try:
                from PIL import Image
                import rgbd
            except ImportError:
                self.skipTest('Pillow is required to test the RGB-D topics')
            jpg=io.BytesIO()
            Image.new('RGB',(4,4),(205,80,16)).save(jpg,format='JPEG')
            color=[4,4,4,6,2,2,'sceneDepth',base64.b64encode(jpg.getvalue()).decode()]
            raw=struct.pack('<4f',2.0,3.0,0.0,float('nan'))
            depth=[2,2,base64.b64encode(raw).decode()]
            with self.assertRaises(ValueError):
                rgbd.Frame(color,[2,2,blob])
            sink('rgbd',1800000000.25,(color,depth))
            def frame(name):
                m = published['/iphone/camera/rgbd/'+name]
                self.assertEqual(m.header.frame_id,'iphone_camera_optical')
                self.assertEqual(m.header.stamp.nanosec,250000000)
                self.assertEqual((m.width,m.height),(2,2))
                return m
            self.assertEqual(list(frame('depth/camera_info').K),[2,0,1,0,3,1,0,0,1])
            self.assertEqual(list(frame('color/camera_info').K),list(frame('depth/camera_info').K))
            self.assertEqual(frame('depth/image_raw').encoding,'32FC1')
            self.assertEqual(bytes(frame('depth/image_raw').data),raw)
            self.assertEqual(frame('color/image_raw').encoding,'rgb8')
            pixels = bytes(frame('color/image_raw').data)
            overlay = bytes(frame('overlay').data)
            self.assertNotEqual(pixels[:3],overlay[:3])
            self.assertEqual(pixels[6:],overlay[6:])
            pc = frame('points')
            self.assertEqual((pc.point_step,pc.row_step),(16,32))
            x,y,z,rgb = struct.unpack_from('<fffI',pc.data)
            self.assertEqual((x,z),(-1.0,2.0))
            self.assertAlmostEqual(y,-2/3)
            self.assertEqual(rgb,int.from_bytes(pixels[:3],'big'))
            self.assertTrue(math.isnan(struct.unpack_from('<f',pc.data,32)[0]))
            with self.assertRaises(ValueError):
                sink('depth',1800000000.25,[2,2,blob])
        self.assertAlmostEqual(published['/iphone/imu/data'].linear_acceleration.x,9.80665)
        self.assertAlmostEqual(published['/iphone/magnetic_field'].magnetic_field.x,3e-5)
        self.assertEqual(published['/iphone/pressure'].fluid_pressure,101325)
        self.assertEqual(published['/iphone/camera/depth'].step,4)
        self.assertEqual(published['/iphone/camera/depth'].encoding,'32FC1')
        self.assertEqual(published['/iphone/camera/confidence'].encoding,'mono8')
        self.assertAlmostEqual(published['/iphone/battery'].percentage,0.8)
        self.assertEqual(published['/iphone/fix'].header.stamp.nanosec,250000000)
        print(len(published),'topics serialized')

if __name__=='__main__':unittest.main()
