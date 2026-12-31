"""PhoneROS 3D zipapp entry point."""
import argparse
import sys


def main():
    parser = argparse.ArgumentParser(description='PhoneROS 3D  |  背面LiDARのカラー点群を表示')
    src = parser.add_mutually_exclusive_group()
    src.add_argument('--tailscale', nargs='?', const='', metavar='IPHONE', help='同じアカウントのiPhoneにTailscaleで接続')
    src.add_argument('--wifi', nargs='?', const='', metavar='IP', help='同じLANのiPhoneに接続（省略時は登録先）')
    src.add_argument('--usb', action='store_true', help='USBで接続（端末での既定）')
    src.add_argument('--host', metavar='IPHONE_IP', help='TCP接続先を手動指定（キーは毎回入力）')
    src.add_argument('--demo', action='store_true', help='合成したテストデータで描画のみ確認。通信なし')
    src.add_argument('--save-key', dest='key_action', action='store_const', const='save',
                     help='USB接続したiPhoneのキーを非表示で入力し、キーリングに保存・更新する')
    src.add_argument('--forget-key', dest='key_action', action='store_const', const='forget',
                     help='USB接続したiPhoneの保存済みキーをキーリングから削除する')
    src.add_argument('--pair-tailscale', nargs='?', const='', metavar='IPHONE',
                     help='USBで保存したキーを同じiPhoneのTailscale接続に関連付ける')
    parser.add_argument('--legacy-rear', action='store_true', help='PhoneROS 1.1以前の背面LiDAR用')
    parser.add_argument('--ros', action='store_true', help='同時にROS 1へ配信する')
    parser.add_argument('--ns', default='/iphone', help='ROS 1の名前空間')
    parser.add_argument('--gui', action='store_true', help='画面から接続先を選択。表示中も切り替え可能')
    parser.add_argument('--switch-from', type=int, metavar='PID',
                        help='指定したPhoneROS-ConnectのUSBプレビューから切り替える（ボタンで確認）')
    args = parser.parse_args()
    if args.key_action or args.pair_tailscale is not None:
        if args.gui or args.ros or args.switch_from is not None:
            parser.error('キーの保存・削除は単独で実行してください。')
        import phone_keys
        if args.pair_tailscale is not None:
            return phone_keys.pair_tailscale(args.pair_tailscale)
        return phone_keys.manage(args.key_action)
    mode = next((name for name in ('tailscale','wifi','host') if getattr(args,name) is not None), None)
    if args.switch_from is not None and (not args.gui or mode):
        parser.error('--switch-from は --gui でUSBを選択した場合に使えます。')
    if args.gui and (args.demo or args.ros):
        parser.error('--gui は実機表示専用です。ROS配信時は --tailscale、--wifi、--usb を直接指定してください。')
    if args.demo and (args.ros or args.legacy_rear):
        parser.error('--demo は単独で実行してください。')
    try:
        from receiver3d import run
    except ImportError as e:
        raise SystemExit(f'{e}\n表示用に sudo apt install python3-numpy python3-pil python3-tk を実行してください。')
    args.target = None
    args.choose = False
    args.issue = ''
    if mode:
        from phone_network import resolve
        try:
            args.target = resolve(mode, getattr(args,mode))
        except ValueError as exc:
            if not args.gui:
                parser.error(str(exc))
            args.choose = True
            args.issue = str(exc)
    elif args.gui and not args.usb and args.switch_from is None:
        args.choose = True
    if args.gui:
        from connect_window import connect
        return connect(args, run)
    return run(args)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (EOFError, KeyboardInterrupt):
        sys.exit(130)
