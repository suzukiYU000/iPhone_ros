"""Receive PhoneROS on a worker, display only the newest complete pair."""
import queue
import socket
import threading
import time
import tkinter as tk
from collections import deque

import bridge
import phone_keys
import phone_usb
from rgbd import Frame
from geometry3d import Cloud
from cloud3d import Viewer


class Receiver:
    def __init__(self, args):
        self.args = args
        self.latest = deque(maxlen=1)
        self.stop = threading.Event()
        self.feedback = queue.Queue(10)
        self.publish = None
        self.shutdown = lambda: False
        self.error = None
        self.status = ('接続中', '#59657a')
        self.last_pair = 0.
        self.started = 0.
        self.connection = None
        self.usb_tag = None
        self.target = getattr(args, 'target', None)
        self.hint_text = ''
        if args.ros:
            try:
                self.publish, self.shutdown, self.sub = bridge.ros_sink(args.ns.rstrip('/'), self.feedback)
            except ImportError as e:
                raise SystemExit(f'ROS 1のPython環境を読み込んでください。3D表示だけなら --ros は不要です。\n{e}')

    def done(self):
        return self.stop.is_set() or self.shutdown()

    def start_session(self):
        self.started = self.last_pair = 0.
        self.rate_start = 0.
        self.pairs = 0
        self.hint = False
        self.got_jpeg = self.got_depth = False
        self.status = ('接続中', '#59657a')

    def receive(self, kind, timestamp, values):
        now = time.monotonic()
        if not self.started:
            self.started = self.rate_start = now
            self.status = ('接続済み  ·  RGB-D 待ち', '#936011')
        if kind == 'jpeg':
            self.got_jpeg = True
        elif kind == 'depth':
            self.got_depth = True
        elif kind == 'rgbd':
            try:
                values = Frame(*values)
                cloud = Cloud(values, timestamp)
            except (TypeError, ValueError, OSError):
                print('不正なRGB-Dフレームを除外しました。', flush=True)
                return
            if not self.last_pair:
                print(f'RGB-D 受信   {cloud.width} × {cloud.height}   有効点 {cloud.count:,}', flush=True)
                self.status = ('RGB-D 受信中', '#007955')
            self.latest.append(cloud)
            self.last_pair = now
            self.hint = False
            self.pairs += 1
            dt = now - self.rate_start
            if dt >= 1:
                hz = self.pairs / dt
                self.status = (f'RGB-D   {hz:.1f} Hz', '#007955')
                print(f'rgbd {hz:.1f} Hz    {cloud.width} × {cloud.height}    有効点 {cloud.count:,}', flush=True)
                self.pairs = 0
                self.rate_start = now
        if now - (self.last_pair or self.started) > 3 and not self.hint:
            self.status = ('RGB-D 更新なし', '#936011')
            self.hint = True
            print('RGB-D 更新なし。', 'JPEGあり' if self.got_jpeg else 'JPEGなし',
                  '深度あり' if self.got_depth else '深度なし',
                  '背面LiDARを選択し、旧版は --legacy-rear を付けて起動してください。', flush=True)
        if self.publish:
            self.publish(kind, timestamp, values)

    def worker(self, key):
        while not self.done():
            self.start_session()
            try:
                host = self.target.label if self.target else 'USB'
                with (self.target.open() if self.target
                      else phone_usb.connect(expected=self.usb_tag)) as sock:
                    self.connection = sock
                    self.hint_text = ''
                    bridge.stream(host, 49200, key, self.receive, self.done, self.feedback,
                                  connection=sock, legacy_rear=self.args.legacy_rear,
                                  require_uuid=self.target is not None and self.target.mode!='host')
            except bridge.HandshakeClosed:
                self.error = '認証が完了しませんでした。待受と現在のキーを確認し、再実行してください。'
                return
            except (OSError, ValueError) as exc:
                if self.done():
                    break
                self.status = ('切断  ·  再接続中', '#ad461e')
                if isinstance(exc, ConnectionRefusedError):
                    self.hint_text = 'iPhone で「ROS通信」→「接続を待ち受ける」をオンにしてください。'
                elif isinstance(exc, TimeoutError):
                    self.hint_text = '応答がありません。接続先と iPhone の待受を確認してください。'
                else:
                    self.hint_text = str(exc)[:75]
                print(f'接続エラー   {exc}', flush=True)
                self.stop.wait(2)
            except Exception as exc:
                if not self.done():
                    self.error = f'受信を停止しました。{type(exc).__name__}   {exc}'
                return
            finally:
                self.connection = None

    def close(self):
        self.stop.set()
        sock = self.connection
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def run(args, *, key=None):
    source = None
    if not args.demo:
        device = None
        if args.target:
            if key is None and args.target.device:
                key = phone_keys.lookup(args.target.device)
            if key is None and args.gui:
                from connect_window import ask
                key = ask(None, transport=args.target.label)
                if key is None:
                    return 0
        else:
            try:
                device = phone_usb.probe()
            except (BlockingIOError, socket.timeout):
                raise SystemExit('usbmuxdの応答がありません。他の受信処理とUSB接続を確認してください。')
            except OSError as e:
                raise SystemExit(f'USB接続を確認できません。{e}')
            if key is None:
                key = phone_keys.lookup(device)
            if key is None and args.gui:
                from connect_window import ask
                key = ask(None)
                if key is None:
                    return 0
        source = Receiver(args)
        source.usb_tag = device
        if key is None:
            key = bridge.read_key()
    try:
        view = Viewer(demo=args.demo, switchable=args.gui)
    except tk.TclError as e:
        raise SystemExit(f'Ubuntuデスクトップの端末から実行してください。\n{e}')
    if args.demo:
        from example3d import frame
        view.show(Cloud(frame(), 0.))
        view.camera.yaw, view.camera.pitch = -.19, .115
        view.camera.fit(view.cloud)
        view.camera.zoom = .83
        view.camera.pan = (.04, -.016)
        print('描画テスト専用の合成データです。iPhone通信・ROS配信はありません。', flush=True)
    else:
        label = source.target.label if source.target else 'USB'
        title = label + ('   ·   ' + source.target.address if source.target else '')
        view.root.title('PhoneROS   ·   3D   /   ' + title)
        thread = threading.Thread(target=source.worker, args=(key,), daemon=True)
        thread.start()
    status = None
    errors = []

    def tick():
        nonlocal status
        view.timer_id = None
        if view.closed:
            return
        if source:
            if source.done() or source.error:
                view.close()
                return
            if source.latest and not view.held:
                view.show(source.latest.popleft())
            current = source.status
            if current[1] == '#007955' and time.monotonic() - source.last_pair > 3:
                current = ('RGB-D 更新なし', '#936011')
            if status != current:
                view.indicator(label + '   ·   ' + current[0], current[1])
                status = current
            if view.cloud is None:
                view.canvas.itemconfigure(view.center_text,
                    text=source.hint_text or 'RGB-D を待っています',width=max(200,view.size()[0]-80))
        view.tick()
        view.timer_id = view.root.after(16, tick)

    def on_error(kind, value, trace):
        errors.append(str(value))
        view.close()

    view.root.report_callback_exception = on_error
    try:
        view.timer_id = view.root.after(20, tick)
        view.root.mainloop()
    finally:
        if source:
            source.close()
            thread.join(1.5)
        view.close()
    if errors:
        raise SystemExit('表示エラー   ' + errors[0])
    if view.change_target:
        return 'choose'
    if source and source.error:
        raise SystemExit(source.error)
    return 0
