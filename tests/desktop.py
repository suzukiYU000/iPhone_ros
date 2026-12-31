"""Test the 2D switch with a disposable, isolated process and no USB connections."""
from pathlib import Path
import os
import secrets
import subprocess
import sys
import tempfile
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'build' / 'PhoneROS-3D.zip'))
import connect_window as ui

real_tk = tk.Tk
fake_key = secrets.token_hex(10).upper()
state = []

def automate(choose):
    def make():
        window = real_tk()
        window.attributes('-alpha',0)
        def act():
            field = next(x for x in window.winfo_children() if isinstance(x,tk.Entry))
            row = next(x for x in window.winfo_children() if isinstance(x,tk.Frame))
            submit, cancel = row.winfo_children()
            assert field['show'] and '切り替え' in submit['text']
            field.insert(0, 'bad')
            submit.invoke()
            assert window.winfo_exists() and receiver.poll() is None
            field.delete(0,'end')
            field.insert(0, '-'.join(fake_key[i:i+4].lower() for i in range(0,20,4)))
            state.append(choose)
            (submit if choose else cancel).invoke()
        window.after(100,act)
        window.after(2000,window.destroy)
        return window
    return make

with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    sys.argv[0] = str(work / 'PhoneROS-3D.zip')
    (work / 'PhoneROS-Connect.zip').write_text("import signal, sys\nsignal.signal(signal.SIGINT,lambda *_: sys.exit(0))\nprint('Ready',flush=True)\nsignal.pause()\n")
    receiver = subprocess.Popen([sys.executable,'PhoneROS-Connect.zip','--legacy-rear','--view'],
                                cwd=work, stdout=subprocess.PIPE)
    try:
        assert receiver.stdout.readline().strip()==b'Ready'
        try:
            ui.PreviousView(os.getpid())
        except ValueError:
            pass
        else:
            raise AssertionError('Unrelated process accepted')
        args=SimpleNamespace(switch_from=receiver.pid)
        def run(options, *, key):
            assert key==fake_key and receiver.wait(timeout=2)==0
            state.append('connected')
            return 0
        with patch('phone_usb.device_id', return_value=1) as lookup, patch('phone_usb.usb_device', return_value=(1,None)):
            with patch.object(tk,'Tk',automate(False)):
                assert ui.connect(args,run)==0 and receiver.poll() is None
            lookup.assert_not_called()
            with patch.object(tk,'Tk',automate(True)):
                assert ui.connect(args,run)==0
            lookup.assert_called_once_with()
        assert state == [False,True,'connected']
        print('Key masking, validation, cancel, unrelated PID refusal and opt-in switch: OK')
    finally:
        if receiver.poll() is None:
            receiver.terminate()
            receiver.wait(timeout=2)
