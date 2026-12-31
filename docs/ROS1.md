# 既存の ROS 1 環境に配信する

[README](../README.md) · [接続の準備](SETUP.md)

ROS 1 Noetic は [2025年5月31日に公式サポートが終了](https://index.ros.org/r/ros/) しました。このページは既存環境向けです。Ubuntu 24.04 上の 3D デモと表示には ROS は不要です。ROS 2 への直接配信には対応していません。

## 1. ROS Master を用意する

`rospy`、`sensor_msgs`、`geometry_msgs`、`std_msgs` が Python 3 から使える環境で実行します。各端末で ROS 環境を読み込んでください。下記は標準パスの例です。既存の Master を使う場合は新しい `roscore` を起動せず、接続先と公開範囲を確認してください。

```bash
source /opt/ros/noetic/setup.bash
python3 -c 'import rospy, sensor_msgs, geometry_msgs, std_msgs'
roscore
```

## 2. 受信と配信を同時に開始する

iPhone で背面 RGB-D を選び「ROS通信」の待受を開始します。1台の iPhone に接続できる受信側は一つです。すでにビューアを使っている場合は、保存が必要なフレームを確認してから終了してください。別の端末で ZIP のあるフォルダーを開き、次の接続方法から一つだけ実行します。3D 版の `--ros` は `--gui` と併用できません。

```bash
source /opt/ros/noetic/setup.bash
python3 PhoneROS-3D.zip --tailscale --ros
```

| 用途 | 代わりに使うコマンド |
| --- | --- |
| 3D と USB | `python3 PhoneROS-3D.zip --usb --ros` |
| 3D と Wi-Fi | `python3 PhoneROS-3D.zip --wifi 192.168.1.50 --ros` |
| USB で画面なし | `python3 PhoneROS-Connect.zip --ros` |
| USB で 2D 表示 | `python3 PhoneROS-Connect.zip --ros --view` |

IP は例です。必要なら `--ns /phone1` でトピックの接頭辞を変更します。Tailscale に複数の iPhone がある場合は、`--tailscale` の直後に対象の端末名を指定します。接続キーはプロンプトで非表示入力します。

## 3. トピックと RViz を確認する

別の端末で実行します。周波数の測定は Ctrl+C で終わります。

```bash
source /opt/ros/noetic/setup.bash
rostopic list | grep '^/iphone/'
rostopic hz /iphone/camera/rgbd/color/image_raw
rostopic hz /iphone/camera/rgbd/points
rviz
```

RViz は Fixed Frame を `iphone_camera_optical` にし、Add → PointCloud2 から Topic に `/iphone/camera/rgbd/points`、Color Transformer に `RGB8` を選びます。点群は購読中だけ生成します。IMU などは iPhone で対応するセンサーをオンにします。配信の終了は Ubuntu のウィンドウを閉じるか Ctrl+C を押し、iPhone の待受も停止します。

## 4. 同期した RGB-D

背面ARKitの同一フレームで取得したJPEGとsceneDepthだけを組み合わせる。受信側で時刻が一致しない場合や片方が欠けた場合は組を破棄する。前面の深度は対象外。1.1以前のアプリで試す場合は、背面LiDARを選択した場合に限り `--legacy-rear` を追加する。古いアプリの通信にはカメラ種別がない。

| /iphone/camera/rgbd 以下 | 内容 |
|---|---|
| color/image_raw | sensor_msgs/Image、rgb8。深度解像度に合わせたカラー画像 |
| depth/image_raw | sensor_msgs/Image、32FC1。深度値をm単位で保持 |
| color/camera_info, depth/camera_info | sensor_msgs/CameraInfo。深度解像度に換算した同一の内部パラメータ |
| overlay | sensor_msgs/Image、rgb8。0.5〜5 mの疑似カラーを45%で重ね、無効画素は元のカラーを表示 |
| points | sensor_msgs/PointCloud2。購読時にXYZとRGBを生成。無効座標はNaN |

上記は同じstamp、同じ解像度、同じ光学フレームを使う。既定のframe_idは `iphone_camera_optical`。RVizのFixed Frameにもこれを指定する。RTAB-Mapの `rtabmap_msgs/RGBDImage` または旧 `rtabmap_ros/RGBDImage` が導入されていれば、さらに単一メッセージの `/iphone/camera/rgbd` を配信する。元のJPEGと深度のトピックも従来どおり配信する。

~~~bash
rostopic hz /iphone/camera/rgbd/color/image_raw
rostopic hz /iphone/camera/rgbd/depth/image_raw
rosrun rqt_image_view rqt_image_view /iphone/camera/rgbd/overlay
~~~

## 5. センサーのトピック一覧（接頭辞 /iphone）

|末尾|型と意味|
|---|---|
|imu/data|sensor_msgs/Imu。Core Motionの姿勢xyzw、補正済み角速度rad/s、重力除去済みuserAccelerationをm/s²に換算。北基準ではなく初期方位任意、Z鉛直。共分散未知|
|gravity, accel, gyro|geometry_msgs/Vector3Stamped。重力、重力を含む生加速度（いずれもApple符号でm/s²）、生角速度rad/s。独立した時刻|
|magnetic_field|sensor_msgs/MagneticField。未補正磁場T|
|pressure, relative_altitude|sensor_msgs/FluidPressure（Pa）、std_msgs/Float64（開始時からのm）|
|baro, altitude|JSON [kPa, 相対高度m]、[海抜m, accuracy, precision]|
|steps|JSON [歩数, 距離m, 上り階数, 下り階数, ペースs/m, 歩/s]。未取得値は-1|
|fix, gps|sensor_msgs/NavSatFix、JSON [緯度, 経度, 楕円体高m, 水平精度m, 垂直精度m, 速度m/s, 進行方位deg]。Core Locationの融合位置。精度・速度・方位の負値は無効|
|heading|JSON [磁北方位, 真北方位, 精度] deg|
|device, battery|JSON [電池残量0–1, 電池状態, 近接0/1, 熱状態0–3]、sensor_msgs/BatteryState。未取得残量・近接は-1。電池・熱状態オフで近接のみの場合は熱状態が-1でbattery配信なし、熱状態は温度ではない|
|camera/image/compressed, camera/camera_info|sensor_msgs/CompressedImage JPEG、CameraInfo。長辺目安960px、センサ向き。RGB用内部パラメータ|
|camera/depth, camera/confidence|sensor_msgs/Image。深度32FC1 m、背面の信頼度mono8（0–2）。前面は深度があるフレームのみ。深度とRGBは同解像度・同時刻とは限らない|
|camera/pose|geometry_msgs/PoseStamped。追跡正常時のARKitワールド内のカメラ姿勢。Y上、視線−Z。開始ごとに原点リセット|
|light|JSON [ARKit推定光束lm, 色温度K]。照度計の生値ではない|
|audio/pcm, audio/info|std_msgs/UInt8MultiArrayのFloat32 little endianモノラル音声、std_msgs/StringのJSON（stamp,hz,frames,format）。別トピックなので欠落時の対応に注意|
|event, feedback|JSON ["tap"]、PC→iPhoneのstd_msgs/String（200文字まで）|

表のJSONは原則 std_msgs/String で {"stamp": UNIX秒, "values": [...]}。端末軸は縦持ち画面を手前にして右X、上Y、手前Z。静止水平・画面上向きでaccel.zは約−9.81、imu/dataの加速度はほぼ0を想定。ROSの静止時+gを期待する推定器に直結しない。車体との外部キャリブレーション、TF配信、外部システムとの時刻同期は未実装。起動時の壁時計と稼働時間の差を使ってセンサ時刻をUNIX秒に換算。実験前にPCと端末の時計を合わせ、共通の動作でオフセットとドリフトを検証する。use_sim_timeはオフ。
