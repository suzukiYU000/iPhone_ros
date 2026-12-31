# ソースから実行する

[README](../README.md) · [利用者向けセットアップ](SETUP.md)

## Ubuntu

以下はソースのルートで実行します。3D ビューアの表示用に Python 3、NumPy、Pillow、Tk が必要です。

```bash
python3 . --demo
python3 scripts/build.py
python3 build/PhoneROS-3D.zip --help
python3 build/PhoneROS-Connect.zip --help
```

`scripts/build.py` は対象ファイルを列挙して2種類の Python ZIP と `build/SHA256SUMS` を作成します。同じソースと Python・圧縮ライブラリの組み合わせで再現できるよう、アーカイブ内の日時と順序を固定しています。端末の設定やキーリングは読みません。

| 場所 | 役割 |
| --- | --- |
| `App/` と `PhoneROS.xcodeproj` | iOS のセンサー取得、カメラ、待受、認証、表示 |
| `bridge.py`、`rgbd.py` | ストリームの受信、同期、画像処理、ROS 1 配信 |
| `phone_usb.py`、`phone_network.py`、`phone_keys.py` | USB、Tailscale、LAN、任意のキーリング連携 |
| `__main__.py`、`receiver3d.py` | 3D 版の起動と受信管理 |
| `cloud3d.py`、`geometry3d.py`、`example3d.py` | 点群の操作、描画、PLY 保存、オフラインデモ |
| `connect_window.py`、`network_window.py` | 接続ダイアログ |
| `scripts/ubuntu-setup.py` | Ubuntu 用セットアップ ZIP の起動処理 |

### テスト

```bash
sudo apt install xvfb xauth python3-numpy python3-pil python3-tk
xvfb-run -a -s '-screen 0 1600x1000x24 -nolisten tcp' bash scripts/test.sh
```

テストはローカルの仮想画面、ソケット、合成フレームを使用します。実機や既存の受信処理は操作しません。ROS メッセージのシリアライズ検証は `rosbags` がない場合だけスキップします。追加で確認する場合は `python3-venv` がある環境で以下を実行します。

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install rosbags==0.11.11
.venv/bin/python test_bridge.py
```

## iPhone アプリ

Mac と Xcode で [実機に署名して実行](SETUP.md) できます。開発者アカウントや秘密鍵を CI に登録せず、未署名 IPA を作る場合とシミュレータをテストする場合のコマンドは次の通りです。

```bash
bash scripts/ios-build.sh device
bash scripts/ios-build.sh simulator
```

[GitHub Actions の iOS ワークフロー](../.github/workflows/ios.yml) も手動実行できます。シミュレータでは合成データを使用します。実機の LiDAR や通信経路は別途確認してください。

### Ubuntu 用セットアップ ZIP

`build/PhoneROS-unsigned.ipa` と同名の `.sha256` ファイルを用意し、次を実行します。独自に署名済みのアプリやプロビジョニングプロファイルは配布に含めないでください。

```bash
python3 scripts/build.py --with-ipa
python3 build/PhoneROS-Setup.zip --verify
(cd build && sha256sum -c SHA256SUMS)
```

公開前に配布対象とコミット履歴を確認します。署名設定、接続情報、個人を識別できるログ、実機の画像、点群、計測データは共有しないでください。
