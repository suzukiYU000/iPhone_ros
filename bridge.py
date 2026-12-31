#!/usr/bin/env python3
"""PhoneROS, ROS 1 / Python 3.8+. No third-party transport dependencies."""
import warnings
import argparse, base64, getpass, hmac, json, queue, socket, threading, time, math
from collections import Counter

class HandshakeClosed(ConnectionError):
    """The phone sent its challenge, then closed before confirming access."""

def read_key():
    while True:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error',getpass.GetPassWarning)
                raw = getpass.getpass("iPhoneの接続キー（20文字・入力は非表示）: ")
        except getpass.GetPassWarning:
            raise SystemExit("非表示で入力できません。Ubuntuの端末から起動してください。")
        key = ''.join(raw.split()).replace('-', '').upper()
        if len(key) == 20 and all(c in '0123456789ABCDEF' for c in key):
            return key
        print("0〜9 と A〜F の20文字を入力してください。空白とハイフンは省略できます。")

def decode(s):
    return base64.b64decode(s, validate=True)

def stream(host, port, key, sink, done, feedback, *, connection=None, legacy_rear=False,
           require_uuid=False):
    """Own the connection until EOF. A USB tunnel can supply a connected socket."""
    with (connection if connection is not None else socket.create_connection((host, port), timeout=6)) as sock:
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with sock.makefile("rb") as f:
            nonce = f.readline(128)
            if not nonce.endswith(b'\n') or not nonce.strip():
                raise ConnectionError("待受に届きません。PhoneROSを前面にして「ROS通信」→「接続を待ち受ける」を確認してください。")
            if require_uuid:
                import uuid
                try:
                    challenge = str(uuid.UUID(nonce.strip().decode('ascii')))
                except ValueError:
                    raise ConnectionError('PhoneROSの待受を確認できません。') from None
                if challenge.encode() != nonce.strip().lower():
                    raise ConnectionError('PhoneROSの応答形式が異なります。')
            if done():
                return
            try:
                sock.sendall(base64.b64encode(hmac.digest(key.encode(),nonce.strip(),'sha256')) + b'\n')
                hello = f.readline(1024)
            except (BrokenPipeError, ConnectionResetError) as exc:
                raise HandshakeClosed() from exc
            if not hello.endswith(b'\n'):
                raise HandshakeClosed()
            message = json.loads(hello)
            if not isinstance(message,list) or len(message) != 3 or message[0] != 'hello':
                raise ValueError('PhoneROSの接続確認を受け取れませんでした。接続先を確認してください。')
            print('Connected', host, flush=True)
            stop = threading.Event()
            def writer():
                while not stop.is_set() and not done():
                    try:
                        msg = feedback.get(timeout=1)
                        line = b'msg '+msg.replace('\n',' ').replace('\r',' ')[:200].encode()
                    except queue.Empty:
                        line = b'ping'
                    try:
                        sock.sendall(line+b'\n')
                    except OSError:
                        break
            th = threading.Thread(target=writer,daemon=True)
            th.start()
            # The sender emits JPEG first, on one ordered stream. Match exactly
            # one rear depth frame. Never carry a candidate across reconnects.
            pending = None
            try:
                while not done():
                    line = f.readline(8*1024*1024)
                    if not line.endswith(b'\n'):
                        raise ConnectionError("計測中に切断しました。2秒後に再接続します。")
                    kind, ts, values = json.loads(line)
                    if kind == 'heartbeat':
                        continue
                    sink(kind,ts,values)
                    if kind == 'jpeg':
                        registered = ((len(values) == 8 and values[6] == 'sceneDepth')
                                      or (legacy_rear and len(values) == 7))
                        pending = (ts,values) if registered else None
                    elif kind == 'depth':
                        if pending is not None and pending[0] == ts:
                            sink('rgbd',ts,(pending[1],values))
                        pending = None
            finally:
                stop.set()
                th.join(1.2)

def ros_sink(ns, feedback):
    import rospy
    from std_msgs.msg import Header,String,Float64,UInt8MultiArray
    from geometry_msgs.msg import Vector3,Vector3Stamped,PoseStamped,Quaternion,Point
    from sensor_msgs.msg import Imu,MagneticField,FluidPressure,NavSatFix,Image,CompressedImage,CameraInfo,BatteryState
    rospy.init_node("phone_ros",anonymous=True)
    def receive(msg):
        if not feedback.full():
            feedback.put_nowait(msg.data)
    sub = rospy.Subscriber(ns+'/feedback',String,receive,queue_size=5)
    pubs = {}
    def publisher(name,cls):
        if name not in pubs:
            pubs[name] = rospy.Publisher(ns+'/'+name,cls,queue_size=4 if name.startswith('camera') else 64)
        return pubs[name]
    def pub(name,msg):
        publisher(name,type(msg)).publish(msg)
    g = 9.80665
    def sink(k,t,v):
        h = Header(stamp=rospy.Time.from_sec(t),frame_id=ns.strip('/').replace('/','_')+'_link')
        def vec(vals,f=1):
            return Vector3(*(x*f for x in vals))
        def info():
            pub(k,String(data=json.dumps(dict(stamp=t,values=v),ensure_ascii=False)))
        if k == 'imu':
            m = Imu(header=h,orientation=Quaternion(*v[:4]),angular_velocity=vec(v[4:7]),linear_acceleration=vec(v[7:10],g))
            pub('imu/data',m)
            pub('gravity',Vector3Stamped(header=h,vector=vec(v[10:13],g)))
        elif k in ('accel','gyro'):
            pub(k,Vector3Stamped(header=h,vector=vec(v,g if k=='accel' else 1)))
        elif k=='mag':
            pub('magnetic_field',MagneticField(header=h,magnetic_field=vec(v,1e-6)))
        elif k=='baro':
            pub('pressure',FluidPressure(header=h,fluid_pressure=v[0]*1000))
            pub('relative_altitude',Float64(data=v[1]))
            info()
        elif k=='gps':
            fix = NavSatFix(header=h,latitude=v[0],longitude=v[1],altitude=v[2] if v[4]>=0 else math.nan)
            fix.status.service = 0
            pub('fix',fix)
            info()
        elif k=='pose':
            h.frame_id = h.frame_id[:-5]+'_ar_world'
            p = PoseStamped(header=h)
            p.pose.position = Point(*v[:3])
            p.pose.orientation = Quaternion(*v[3:])
            pub('camera/pose',p)
        elif k in ('jpeg','depth','confidence'):
            h.frame_id = h.frame_id[:-5]+'_camera_optical'
            w,b = v[:2]
            data = decode(v[-1])
            if k=='jpeg':
                fx,fy,cx,cy = v[2:6]
                c = CameraInfo(header=h,width=w,height=b,distortion_model='plumb_bob')
                c.K = [fx,0,cx,0,fy,cy,0,0,1]
                c.R = [1,0,0,0,1,0,0,0,1]
                c.P = [fx,0,cx,0,0,fy,cy,0,0,0,1,0]
                pub('camera/camera_info',c)
                pub('camera/image/compressed',CompressedImage(header=h,format='jpeg',data=data))
            else:
                enc,n = ('32FC1',4) if k=='depth' else ('mono8',1)
                if len(data)!=w*b*n:
                    raise ValueError('invalid image size')
                pub('camera/'+k,Image(header=h,height=b,width=w,encoding=enc,step=w*n,data=data))
        elif k=='rgbd':
            h.frame_id = h.frame_id[:-5]+'_camera_optical'
            try:
                import rgbd
                frame = v if isinstance(v,rgbd.Frame) else rgbd.Frame(*v)
            except ImportError:
                rospy.logwarn_throttle(30,"RGB-Dには sudo apt install python3-pil python3-numpy が必要です")
                return
            except (ValueError,OSError,TypeError) as e:
                rospy.logwarn_throttle(10,"RGB-Dフレームをスキップしました "+str(e))
                return
            rgbd.publish(frame,h,pub,publisher)
        elif k=='audio':
            data = decode(v[1])
            pub('audio/pcm',UInt8MultiArray(data=data))
            pub('audio/info',String(data=json.dumps(dict(stamp=t,hz=v[0],frames=len(data)//4,format='f32le mono'))))
        elif k=='device':
            if v[3] < 0:  # proximity-only mode
                info()
                return
            m = BatteryState(header=h,percentage=v[0] if v[0]>=0 else math.nan,present=True)
            m.power_supply_status = {1:2,2:1,3:4}.get(v[1],0)
            m.voltage=m.current=m.temperature=m.charge=m.capacity=m.design_capacity=math.nan
            pub('battery',m)
            info()
        elif k in ('light','heading','event','steps','altitude'):
            info()
    return sink,rospy.is_shutdown,sub

def main(quick=False):
    p = argparse.ArgumentParser()
    target = p.add_mutually_exclusive_group()
    target.add_argument('--host')
    target.add_argument('--usb',action='store_true',help='Use the local usbmuxd socket')
    p.add_argument('--port',type=int,default=49200)
    p.add_argument('--ns',default='/iphone')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--ros',action='store_true')
    p.add_argument('--view',action='store_true',help='Open the RGB-D display')
    p.add_argument('--legacy-rear',action='store_true',help='Use only with older PhoneROS and rear LiDAR')
    args = p.parse_args()
    check = args.check or (quick and not args.ros)
    usb = args.usb or (quick and not args.host)
    host = 'USB' if usb else args.host or '127.0.0.1'
    if usb:
        import phone_usb
        if args.port != 49200:
            p.error('USB requires port 49200')
        try:
            phone_usb.probe()
        except (BlockingIOError,socket.timeout):
            raise SystemExit("USB通信の応答待ちがタイムアウトしました。usbmuxdと他の受信処理を確認してください。")
        except OSError as error:
            raise SystemExit(f'USB接続を確認できません。{error}') from None
    if args.view:
        try:
            import tkinter
            import rgbd
        except ImportError:
            raise SystemExit("表示用パッケージが必要です。sudo apt install python3-pil python3-numpy python3-tk")
    feedback = queue.Queue(10)
    if not check:
        try:
            publish,shutdown,sub = ros_sink(args.ns.rstrip('/'),feedback)
        except ImportError as e:
            raise SystemExit("ROS 1のPython環境を読み込んでください。--check ならROS不要です。 "+str(e))
    else:
        shutdown = lambda:False
    key = read_key()
    viewer = None
    if args.view:
        try:
            viewer = rgbd.Viewer()
        except tkinter.TclError:
            raise SystemExit("表示先がありません。Ubuntuデスクトップの端末で実行してください。")
    def done():
        return shutdown() or (viewer is not None and viewer.closed)

    count = Counter()
    first = None
    last_ui = 0.0
    def sink(kind,stamp,values):
        nonlocal first,last_ui
        now = time.monotonic()
        if viewer is not None:
            if kind == 'rgbd':
                try:
                    values = rgbd.Frame(*values)
                except (OSError,ValueError,TypeError):
                    print('不正なRGB-Dフレームをスキップしました。')
                    return
                viewer.show(stamp,values)
            if now-last_ui >= 0.04:
                viewer.pump()
                last_ui = now
        if check:
            if first is None:
                first = now
            dt = now-first
            if dt>=1:
                print({n:round(i/dt,1) for n,i in count.items()},'Hz',flush=True)
                count.clear()
                first=now
            count[kind]+=1
        else:
            publish(kind,stamp,values)
    try:
        while not done():
            try:
                first = None
                count.clear()
                connection = phone_usb.connect() if usb else None
                stream(host,args.port,key,sink,done,feedback,connection=connection,
                       legacy_rear=args.legacy_rear)
            except HandshakeClosed:
                if done():
                    break
                print("認証が完了する前に切断しました。PhoneROSの待受を確認し、現在のキーを再入力してください。")
                key = read_key()
            except (OSError,ValueError) as e:
                print(e,flush=True)
                if usb and first is None and check:
                    raise SystemExit("待受を再確認してから同じコマンドを実行してください。")
                for _ in range(20):
                    if viewer is not None:
                        viewer.pump()
                    if done():
                        break
                    time.sleep(0.1)
    finally:
        if viewer is not None:
            viewer.close()

if __name__=='__main__':
    try:
        main()
    except (EOFError,KeyboardInterrupt):
        pass
