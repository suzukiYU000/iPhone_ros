"""Desktop entry point. Keep manually entered keys out of argv and files."""
import os
from pathlib import Path
import select
import signal
import sys
import time
import tkinter as tk

from cloud3d import BLUE, INK, MUTED, FONT
import phone_usb
import phone_keys


class PreviousView:
    """Pin one explicitly requested USB preview. Never signal by process number."""
    def __init__(self, pid):
        self.fd = None
        self.pid = pid
        if pid is None:
            return
        try:
            self.fd = os.pidfd_open(pid)
            self.validate()
        except (ProcessLookupError, FileNotFoundError):
            self.close()
        except Exception:
            self.close()
            raise

    def validate(self):
        proc = Path('/proc') / str(self.pid)
        cmd = (proc / 'cmdline').read_bytes().strip(b'\0').split(b'\0')
        expected = Path(sys.argv[0]).resolve().with_name('PhoneROS-Connect.zip')
        if (proc.stat().st_uid != os.getuid() or
                not (proc / 'exe').samefile(sys.executable) or
                len(cmd) < 3 or cmd[2:] not in ([b'--legacy-rear', b'--view'], [b'--view']) or
                (proc / 'cwd' / os.fsdecode(cmd[1])).resolve() != expected):
            raise ValueError('指定のプロセスは同じフォルダのUSB用2Dビューアではありません。')

    def active(self):
        return self.fd is not None and not select.select([self.fd], [], [], 0)[0]

    def release(self):
        if not self.active():
            return
        # List devices only. A second Connect request could disturb the current view.
        phone_usb.device_id()
        try:
            self.validate()
            signal.pidfd_send_signal(self.fd, signal.SIGINT)
        except (ProcessLookupError, FileNotFoundError):
            return
        if not select.select([self.fd], [], [], 4)[0]:
            raise TimeoutError('2Dビューアで終了処理が続いています。終了後にもう一度お試しください。')
        time.sleep(.35)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def ask(previous, error='', transport='USB'):
    window = tk.Tk()
    window.title('PhoneROS  ·  3D 接続')
    window.resizable(False, False)
    window.configure(bg='white', padx=30, pady=24)
    result = None
    switching = previous is not None and previous.active()
    saved = False
    if switching:
        try:
            saved = bool(phone_keys.lookup(phone_usb.usb_device()[1]))
        except OSError:
            pass

    def label(text, size, color=INK, bold=False, pad=0):
        item = tk.Label(window, text=text, bg='white', fg=color, justify='left', anchor='w',
                        font=(FONT, size, 'bold' if bold else 'normal'), padx=0, pady=0)
        item.pack(anchor='w', pady=(pad, 0))
        return item

    label('PhoneROS   /   ' + transport, 10, BLUE, True)
    label('3D 点群を表示', 18, bold=True, pad=6)
    label('iPhone の「ROS通信」で接続キーを表示してください。\n背面 RGB-D の待受はそのままにしてください。', 10, MUTED, pad=10)
    label('接続キー（20文字）', 10, bold=True, pad=19)
    field = tk.Entry(window, font=('Monospace', 14), width=32, show='●', exportselection=False,
                     fg=INK, bg='#f6f8fb', relief='flat', highlightthickness=1,
                     highlightbackground='#becada', highlightcolor=BLUE)
    field.pack(fill='x', ipady=7, pady=(5, 0))
    info = label('空欄で続けると、この iPhone の保存済みキーを使います。' if saved else
                 'ここで入力したキーは今回の接続にのみ使用します。', 9, MUTED, pad=6)
    if error:
        issue = label(error, 9, '#b32d22', pad=8)
        issue.configure(wraplength=max(470, field.winfo_reqwidth()))
    if switching:
        label('切り替えると現在の 2D 受信が終了します。', 10, '#91510b', pad=15)

    def submit():
        nonlocal result
        key = ''.join(field.get().split()).replace('-', '').upper()
        if saved and not key:
            result = ''
            window.destroy()
            return
        if len(key) != 20 or not all(ch in '0123456789ABCDEF' for ch in key):
            info.configure(text='0～9、A～F の20文字を入力してください。空白とハイフンは省略できます。', fg='#b32d22')
            field.focus_set()
            return
        field.delete(0, 'end')
        result = key
        window.destroy()

    row = tk.Frame(window, bg='white')
    row.pack(fill='x', pady=(22, 0))
    for caption, action, bg, fg in [
            ('2D を閉じて 3D に切り替え' if switching else '3D で接続', submit, BLUE, 'white'),
            ('キャンセル', window.destroy, '#edf1f6', INK)]:
        tk.Button(row, text=caption, font=(FONT, 10, 'bold'), command=action, bg=bg, fg=fg,
                  activebackground='#d5e5ff', activeforeground=INK, relief='flat',
                  highlightthickness=0, bd=0, padx=15, pady=8, cursor='hand2').pack(side='right', padx=(10, 0))
    window.bind('<Escape>', lambda event: window.destroy())
    if not switching:
        window.bind('<Return>', lambda event: submit())
    field.focus_set()
    window.mainloop()
    return result


def connect(args, run):
    try:
        previous = PreviousView(args.switch_from)
    except (OSError, ValueError, AttributeError) as exc:
        raise SystemExit(f'2Dビューアを確認できません。{exc}') from None
    error = getattr(args,'issue','')
    choose = getattr(args,'choose',False)
    selected = None
    try:
        while True:
            if choose:
                from network_window import Chooser
                result = Chooser(selected,error).show()
                if result is None:
                    return 0
                selected,args.target=result
                error = ''
                choose = False
            key = None
            if previous.active() or error:
                target = getattr(args,'target',None)
                key = ask(previous, error, transport=target.label if target else 'USB')
                if key is None:
                    return 0
            try:
                previous.release()
                previous.close()
                result = run(args, key=key or None)
                if result != 'choose':
                    return result
                selected = args.target.mode if args.target else 'usb'
                error = ''
                choose = True
            except SystemExit as exc:
                error = str(exc).replace('再実行してください。', 'もう一度入力してください。')
                if not error.startswith('認証'):
                    choose = True
            except (OSError, ValueError) as exc:
                error = str(exc)
            finally:
                key = None
    finally:
        previous.close()
