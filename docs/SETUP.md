# セットアップと最初の受信

[README](../README.md) · [動画と目次](VIDEO.md) · [AI 用プロンプト](../AGENT_PROMPT.md) · [ROS 1](ROS1.md)

Ubuntu でデモだけ試す場合は手順 1 まで。iPhone に PhoneROS 1.2 が入っている場合は手順 2 を飛ばせます。

## 1. Ubuntu の表示環境を準備する

確認環境は Ubuntu 24.04 デスクトップ、システムの Python 3 です。3D 表示には NumPy、Pillow、Tk が必要です。画面のない SSH セッションではウィンドウを開けません。

1. GitHub の[リリース v1.2.0](../../../releases/tag/v1.2.0) で「Assets」を開き、`PhoneROS-3D.zip` と `SHA256SUMS` を同じフォルダーに保存します。「Source code (zip)」は開発用です。
2. 保存先で右クリックして「端末で開く」を選びます。次の照合で `PhoneROS-3D.zip: OK` または「完了」が表示されることを確認します。不一致の場合は起動せず、同じリリースから取得し直してください。

```bash
sha256sum --check --ignore-missing SHA256SUMS
sudo apt update
sudo apt install python3-numpy python3-pil python3-tk
python3 PhoneROS-3D.zip --demo
```

3. 机と球が見えたら、左ドラッグで回転、右ドラッグで移動、ホイールで拡大・縮小、`R` で視点リセットを試します。日本語が四角くなる場合は `sudo apt install fonts-noto-cjk` を実行し、ビューアを開き直します。
4. 「テストデータ」は合成した1フレームです。実機に進むときはデモを閉じます。

## 2. iPhone に PhoneROS を入れる

アプリは iOS 16 以降に対応します。カラー点群には **背面 LiDAR** が必要です。LiDAR がない機種でも、対応センサーの計測や通常のカメラ画像を利用できます。iOS アプリの名前は「PhoneROS」です。

### A. Mac と Xcode がある場合

1. 「Code」→「Download ZIP」でソースをダウンロードして展開するか、Git で取得します。Mac で `PhoneROS.xcodeproj` を開きます。
2. Xcode の設定で自分の Apple Account を追加し、iPhone を Mac とペアリングします。
3. ターゲット「PhoneROS」の「Signing & Capabilities」で自動署名を有効にし、自分の Team と固有の Bundle Identifier を指定します。署名用の変更はローカルに留めます。
4. 実行先に iPhone を選び、Run します。開発者モードが必要な場合は、iPhone の「設定」→「プライバシーとセキュリティ」→「デベロッパモード」から画面の指示に従います。再起動が必要になる場合があります。

Apple の [実機での実行手順](https://developer.apple.com/documentation/xcode/running-your-app-on-simulated-or-physical-devices) と [開発者モードの説明](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device) も参照してください。

### B. Ubuntu 24.04 から導入する場合

`PhoneROS-Setup.zip` は Ubuntu 24.04 デスクトップの amd64 / arm64 用です。未署名の IPA と受信ツールを含みます。実機へのインストールには自分で署名する必要があります。Apple の認証情報をエージェントやチャットに渡さないでください。

1. リリースから `PhoneROS-Setup.zip` と `SHA256SUMS` を取得し、両方のあるフォルダーで実行します。1行目は ZIP 全体、2行目は同梱 IPA の照合です。この段階ではインストールされません。

```bash
sha256sum --check --ignore-missing SHA256SUMS
python3 PhoneROS-Setup.zip --verify
```

2. USB データケーブルで対象の iPhone だけを接続し、ロックを解除します。ツールが行う変更を確認した上で次を一般ユーザーとして起動します。

```bash
python3 PhoneROS-Setup.zip
```

3. ホーム内の `PhoneROS-1.2` または別名の新規フォルダーにファイルを保存します。必要に応じて USB 用パッケージと第三者製の [iloader 2.4.8](https://github.com/nab138/iloader/releases/tag/v2.4.8) の追加を提案します。導入する場合は表示された一覧を確認して `y` を選びます。既存の iloader があるときはそちらを起動します。
4. 信頼できる PC でのみ iPhone の「信頼」を承認します。iloader で対象の iPhone を選び、認証は自分で行います。「IPA をインポート」から端末に表示された `PhoneROS-unsigned.ipa` を選んで署名・インストールします。他のアプリに影響する証明書の取り消しを求められたら、影響を確認するまでキャンセルしてください。
5. 必要な場合に限り iPhone の開発者モードとプロファイルの信頼を確認します。署名期限が切れた場合は再署名が必要です。アプリ本体や接続キーを削除する前に、署名状態を確認してください。

この方法でも表示用の3パッケージは手順 1 で導入します。受信 ZIP はセットアップ時に表示された保存先にもあります。USB 認識だけを診断するには `python3 PhoneROS-Setup.zip --usb` を使えます。

## 3. 接続経路を一つ決める

| 方法 | 事前準備 | Ubuntu の接続画面 |
| --- | --- | --- |
| Tailscale | [iPhone 版](https://tailscale.com/download/ios) と [Linux 版](https://tailscale.com/download/linux) を導入。同じアカウントで両方を接続します。別の Wi-Fi やモバイル回線でも使えます | 「Tailscale」で自分の iPhone を選択。見つからない場合は「再検出」 |
| Wi-Fi | 信頼できる同一 LAN に接続。Ubuntu は有線でも可。ゲスト Wi-Fi の端末間隔離に注意 | 「Wi-Fi」に **iPhone 側** の現在のプライベート IPv4 を入力。候補が表示されても実機で照合します |
| USB | `sudo apt install usbmuxd libimobiledevice-utils` を実行。ケーブルで iPhone を1台だけ接続し、ロックを解除して PC を信頼 | 「USB」を選択。テザリングや手動のポート転送は不要 |

Ubuntu の無線接続判定には `ip` コマンド（`iproute2`）を使います。Tailscale はローカル CLI で同じ所有者の iOS 端末を取得し、接続時に選択したノードと `tailscale0` の経路を確認します。Wi-Fi はゲートウェイを経由しないプライベート IPv4 を対象にします。

**ネットワーク上の注意**　Ubuntu から iPhone の TCP 49200 に接続します。PhoneROS は接続キーで認証しますが、アプリ単体ではその後の画像・深度・センサーデータを暗号化しません。信頼できないネットワークでは Wi-Fi 直結を避け、Tailscale または USB を利用してください。ルーターでインターネット向けにポートを開放しないでください。待受中は別の経路からも接続を試みられるため、使用後は待受を止めます。

## 4. iPhone で待受を開始する

| ホーム | ROS通信 | 表示例 |
| --- | --- | --- |
| <img src="media/PhoneROS-simulator.png" width="207" alt="ホーム画面のカメラ選択欄"> | <img src="media/PhoneROS-network.png" width="207" alt="接続を待ち受けるボタン"> | <img src="media/PhoneROS-rgbd.png" width="207" alt="合成データによる RGB-D 表示"> |

シミュレータの画面例です。[3D 点群の表示例](media/PhoneROS-points.png) も参照できます。実際のセンサー計測は実機で行います。

1. 計測と待受が停止した状態で「ホーム」の **カメラ** を押し、「背面 RGB-D」を選びます。「単体計測を開始」を押す必要はありません。
2. 「設定」で使うセンサーだけを有効にします。点群の表示にマイクや位置情報は不要です。カメラと、必要に応じてローカルネットワークへのアクセスを許可します。
3. 「ROS通信」→「接続を待ち受ける」を押します。認証が完了すると計測が始まります。**アプリをバックグラウンドにすると待受と計測が止まります。** 他のアプリを開いた後は、PhoneROS に戻り待受を再確認します。

## 5. Ubuntu で受信する

```bash
python3 PhoneROS-3D.zip --gui
```

<img src="media/chooser.png" width="490" alt="Tailscale、Wi-Fi、USB を選べる接続画面。表示は架空の端末">

1. 接続先を確認して「接続する」を押します。初回は iPhone の「ROS通信」で「固定の接続キーを表示」を押し、20文字を Ubuntu のマスクされた欄に入力して「3D で接続」を押します。空白とハイフンは省略できます。
2. 緑の Hz 表示、解像度、点数を確認します。iPhone を少し動かし、**フレームが更新されていること**も確認します。再接続中は以前の画像が残ることがあります。
3. 「RGB」と「深度」で色を切り替えられます。縦撮影なら「90° 回転」を試します。「表示を固定」中も受信と ROS 配信は続きます。「PLY を保存」は表示中の1フレームの XYZ（右・下・前、単位 m）と RGB を保存します。
4. 終了時はウィンドウを閉じ、iPhone の「ROS通信を停止」を押します。iPhone 1台につき受信は同時に1接続です。「接続先」を押すと現在の受信を終了して選択画面に戻ります。切断時は同じ経路で再試行します。

### 端末から接続先を指定する場合

次のうち1行だけ実行します。例の IP は自分の iPhone に合わせて変更してください。

```bash
python3 PhoneROS-3D.zip --gui --tailscale
python3 PhoneROS-3D.zip --gui --wifi 192.168.1.50
python3 PhoneROS-3D.zip --gui --usb
```

Tailscale の候補が複数ある場合は `--tailscale` の後に端末名または Tailscale IPv4 を指定します。GUI なしで Hz を見る場合は USB で `python3 PhoneROS-Connect.zip`、2D のプレビューは `python3 PhoneROS-Connect.zip --view` を使います。終了は Ctrl+C です。ROS への同時配信は [ROS 1 の手順](ROS1.md) に進んでください。

## 6. 接続キーを自分の PC に保存する場合

通常はその都度入力できます。保存する場合は GNOME のログインキーリング（Secret Service）を使います。接続キーを引数、環境変数、テキスト、スクリーンショット、チャットに残さないでください。

1. 自分の iPhone を USB で1台だけ接続し、キーリングのロックを解除します。
2. 次のコマンドを実行します。キーは非表示の入力欄にだけ入力します。

```bash
sudo apt install python3-gi gir1.2-secret-1 gnome-keyring
python3 PhoneROS-3D.zip --save-key
```

3. 同じ iPhone の Tailscale 接続でも保存キーを使う場合は、両端末の Tailscale と USB 接続を維持して次を実行します。表示された端末を確認し、一致する場合だけ `yes` と入力します。以前の関連付けは置き換わります。

```bash
python3 PhoneROS-3D.zip --pair-tailscale
```

複数台あれば末尾に対象の Tailscale 端末名を指定します。関連付けはユーザー設定内の `phoneros-3d/connections.json` に保持し、接続キーは書き込みません。Wi-Fi 直結はアドレスが再利用されるため、接続のたびに入力します。

- 保存したキーを更新するには再度 `--save-key` を使います。削除するには対象の iPhone を USB 接続し、`python3 PhoneROS-3D.zip --forget-key` を実行します。
- キーが漏れた場合は iPhone で通信を止め、「ROS通信」→「キーを再発行」を使います。古いキーは使えなくなります。

## 困ったとき

| 症状 | 確認すること |
| --- | --- |
| `No module named …` | 手順 1 のパッケージと `/usr/bin/python3` を確認。仮想環境ではシステムのパッケージが見えない場合があります |
| 背面 RGB-D がない | 背面 LiDAR 対応状況を確認。非対応なら通常カメラや IMU を選び、Connect 版で周波数を確認 |
| iPhone が一覧にない | Tailscale の接続と同じアカウントを確認し「再検出」。Ubuntu で `tailscale status` を手元だけで確認。生の出力は共有しません |
| Wi-Fi がつながらない | 現在の iPhone の IPv4、ローカルネットワーク権限、同一 LAN、端末間隔離の有無を確認 |
| 認証に失敗 | 他の受信アプリを閉じ、待受中の iPhone のキーを再確認。保存済みなら必要に応じて更新 |
| 「RGB-D 待ち」「更新なし」 | カメラ権限、背面 RGB-D、アプリが前面か、待受が有効かを確認。JPEG と深度の両方が同じ時刻で届く必要があります |
| 点群が動かない | 「表示を再開」が出ていれば押す。赤い再接続表示の場合は通信を確認 |
| USB が認識されない | データ転送対応ケーブル、ロック解除、PC の信頼、usbmuxd、接続台数を確認。別の通信中にサービスを再起動しないでください |
