# iPhone_ros · PhoneROS

iPhone の背面 LiDAR で測った距離とカメラの色を組み合わせ、Ubuntu で立体的に表示します。マウスで視点を変え、気になる瞬間をカラー点群（PLY）として保存できます。**3D 表示だけなら ROS のインストールは不要です。**

[導入ガイド](docs/SETUP.md) · [GitHub で動画を見る（1分21秒）](../../releases/tag/v1.2.0) · [AI に渡すプロンプト](AGENT_PROMPT.md) · [ROS 1 の使い方](docs/ROS1.md)

[![Ubuntu のビューアで合成データの部屋を回転する様子。机の上に球と箱がある](docs/media/demo.gif)](../../releases/tag/v1.2.0)

*デモの部屋は合成データです。解説動画は英語ナレーション・日本語字幕付き。キー入力と保存は日英の画面案内で説明します。 [MP4 を保存](../../releases/download/v1.2.0/PhoneROS-Quickstart.mp4) · [字幕ファイル](docs/media/PhoneROS.ja.srt) · [動画の目次](docs/VIDEO.md)*

## まず Ubuntu で試す

1. [PhoneROS-3D.zip](../../releases/download/v1.2.0/PhoneROS-3D.zip) を保存します。ZIP は展開せず、保存したフォルダーで端末を開きます。
2. Ubuntu デスクトップで次のコマンドを実行します。初回だけ表示用パッケージが必要です。

```bash
sudo apt update
sudo apt install python3-numpy python3-pil python3-tk
python3 PhoneROS-3D.zip --demo
```

「テストデータ」と **256 × 192、49,152 点** が表示されたら成功です。左ドラッグで回転し、ホイールで拡大できます。デモは通信しません。

## iPhone の映像に切り替える

1. **準備**　背面 LiDAR を搭載した iPhone（iOS 16 以降）に [PhoneROS を署名してインストール](docs/SETUP.md) します。Tailscale を使う場合は、両端末で先に同じアカウントにサインインします。
2. **iPhone**　「ホーム」→「カメラ」→「背面 RGB-D」を選び、「ROS通信」→「接続を待ち受ける」を押します。PhoneROS を前面に保ちます。
3. **Ubuntu**　デモを閉じ、同じフォルダーで次を実行します。

```bash
python3 PhoneROS-3D.zip --gui
```

4. **接続**　Tailscale、Wi-Fi、USB から選び「接続する」を押します。初回は iPhone の「固定の接続キーを表示」で確認した20文字を、Ubuntu の入力欄だけに入力します。
5. **確認**　緑の Hz 表示と点数を確認し、iPhone をゆっくり動かして点群が更新されれば受信中です。「表示を固定」→「PLY を保存」でその瞬間を残せます。

| 接続方法 | 使う場面 | 準備 |
| --- | --- | --- |
| Tailscale | 離れたネットワークから受信 | Ubuntu と iPhone で同じアカウントを使用。端末一覧から選択 |
| Wi-Fi | 信頼できる同じ LAN で受信 | iPhone の現在の IPv4 を確認。アプリの通信自体は平文 |
| USB | 有線で受信 | データケーブルと usbmuxd。ロックを解除して PC を信頼 |

**接続キーはチャット、Issue、設定ファイルに貼らないでください。** ポート開放は不要です。計測後は iPhone の「ROS通信を停止」を押します。

## 必要なものを選ぶ

[リリース v1.2.0](../../releases/tag/v1.2.0) の「Assets」から入手できます。

| ファイル | 用途 |
| --- | --- |
| `PhoneROS-3D.zip` | カラー点群の表示、デモ、PLY 保存、任意で ROS 1 配信 |
| `PhoneROS-Connect.zip` | 受信周波数の確認、2D プレビュー、画面なしでの ROS 1 配信 |
| `PhoneROS-Setup.zip` | Mac を使わず Ubuntu 24.04 から iPhone に導入する場合の補助ツール。未署名 IPA と両ビューアを同梱 |
| `PhoneROS-unsigned.ipa` | 自分の環境で署名する iPhone 用アプリ。未署名のままでは起動できません |
| `SHA256SUMS` | ダウンロードしたファイルの照合用 |

## ほかにできること

- [インストールとトラブル対処](docs/SETUP.md) で、Mac からのビルド、Ubuntu だけの導入、キーリングの使い方を確認できます。
- [プロンプトをコピー](AGENT_PROMPT.md) して、AI エージェントに環境確認・起動・受信テストを依頼できます。
- [ROS 1 配信とトピック一覧](docs/ROS1.md) には、IMU、画像、深度、点群を RViz で確認する方法があります。
- [開発・テスト手順](docs/DEVELOPMENT.md) では、ソースからの起動と ZIP の再作成を説明します。

実機では USB と Tailscale で背面 RGB-D の受信を確認しました。Tailscale では約 5 Hz の実測例があります。端末や通信状態によって変わります。Wi-Fi 直結は模擬通信で検証しました。保存できるのは1フレームの点群で、部屋全体の地図を合成する機能はありません。
