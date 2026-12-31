"""PhoneROS USB credentials in the desktop Secret Service, one per paired phone."""
import hmac
import re


def _keyring():
    import gi
    gi.require_version('Secret', '1')
    from gi.repository import Secret
    schema = Secret.Schema.new('jp.lab.PhoneROS.USB', Secret.SchemaFlags.NONE,
                               {'device': Secret.SchemaAttributeType.STRING})
    return Secret, schema


def lookup(device):
    if not device:
        return None
    try:
        api, schema = _keyring()
        key = api.password_lookup_sync(schema, {'device': device}, None)
        if key and re.fullmatch('[0-9A-F]{20}', key):
            return key
    except Exception:
        # A desktop keyring is optional. Never fall back to a credential file.
        return None
    return None


def manage(action):
    import bridge
    import phone_usb
    try:
        _, device = phone_usb.usb_device()
        if not device:
            raise SystemExit('USB端末を識別できません。')
        api, schema = _keyring()
        attrs = {'device': device}
        if action == 'forget':
            removed = api.password_clear_sync(schema, attrs, None)
            print('保存した接続キーを削除しました。' if removed else '保存済みのキーはありません。')
            return 0
        if action != 'save':
            raise ValueError('unknown action')
        key = bridge.read_key()
        saved = api.password_store_sync(schema, attrs, api.COLLECTION_DEFAULT,
                                        'PhoneROS · iPhone USB 接続キー', key, None)
        if not saved or not hmac.compare_digest(lookup(device) or '', key):
            raise SystemExit('キーリングへの保存を確認できませんでした。')
        print('Ubuntuのキーリングに接続キーを保存し、読み戻して一致を確認しました。')
        return 0
    except OSError as exc:
        raise SystemExit(f'USB端末を確認できません。{exc}') from None
    except Exception:
        raise SystemExit('キーリングを利用できません。Ubuntuのログイン状態を確認してください。') from None


def pair_tailscale(name):
    """Bind only after the operator matches the USB device to a specific node."""
    import phone_network as net
    import phone_usb
    try:
        _, device = phone_usb.usb_device()
    except OSError as exc:
        raise SystemExit(f'USB端末を確認できません。{exc}') from None
    if not lookup(device):
        raise SystemExit('USB接続を保ち、先に --save-key で接続キーを保存してください。')
    peers = [p for p in net.iphones() if not name or name in (p.address, p.name)]
    if len(peers) != 1 or not peers[0].online:
        raise SystemExit('オンラインのiPhoneを1台だけ指定してください。端末名かTailscale IPv4で選べます。')
    peer = peers[0]
    print('Tailscale  ' + peer.label)
    answer = input('USB接続中のiPhoneと同じ端末ですか？ 既存の関連付けを置き換えます [yes/N] ')
    if answer.strip().lower() != 'yes':
        print('変更しませんでした。')
        return 0
    try:
        net.register(peer, device)
    except OSError:
        raise SystemExit('関連付けの保存に失敗しました。設定フォルダの権限を確認してください。') from None
    print('次回からこのTailscale端末でキーリングを使用します。')
    return 0
