"""Entry point of PhoneROS-Setup.zip. Run locally as a desktop user on Ubuntu."""
import errno
import hashlib
import os
from pathlib import Path
import platform
import plistlib
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from xml.parsers.expat import ExpatError
import zipfile


IPA = "PhoneROS-unsigned.ipa"
FILES = (IPA, IPA + ".sha256", "bridge.py", "phone_usb.py", "rgbd.py", "run.sh", "test_bridge.py", "README.md",
         "PhoneROS-simulator.png", "PhoneROS-3D.zip", "PhoneROS-Connect.zip", "SETUP.md")
RELEASE = "https://github.com/nab138/iloader/releases/download/v2.4.8"
DEBS = {
    "amd64": "67768a7a487fbf4ed785e4129bb9c8aad73dc4829fab5701e033096119188532",
    "arm64": "657ccfec9ff6dff546b7146eb8fa0e973b35ea683cfb93d7615d7fda4167bce4",
}


def read_kit():
    source = Path(sys.argv[0]).resolve()
    if zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as archive:
            files = {name: archive.read(name) for name in FILES}
    else:
        files = {name: (source.parent / name).read_bytes() for name in FILES}
    digest = hashlib.sha256(files[IPA]).hexdigest()
    if files[IPA + ".sha256"].decode().split() != [digest, IPA]:
        sys.exit("IPAのチェックサムが一致しません。配布ZIPを再取得してください。")
    print(f"IPA 検証 OK  {digest}")
    return files


def save_kit(files):
    folder = Path.home() / "PhoneROS-1.2"
    if folder.is_symlink() or folder.exists():
        if not folder.is_symlink() and all(
            not (folder / f).is_symlink() and (folder / f).is_file()
            and (folder / f).read_bytes() == data for f, data in files.items()
        ):
            return folder
        folder = Path(tempfile.mkdtemp(prefix="PhoneROS-1.2-", dir=Path.home()))
    else:
        folder.mkdir(mode=0o700)
    for name, data in files.items():
        with (folder / name).open("xb") as dest:
            dest.write(data)
    return folder


def ensure_tools():
    arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip()
    if arch not in DEBS:
        sys.exit("対応するUbuntuのCPUはamd64とarm64です。")
    missing = []
    for package, binary in (("libimobiledevice-utils", "idevicepair"),
                            ("libusbmuxd-tools", "iproxy")):
        if not shutil.which(binary):
            missing.append(package)
    if not Path("/usr/sbin/usbmuxd").exists() and not shutil.which("usbmuxd"):
        missing.append("usbmuxd")
    need_iloader = not shutil.which("iloader")
    if not missing and not need_iloader:
        return
    if missing:
        print("Ubuntuから追加するパッケージ  " + " ".join(missing))
    if need_iloader:
        name = f"iloader-linux-{arch}.deb"
        url = f"{RELEASE}/{name}"
        print(f"第三者製の署名ツール iloader 2.4.8 を使用します。\n{url}")
    if input("上記をインストールしますか？ [y/N] ").strip().lower() not in ("y", "yes"):
        sys.exit("インストールを中止しました。")
    with tempfile.TemporaryDirectory(prefix="phoneros-") as tmp:
        if need_iloader:
            deb = Path(tmp) / name
            local = Path(sys.argv[0]).resolve().parent / name
            if local.is_file():
                shutil.copyfile(local, deb)
            else:
                print("公式GitHubからiloaderを取得中…")
                with urllib.request.urlopen(url, timeout=60) as stream, deb.open("xb") as out:
                    shutil.copyfileobj(stream, out)
            if hashlib.sha256(deb.read_bytes()).hexdigest() != DEBS[arch]:
                sys.exit("iloaderのSHA-256が一致しません。インストールを中止しました。")
            # Only the verified public package lives in this temporary folder.
            # Let apt's unprivileged _apt user traverse it and read the file.
            deb.chmod(0o644)
            Path(tmp).chmod(0o711)
            print("iloader 検証 OK")
            missing.append(str(deb))
        print("sudo が求めるのはUbuntuのパスワードです。")
        subprocess.run(["sudo", "apt-get", "--no-remove", "install", *missing], check=True)


def usb(*args, timeout=30):
    # Never print or log the device identifier or pairing records.
    return subprocess.run(args, text=True, capture_output=True, timeout=timeout)


def apple_usb(root=Path("/sys/bus/usb/devices")):
    """Check only model information. Never read USB serial numbers."""
    if not root.is_dir():
        return "判定不可"
    other = False
    for vendor in root.glob("*/idVendor"):
        try:
            if vendor.read_text().strip().lower() != "05ac":
                continue
            other = True
            product = (vendor.parent / "idProduct").read_text().strip().lower()
            if product in ("1227", "1281"):
                return "復元モードの可能性"
            if product.startswith(("129", "12a", "12b")):
                return "モバイル端末あり"
            if "iphone" in (vendor.parent / "product").read_text().lower():
                return "モバイル端末あり"
        except OSError:
            continue  # USB device may have just been unplugged.
    return "Apple機器あり・機種不明" if other else "未検出"


def probe(*args):
    if not shutil.which(args[0]):
        return "判定不可"
    try:
        return usb(*args).stdout.strip() or "判定不可"
    except (OSError, subprocess.TimeoutExpired):
        return "判定不可"


def list_phones():
    if not shutil.which("idevice_id"):
        return [], "コマンド未導入"
    try:
        listing = usb("idevice_id", "-l", timeout=6)
    except subprocess.TimeoutExpired:
        return [], "タイムアウト"
    if listing.returncode:
        return [], "一覧取得エラー"
    devices = listing.stdout.split()
    return devices, f"{len(devices)}台"


def mux_usb_count(path="/var/run/usbmuxd"):
    """Read ListDevices from the local daemon only. Discard all identifiers."""
    header = struct.Struct("<IIII")
    query = plistlib.dumps({"MessageType": "ListDevices", "ProgName": "PhoneROS"})
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(3)
            client.connect(path)
            client.sendall(header.pack(header.size + len(query), 1, 8, 1) + query)
            with client.makefile("rb") as data:
                length, _, kind, tag = header.unpack(data.read(header.size))
                if not header.size < length <= 1024 * 1024 or kind != 8 or tag != 1:
                    return "応答形式エラー"
                payload = data.read(length - header.size)
                if len(payload) != length - header.size:
                    return "応答途中で切断"
        devices = plistlib.loads(payload)["DeviceList"]
        if not isinstance(devices, list):
            return "一覧形式エラー"
        return sum(item["Properties"]["ConnectionType"] == "USB" for item in devices)
    except TimeoutError:
        return "応答タイムアウト"
    except OSError as exc:
        return errno.errorcode.get(exc.errno, "ソケットエラー")
    except (struct.error, KeyError, TypeError, ValueError, ExpatError, plistlib.InvalidFileException):
        return "応答解析エラー"


def mux_report():
    count = mux_usb_count()
    state = f"{count}台" if isinstance(count, int) else count
    override = "あり" if os.getenv("USBMUXD_SOCKET_ADDRESS") else "なし"
    print(f"usbmuxd直接照会 = {state} / 接続先の上書き = {override}")
    if count == 1:
        print("通信サービスはUSB端末を1台認識しています。iloaderのデバイス欄で確認してください。")
    elif isinstance(count, int) and count > 1:
        print("iPhoneだけを接続してもう一度確認してください。")
    elif count == 0:
        print("サービスは応答しましたが、USB端末の登録は0台です。ロック解除後にUSBを挿し直してください。")
    elif count in ("EACCES", "EPERM"):
        print("一般ユーザーから通信ソケットにアクセスできません。ls -l /var/run/usbmuxd で権限を確認してください。")
    elif count in ("ENOENT", "ECONNREFUSED"):
        print("ローカルの通信ソケットがないか、接続が拒否されました。")
    elif count == "EAGAIN":
        print("usbmuxdの接続待ちがいっぱいです。iloaderを閉じ、他のiPhone転送も終えてください。")
    elif count == "応答タイムアウト":
        print("ソケットの応答がありません。iloaderを閉じ、他のiPhone転送も終えてください。")
    return count


def diagnose(devices, status, mux=None):
    detected = apple_usb()
    service = probe("systemctl", "is-active", "usbmuxd.service")
    virt = probe("systemd-detect-virt")
    print(f"Apple USB = {detected} / usbmuxd = {service} / idevice_id = {status} / 仮想化 = {virt}")
    if len(devices) == 1:
        print("USB端末を検出しました。セットアップに進めます。")
    elif isinstance(mux, int) and mux >= 1:
        return False  # mux_report already described the attached device(s).
    elif len(devices) > 1:
        print("USBには対象のiPhoneだけをつないでください。")
    elif status == "コマンド未導入":
        print("libimobiledevice-utils が必要です。通常のセットアップを実行してください。")
    elif detected == "復元モードの可能性":
        print("iPhoneが通常起動してホーム画面を開ける状態か確認してください。")
    elif detected == "モバイル端末あり":
        if mux in ("EACCES", "EPERM"):
            print("iloaderはsudoで起動せず、ソケットの所有者と権限を確認してください。")
            return False
        if mux not in ("ENOENT", "ECONNREFUSED", "EAGAIN", "応答タイムアウト"):
            print("UbuntuはUSB機器を認識しています。ロックを解除してケーブルを挿し直してください。")
        if service in ("active", "inactive", "failed", "activating"):
            print("改善しない場合は他のiPhone通信を終了し、sudo systemctl restart usbmuxd.service を実行してください。")
            return True
    elif virt not in ("none", "判定不可"):
        print("仮想環境側にiPhoneのUSBを割り当てるか、USBを接続したホストで実行してください。")
    else:
        print("iPhoneのロックを解除し、ハブを外してPC本体に接続してください。")
        print("充電できても通信できない場合があります。別のデータ通信対応ケーブルとUSB端子も試してください。")
    return False


def check_iphone():
    restarted = False
    for attempt in range(3):
        devices, status = list_phones()
        if len(devices) == 1:
            break
        mux = None if devices else mux_report()
        if mux == 1:
            print("ペアリングとiOSのバージョンは未確認です。iloaderで信頼の操作を行ってください。")
            return
        can_restart = diagnose(devices, status, mux) and not restarted
        if attempt < 2:
            if can_restart:
                print("r と入力すると通信サービスを再起動します。他のiPhone通信も切断されます。")
            answer = input("再確認はEnter、終了は q を押してください。").strip().lower()
            if answer == "q":
                sys.exit("中断しました。")
            if can_restart and answer == "r":
                subprocess.run(["sudo", "systemctl", "restart", "usbmuxd.service"], check=True)
                restarted = True
            time.sleep(2)  # Allow udev and usbmuxd to finish enumeration.
    else:
        sys.exit("USB接続を確認できません。上の「Apple USB =」の行に診断結果を表示しました。")
    device = devices[0]
    if usb("idevicepair", "-u", device, "validate").returncode:
        input("PCが信頼できることを確認し、iPhoneのロックを解除してEnterを押してください。")
        print("iPhoneに確認が出たら「信頼」を選び、端末のパスコードを入力してください。")
        if usb("idevicepair", "-u", device, "pair").returncode:
            input("iPhoneで信頼の操作を済ませてEnterを押してください。")
            usb("idevicepair", "-u", device, "pair")
        if usb("idevicepair", "-u", device, "validate").returncode:
            sys.exit("信頼の確認に失敗しました。ロックを解除し、USBを挿し直して再実行してください。")
    print("USB接続と信頼の確認 OK")
    version = usb("ideviceinfo", "-u", device, "-k", "ProductVersion").stdout.strip()
    major = version.split(".")[0]
    if major.isdigit() and int(major) < 16:
        sys.exit("PhoneROSにはiOS 16以上が必要です。")


def main():
    # Only use the locally attached USB device. Leave the parent shell untouched.
    if sys.argv[1:] == ["--usb"]:
        mux = mux_report()
        os.environ.pop("USBMUXD_SOCKET_ADDRESS", None)
        # Do not add another request to a blocked or full service queue.
        if mux in ("EAGAIN", "応答タイムアウト"):
            diagnose([], "照会保留", mux=mux)
        else:
            diagnose(*list_phones(), mux=mux)
        return
    files = read_kit()
    if sys.argv[1:] == ["--verify"]:
        return
    if sys.argv[1:]:
        sys.exit("使い方  python3 PhoneROS-Setup.zip [--verify | --usb]")
    if os.geteuid() == 0:
        sys.exit("コマンドの先頭にsudoを付けず、一般ユーザーで実行してください。")
    if platform.freedesktop_os_release().get("ID") != "ubuntu":
        sys.exit("このセットアップはUbuntu 24.04デスクトップ用です。")
    if not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        sys.exit("iPhoneを接続したUbuntuのデスクトップ上で端末を開いて実行してください。")
    folder = save_kit(files)
    print(f"保存先  {folder}")
    ensure_tools()
    if os.environ.pop("USBMUXD_SOCKET_ADDRESS", None):
        print("この起動中のみ、接続先をUbuntu標準のUSBソケットに戻します。")
    check_iphone()
    print("iloaderで接続したiPhoneを選び、ご自身でサインインしてください。")
    print("「IPAをインポート」を押し、Ctrl+L で次のパスを入力できます。")
    print(folder / IPA)
    print("既存の証明書の無効化を求められたら、影響が分かるまでキャンセルしてください。")
    print("インストール後は「単体計測を開始」で動作を確認できます。", flush=True)
    subprocess.run(["iloader"], cwd=folder, check=True)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("中断しました。")
    except subprocess.TimeoutExpired:
        sys.exit("USB通信がタイムアウトしました。ロックを解除して接続を確認してください。")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"{exc.cmd[0]} が終了コード {exc.returncode} で停止しました。")
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        sys.exit(f"セットアップを完了できませんでした。{exc}")
