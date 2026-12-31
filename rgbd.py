"""Utilities for synchronized rear sceneDepth. Imported only for RGB-D output."""
import base64
import io
import math

import numpy as np
from PIL import Image

# Mirror the iPhone's default 0.5–5 m display ramp. Never quantize the depth topic.
colors = np.array([[255,81,94],[255,141,66],[255,222,84],[176,244,85],[56,232,159],
                   [24,208,214],[32,150,244],[52,88,232],[80,46,172],[41,21,95]],dtype=float)
ramp = np.stack([np.interp(np.arange(90)/10, np.arange(10), c) for c in colors.T],axis=1).astype('uint8')


class Frame:
    def __init__(self, jpeg, depth):
        iw, ih, fx, fy, cx, cy = jpeg[:6]
        w, h, payload = depth
        if not all(isinstance(n,int) and 0 < n <= 4096 for n in [iw,ih,w,h]):
            raise ValueError('Invalid RGB-D dimensions')
        if w*h > 1024*1024 or iw*ih > 4096*2160 or abs(ih*w-iw*h) > w:
            raise ValueError('RGB and depth have inconsistent dimensions')
        if not all(math.isfinite(v) for v in [fx,fy,cx,cy]) or min(fx,fy) <= 0:
            raise ValueError('Invalid RGB-D intrinsics')
        self.w, self.h = w, h
        self.k = (fx*w/iw, fy*h/ih, cx*w/iw, cy*h/ih)
        self.raw = base64.b64decode(payload,validate=True)
        if len(self.raw) != 4*w*h:
            raise ValueError('Invalid depth payload')
        self.z = np.frombuffer(self.raw, dtype='<f4').reshape(h,w)
        with Image.open(io.BytesIO(base64.b64decode(jpeg[-1],validate=True)),formats=['JPEG']) as src:
            if src.size != (iw,ih):
                raise ValueError('JPEG dimensions differ from camera_info')
            filt = getattr(Image,'Resampling',Image).BILINEAR
            self.color = np.asarray(src.convert('RGB').resize((w,h),resample=filt))
        self.valid = np.isfinite(self.z) & (self.z > 0)
        indices = np.clip((np.where(self.valid,self.z,0).astype(float)-0.5)*20,0,89).astype('uint8')
        self.heat = ramp[indices]
        self.heat[~self.valid] = 0
        self.overlay = (0.55*self.color + 0.45*self.heat).astype('uint8')
        self.overlay[~self.valid] = self.color[~self.valid]

    def cloud_bytes(self):
        """Organized x,y,z,rgb (little endian FLOAT32, packed PCL color)."""
        fx,fy,cx,cy = self.k
        cloud = np.empty((self.h,self.w,4),dtype='<f4')
        z = np.where(self.valid,self.z,np.nan)
        cloud[:,:,0] = (np.arange(self.w,dtype=float)-cx)*z/fx
        cloud[:,:,1] = (np.arange(self.h,dtype=float)[:,None]-cy)*z/fy
        cloud[:,:,2] = z
        rgb = self.color.astype('<u4')
        cloud.view('<u4')[:,:,3] = (rgb[:,:,0]<<16) | (rgb[:,:,1]<<8) | rgb[:,:,2]
        return cloud.tobytes()


class Viewer:
    """Native Ubuntu window. Keep Tk and all drawing on the receiving thread."""
    def __init__(self):
        import tkinter as tk
        self.tk = tk
        self.root = tk.Tk()
        self.root.title('PhoneROS  ·  RGB-D')
        canvas = '#f5f5f7'
        self.root.configure(bg=canvas,padx=16,pady=14)
        self.closed = False
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.images = []
        self.tiles = []
        top = tk.Frame(self.root,bg=canvas)
        top.grid(row=0,columnspan=3,sticky='ew',pady=(0,12))
        tk.Label(top,text="PhoneROS",fg="#1d1d1f",bg=canvas,
                 font=('Sans',17,'bold')).pack(side='left')
        self.status = tk.Label(top,fg='#6e6e73',bg=canvas,font=('Sans',11))
        self.status.pack(side='right')
        self.status.configure(text='Waiting for RGB-D …')
        for i,name in enumerate(('RGB','Depth  ·  0.5 – 5 m','RGB-D')):
            card = tk.Frame(self.root,bg='white',padx=8,pady=8,
                            highlightthickness=1,highlightbackground='#dedee1')
            card.grid(row=1,column=i,padx=5,pady=2)
            tk.Label(card,text=name,bg='white',fg='#1d1d1f',font=('Sans',12,'bold'),
                     anchor='w').pack(fill='x',pady=(0,8))
            tile = tk.Label(card,bg='#f2f2f7',borderwidth=0)
            tile.pack()
            self.tiles.append(tile)
        self.pump()

    def pump(self):
        if not self.closed:
            self.root.update()

    def close(self):
        if not self.closed:
            self.closed = True
            self.root.destroy()

    def show(self,stamp,frame):
        if self.closed:
            return
        width = min(400,max(100,(self.root.winfo_screenwidth()-152)//3))
        height = round(width*frame.h/frame.w)
        self.images.clear()
        for tile, pixels in zip(self.tiles,(frame.color,frame.heat,frame.overlay)):
            data = Image.fromarray(pixels).resize((width,height)).tobytes()
            ppm = ('P6\n%d %d\n255\n' % (width,height)).encode() + data
            image = self.tk.PhotoImage(data=ppm,format='PPM')
            tile.configure(image=image)
            self.images.append(image)
        i,j = frame.h//2,frame.w//2
        center = ('%.2f m' % frame.z[i,j]) if frame.valid[i,j] else '—'
        self.status.configure(fg='#0071e3',text=f'{frame.w} × {frame.h}    •    Center {center}    •    {stamp:.3f} s')


def publish(frame, header, pub, publisher):
    from sensor_msgs.msg import CameraInfo, Image as ROSImage, PointCloud2, PointField
    w,h = frame.w,frame.h
    fx,fy,cx,cy = frame.k
    info = CameraInfo(header=header,width=w,height=h,distortion_model='plumb_bob')
    info.D = [0.0]*5
    info.K = [fx,0,cx,0,fy,cy,0,0,1]
    info.R = [1,0,0,0,1,0,0,0,1]
    info.P = [fx,0,cx,0,0,fy,cy,0,0,0,1,0]

    def image(data, encoding, stride):
        return ROSImage(header=header,height=h,width=w,encoding=encoding,
                        is_bigendian=0,step=w*stride,data=data)

    color = image(frame.color.tobytes(),'rgb8',3)
    depth = image(frame.raw,'32FC1',4)
    prefix = 'camera/rgbd/'
    pub(prefix+'color/camera_info',info)
    pub(prefix+'depth/camera_info',info)
    pub(prefix+'color/image_raw',color)
    pub(prefix+'depth/image_raw',depth)
    pub(prefix+'overlay',image(frame.overlay.tobytes(),'rgb8',3))
    # ROS 1 PointField.FLOAT32 == 7. RGB has the PCL bit pattern 0x00RRGGBB.
    target = publisher(prefix+'points',PointCloud2)
    if target.get_num_connections():
        fields = [PointField(name=name,offset=i*4,datatype=7,count=1)
                  for i,name in enumerate(('x','y','z','rgb'))]
        target.publish(PointCloud2(header=header,height=h,width=w,fields=fields,
                                  is_bigendian=False,point_step=16,row_step=w*16,
                                  data=frame.cloud_bytes(),is_dense=False))
    # Optional native RTAB-Map message. All standard Image topics work without it.
    if RGBDImage is not None:
        msg = RGBDImage()
        msg.header = header
        msg.rgb_camera_info = info
        msg.depth_camera_info = info
        msg.rgb = color
        msg.depth = depth
        pub('camera/rgbd',msg)


try:
    from rtabmap_msgs.msg import RGBDImage
except ImportError:
    try:
        from rtabmap_ros.msg import RGBDImage
    except ImportError:
        RGBDImage = None
