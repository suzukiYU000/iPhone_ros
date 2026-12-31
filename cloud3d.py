"""Tk desktop viewer. Only the UI thread may call Tk."""
import math
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from geometry3d import Camera, BACKGROUND

SURFACE = '#f6f7f9'
INK = '#182131'
MUTED = '#59657a'
BLUE = '#1166cf'
BG = '#%02x%02x%02x' % BACKGROUND
FONT = 'Noto Sans CJK JP'


class Viewer:
    def __init__(self, demo=False, switchable=False):
        self.demo = demo
        self.cloud = None
        self.camera = Camera()
        self.dirty = False
        self.held = self.heat = self.closed = False
        self.change_target = False
        self.timer_id = None
        self.velocity = (0., 0.)
        self.drag = None
        self.updated = self.clock = time.monotonic()
        self.root = tk.Tk()
        r = self.root
        r.title('PhoneROS   ·   3D' + ('   ·   テストデータ' if demo else ''))
        r.minsize(780, 510)
        w = min(1112, int(r.winfo_screenwidth() * .90))
        h = min(764, int(r.winfo_screenheight() * .89))
        r.geometry(f'{w}x{h}')
        r.configure(bg=SURFACE)
        r.protocol('WM_DELETE_WINDOW', self.close)
        bar = tk.Frame(r, bg=SURFACE, padx=20, pady=14)
        bar.pack(fill='x')
        self.label(bar, 'PhoneROS', 17, INK, 'bold').pack(side='left')
        self.label(bar, '  /  3D 点群', 12, MUTED).pack(side='left', padx=(2, 10))
        if switchable:
            self.button(bar, '接続先', self.switch).pack(side='left', padx=(6, 0))
        self.export = self.button(bar, 'PLY を保存', self.save)
        self.export.pack(side='right', padx=(12, 0))
        self.export.configure(state='disabled')
        self.reset_btn = self.button(bar, '視点リセット', self.reset)
        self.reset_btn.pack(side='right')
        self.button(bar, '90° 回転', self.turn).pack(side='right', padx=8)
        self.hold_btn = self.button(bar, '表示を固定', self.hold)
        if not demo:
            self.hold_btn.pack(side='right')
        self.depth_btn = self.button(bar, '深度', lambda: self.set_color(True))
        self.depth_btn.pack(side='right', padx=(1, 16))
        self.rgb_btn = self.button(bar, 'RGB', lambda: self.set_color(False))
        self.rgb_btn.pack(side='right')
        self.set_color(False)
        self.canvas = tk.Canvas(r, bg=BG, highlightthickness=0, cursor='fleur')
        self.canvas.pack(fill='both', expand=True, padx=20)
        c = self.canvas
        self.background_image = c.create_image(0, 0, anchor='center')
        self.note_bg = c.create_rectangle(0, 0, 0, 0, fill=BG, outline='')
        self.notes = c.create_text(20, 16, text='', anchor='nw', fill='#becadb', font=(FONT, 10))
        self.center_text = c.create_text(0, 0, text='RGB-D を待っています', anchor='center',
                                         fill='#bbc6d9', font=(FONT, 13))
        self.scale_text = c.create_text(0, 0, anchor='se', fill='#bbc6d9', font=(FONT, 10))
        self.axis = []
        for axis, color in zip('XYZ', ['#ff8082', '#6bdaaf', '#79acff']):
            self.axis.append((c.create_line(0, 0, 0, 0, width=2, fill=color),
                              c.create_text(0, 0, text=axis, fill=color, font=('Sans', 9, 'bold'))))
        footer = tk.Frame(r, bg=SURFACE, padx=20, pady=12)
        footer.pack(fill='x')
        self.status = self.label(footer, '', 10, INK, 'bold')
        self.status.pack(side='left')
        self.indicator('テストデータ' if demo else '接続中', '#92530a' if demo else MUTED)
        self.metrics = self.label(footer, '', 10, INK)
        self.metrics.pack(side='left', padx=(15, 0))
        self.label(footer, 'ドラッグで回転    右ドラッグで移動    ホイールで拡大・縮小', 9, MUTED).pack(side='right')
        c.bind('<Configure>', self.resize)
        c.bind('<ButtonPress-1>', self.press)
        c.bind('<ButtonPress-3>', self.press)
        c.bind('<B1-Motion>', self.move)
        c.bind('<B3-Motion>', self.move)
        c.bind('<ButtonRelease-1>', self.release)
        c.bind('<ButtonRelease-3>', self.release)
        c.bind('<Button-4>', lambda e: self.wheel(1))
        c.bind('<Button-5>', lambda e: self.wheel(-1))
        c.bind('<MouseWheel>', lambda e: self.wheel(1 if e.delta > 0 else -1))
        r.bind('<Key-r>', lambda _: self.reset())
        r.bind('<Escape>', lambda _: self.close())

    @staticmethod
    def label(parent, text, size, color, weight='normal'):
        return tk.Label(parent, text=text, bg=SURFACE, fg=color, font=(FONT, size, weight),
                        highlightthickness=0, bd=0, padx=0, pady=0)

    @staticmethod
    def button(parent, title, command):
        return tk.Button(parent, text=title, fg=INK, bg='#e7ebf1', relief='flat',
                         font=(FONT, 10), command=command, padx=13, pady=6,
                         activebackground='#cbd8ec', activeforeground=INK,
                         highlightthickness=0, bd=0, cursor='hand2')

    def indicator(self, text, color=MUTED):
        self.status.configure(text='●  ' + text, fg=color)

    def size(self):
        return max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())

    def resize(self, event):
        self.canvas.coords(self.center_text, event.width//2, event.height//2)
        self.canvas.coords(self.scale_text, event.width-20, event.height-14)
        self.dirty = True

    def show(self, cloud):
        if self.held:
            return
        self.cloud = cloud
        self.export.configure(state='normal' if cloud.count else 'disabled')
        self.metrics.configure(text=f'{cloud.width} × {cloud.height}     {cloud.count:,} 点')
        self.dirty = True

    def set_color(self, heat):
        self.heat = heat
        for btn, on in [(self.rgb_btn, not heat), (self.depth_btn, heat)]:
            btn.configure(bg=BLUE if on else '#e7ebf1', fg='white' if on else INK)
        self.dirty = True

    def hold(self):
        if self.cloud is None:
            return
        self.held = not self.held
        self.hold_btn.configure(text='表示を再開' if self.held else '表示を固定')
        self.dirty = True

    def reset(self):
        self.camera = Camera()
        self.velocity = (0., 0.)
        self.dirty = True

    def turn(self):
        roll = (self.camera.roll + 1) % 4
        self.reset()
        self.camera.roll = roll

    def press(self, event):
        self.velocity = (0., 0.)
        self.drag = (event.x, event.y, time.monotonic(), event.num == 3 or bool(event.state & 1))

    def move(self, event):
        if not self.drag:
            return
        x, y, t, pan = self.drag
        now = time.monotonic()
        dx, dy = event.x-x, event.y-y
        if pan:
            w, h = self.size()
            a, b = self.camera.pan
            self.camera.pan = a + dx / w, b + dy / h
        else:
            a, b = -dx * .007, dy * .007
            self.camera.yaw += a
            self.camera.pitch += b
            dt = max(.016, now-t)
            self.velocity = tuple(max(-4., min(4., angle/dt)) for angle in (a, b))
        self.drag = (event.x, event.y, now, pan)
        self.dirty = True

    def release(self, event):
        if self.drag and time.monotonic() - self.drag[2] > .1:
            self.velocity = (0., 0.)
        self.drag = None

    def wheel(self, direction):
        self.camera.zoom = max(.15, min(12., self.camera.zoom * 1.12**direction))
        self.dirty = True

    def save(self):
        cloud = self.cloud
        if cloud is None or not cloud.count:
            return
        filename = 'PhoneROS-test.ply' if self.demo else f'PhoneROS-{cloud.stamp:.3f}.ply'
        path = filedialog.asksaveasfilename(parent=self.root, title='カラー点群を保存', initialfile=filename,
                                            defaultextension='.ply', filetypes=[('PLY', '*.ply')])
        if path:
            try:
                cloud.save(path)
                print(f'PLY 保存完了   {cloud.count:,} 点', flush=True)
            except OSError as e:
                messagebox.showerror('PLY保存エラー', str(e), parent=self.root)

    def draw_axes(self, height):
        cam = self.camera
        a, b = math.cos(cam.yaw), math.sin(cam.yaw)
        c, d = math.cos(cam.pitch), math.sin(cam.pitch)
        x, y = (a, b*d), (0., c)
        for _ in range(cam.roll % 4):
            x, y = y, (-x[0], -x[1])
        for (line, txt), (dx, dy) in zip(self.axis, (x, y, (b, -a*d))):
            x0, y0 = 61, height - 58
            self.canvas.coords(line, x0, y0, x0 + 31*dx, y0 + 31*dy)
            self.canvas.coords(txt, x0 + 42*dx, y0 + 42*dy)
            self.canvas.itemconfigure(txt, state='normal' if dx*dx+dy*dy > .04 else 'hidden')

    def tick(self):
        now = time.monotonic()
        dt = min(.09, now - self.clock)
        self.clock = now
        a, b = self.velocity
        if not self.drag and abs(a)+abs(b) > .015:
            self.camera.yaw += a*dt
            self.camera.pitch += b*dt
            decay = math.exp(-4.6*dt)
            self.velocity = a*decay, b*decay
            self.dirty = True
        if not self.dirty or self.cloud is None:
            return
        width, height = self.size()
        if min(width, height) < 10:
            return
        self.dirty = False
        self.canvas.itemconfigure(self.center_text, text='' if self.cloud.count else '有効な深度がありません')
        pixels = self.camera.render(self.cloud, width, height, self.heat)
        ppm = ('P6\n%d %d\n255\n' % (width, height)).encode() + pixels.tobytes()
        self.image = tk.PhotoImage(data=ppm, format='PPM', master=self.root)
        self.canvas.coords(self.background_image, width//2, height//2)
        self.canvas.itemconfigure(self.background_image, image=self.image)
        z = self.cloud.center
        center = f'{z:.2f} m' if math.isfinite(z) and z > 0 else '—'
        mode = '深度   0.5 – 5 m' if self.heat else 'RGB'
        label = ('表示固定中     ' if self.held else '') + mode + '     中央深度   ' + center
        self.canvas.itemconfigure(self.notes, text=label)
        x, y, right, bottom = self.canvas.bbox(self.notes)
        self.canvas.coords(self.note_bg, x-6, y-4, right+6, bottom+4)
        self.canvas.itemconfigure(self.scale_text, text=f'{self.camera.zoom:.2f} ×')
        self.draw_axes(height)

    def switch(self):
        self.change_target = True
        self.close()

    def close(self):
        if not self.closed:
            self.closed = True
            if self.timer_id is not None:
                self.root.after_cancel(self.timer_id)
                self.timer_id = None
            self.root.destroy()
