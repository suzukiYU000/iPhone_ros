# 1分21秒で見る PhoneROS

[GitHub 上で再生する](../../../releases/tag/v1.2.0) · [MP4 を保存する](../../../releases/download/v1.2.0/PhoneROS-Quickstart.mp4) · [日本語字幕（SRT）](media/PhoneROS.ja.srt) · [コマンドをコピーする](SETUP.md)

英語の合成ナレーションと日本語の焼き込み字幕で進みます。キー入力と PLY 保存は、音声を止めて日英の画面案内を表示します。画面は iPhone シミュレータ、Ubuntu の実際のビューア、模擬接続による例です。

https://github.com/user-attachments/assets/e5ad0e63-c444-44bc-8dad-5c2b1385046f

| 時間 | 内容 | 操作 |
| --- | --- | --- |
| 0:00 | 何ができるか | iPhone の深度を Ubuntu のカラー点群に変換 |
| 0:06 | デモ | iPhone や ROS なしで部屋を表示 |
| 0:11 | ダウンロード | Releases から `PhoneROS-3D.zip` を取得 |
| 0:17 | Python の準備 | NumPy、Pillow、Tk を導入 |
| 0:23 | 3D 表示 | `python3 PhoneROS-3D.zip --demo` を実行 |
| 0:30 | 実機の要件 | iOS 16 以降と背面 LiDAR を確認 |
| 0:35 | 署名 | Xcode で Team、Bundle Identifier、実行先を選択 |
| 0:41 | カメラ | ホームで「背面 RGB-D」を選択 |
| 0:48 | 受信準備 | 「ROS通信」で待受を開始 |
| 0:54 | Tailscale | 両端末を同じアカウントで接続。PhoneROS に戻り待受を再確認 |
| 0:59 | 実機を選択 | `python3 PhoneROS-3D.zip --gui` を実行 |
| 1:06 | 接続キー | iPhone で表示し、Ubuntu の専用欄に入力 |
| 1:12 | 点群の更新 | 緑の Hz 表示と動きを確認 |
| 1:16 | 保存 | 「表示を固定」→「PLY を保存」 |

Wi-Fi 直結、USB、Mac がない場合の導入手順は [セットアップガイド](SETUP.md) にあります。
