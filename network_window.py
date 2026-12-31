"""PhoneROS connection chooser. No sensor socket is opened until the user connects."""
import tkinter as tk
from tkinter import ttk

from cloud3d import INK, MUTED, BLUE, FONT
import phone_network as net


class Chooser:
    def __init__(self, start=None, error=''):
        self.result = None
        self.bound = net.profile()
        self.peers = net.iphones()
        self.preferred = net.preferred(self.peers, self.bound)
        self.root = tk.Tk()
        r = self.root
        r.title('PhoneROS  ·  接続先')
        r.resizable(False, False)
        r.configure(bg='white', padx=28, pady=24)
        self.mode = ''
        self.text('PhoneROS   /   3D 点群', 11, BLUE, True)
        self.text('iPhone に接続', 18, INK, True, 4)
        self.text('iPhone の「ROS通信」で待受を開始し、アプリを前面に保ちます。',10,MUTED,pad=7)
        self.tabs = tk.Frame(r,bg='#e9eef6',padx=3,pady=3)
        self.tabs.pack(fill='x',pady=(20,18))
        self.buttons = {}
        for i,mode in enumerate(('tailscale','wifi','usb')):
            self.tabs.columnconfigure(i,weight=1,uniform='tab')
            b=self.button(self.tabs,net.LABEL[mode],lambda value=mode:self.choose(value))
            b.grid(row=0,column=i,sticky='ew')
            self.buttons[mode]=b
        self.heading=self.text('',10,INK,True)
        self.panel = tk.Frame(r,bg='white')
        self.panel.pack(fill='x',pady=(7,4))
        self.devices = ttk.Combobox(self.panel,state='readonly',font=(FONT,11),
                                     values=[p.label for p in self.peers])
        if self.preferred:
            self.devices.current(self.peers.index(self.preferred))
        self.devices.bind('<<ComboboxSelected>>',lambda _:self.refresh())
        self.address=tk.StringVar(value=(self.preferred.lan if self.preferred else '') or self.bound.get('wifi',''))
        self.field=tk.Entry(self.panel,textvariable=self.address,bg='#f5f7fa',fg=INK,
                            font=('Monospace',12),highlightthickness=1,
                            highlightbackground='#cdd6e2',highlightcolor=BLUE,relief='flat')
        self.message=tk.Label(self.panel,bg='#f5f7fa',fg=INK,font=(FONT,10),anchor='w',padx=10)
        self.help=self.text('',9,MUTED,pad=4)
        self.notice=self.text('',9,'#a34118',pad=6)
        row=tk.Frame(r,bg='white')
        row.pack(fill='x',pady=(18,0))
        self.go=self.button(row,'接続する',self.submit)
        self.go.config(bg=BLUE,fg='white',padx=24)
        self.go.pack(side='right')
        self.button(row,'キャンセル',self.cancel).pack(side='right',padx=10)
        self.button(row,'再検出',self.rescan).pack(side='left')
        r.bind('<Return>',lambda _:self.submit())
        r.bind('<Escape>',lambda _:self.cancel())
        r.protocol('WM_DELETE_WINDOW',self.cancel)
        self.address.trace_add('write',lambda *_:self.refresh())
        self.choose(start if start in self.buttons else ('tailscale' if self.preferred else 'wifi' if self.address.get() else 'usb'))
        if error:
            self.notice.config(text=error,wraplength=470)

    def text(self,label,size,color,bold=False,pad=0):
        w=tk.Label(self.root,text=label,bg='white',fg=color,font=(FONT,size,'bold' if bold else 'normal'),
                   anchor='w',justify='left',padx=0,pady=0)
        w.pack(fill='x',pady=(pad,0))
        return w

    @staticmethod
    def button(parent,text,func):
        return tk.Button(parent,text=text,command=func,font=(FONT,10,'bold'),fg=INK,bg='#e9eef6',
                         activebackground='#d7e6fa',activeforeground=INK,relief='flat',highlightthickness=0,
                         bd=0,padx=14,pady=8,cursor='hand2')

    def choose(self, mode):
        self.mode=mode
        for name,button in self.buttons.items():
            button.config(bg='white' if name==mode else '#e9eef6',fg=BLUE if name==mode else MUTED)
        for widget in self.panel.winfo_children():
            widget.pack_forget()
        if mode=='tailscale':
            self.heading.config(text='同じアカウントの iPhone')
            if self.peers:
                self.devices.pack(fill='x',ipady=5)
            else:
                self.message.config(text='iPhone が見つかりません')
                self.message.pack(fill='x',ipady=7)
            self.help.config(text='両方の端末で Tailscale をオンにします。同じ Wi-Fi にいる必要はありません。')
        elif mode=='wifi':
            self.heading.config(text='iPhone の Wi-Fi アドレス')
            self.field.pack(fill='x',ipady=6)
            self.field.focus_set()
            self.help.config(text='同じ LAN の IPv4 を指定します。映像は平文で送るため、信頼できる LAN 専用です。')
        else:
            self.heading.config(text='USB ケーブル')
            self.message.config(text='iPhone を 1 台だけ接続し、ロックを解除してください。')
            self.message.pack(fill='x',ipady=7)
            self.help.config(text='接続する iPhone 専用のキーを Ubuntu のキーリングから確認します。')
        self.refresh()

    def refresh(self):
        self.go.config(state='normal')
        if self.mode=='tailscale':
            i=self.devices.current()
            if i<0:
                self.go.config(state='disabled')
                self.notice.config(text='接続を確認して「再検出」を押してください。',fg='#a34118')
                return
            paired=self.peers[i].node==self.bound.get('node')
        elif self.mode=='wifi':
            self.notice.config(text='アドレスを確認してください。Wi-Fi では毎回キーを入力します。',fg=MUTED)
            return
        else:
            self.notice.config(text='USB で受信します。',fg=MUTED)
            return
        self.notice.config(text='登録済みの iPhone です。保存済みキーを使用します。' if paired else
                           '初めての接続先では、次の画面で接続キーを入力します。',fg='#007955' if paired else MUTED)

    def rescan(self):
        self.peers=net.iphones()
        self.preferred=net.preferred(self.peers,self.bound)
        self.devices.set('')
        self.devices.config(values=[p.label for p in self.peers])
        if self.preferred:
            self.devices.current(self.peers.index(self.preferred))
            if self.preferred.lan:
                self.address.set(self.preferred.lan)
        self.choose(self.mode)

    def submit(self):
        if self.go['state']=='disabled':
            return
        try:
            if self.mode=='usb':
                self.result=('usb',None)
            else:
                address=self.address.get().strip() if self.mode=='wifi' else self.peers[self.devices.current()].node
                if not address:
                    raise ValueError('iPhone の Wi-Fi アドレスを入力してください。')
                self.result=(self.mode,net.resolve(self.mode,address,peers=self.peers))
        except ValueError as exc:
            self.notice.config(text=str(exc),fg='#a34118')
            return
        self.root.destroy()

    def cancel(self):
        self.result=None
        self.root.destroy()

    def show(self):
        self.root.mainloop()
        return self.result
