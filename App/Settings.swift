import SwiftUI

extension Console {
    @ViewBuilder var networking: some View {
        VStack(spacing:12) {
            Heading(title:"ROS 1 Noetic",note:"TCP 49200")
#if os(iOS)
            RowValue("状態",link.status)
            if link.active {
                RowValue("Wi-Fi",link.ip)
                RowValue("USB","ポート 49200")
                if !link.online {
                    Button {
                        revealKey.toggle()
                    } label: {
                        Label(revealKey ? "接続キーを隠す" : "固定の接続キーを表示",
                              systemImage:revealKey ? "eye.slash" : "eye")
                        .font(.subheadline.bold()).foregroundColor(Ink.accent)
                    }.padding(.vertical,5)
                    if revealKey {
                        Text(link.groupedKey).font(.system(size:19,weight:.bold,design:.monospaced))
                            .textSelection(.enabled).lineLimit(1).minimumScaleFactor(0.65).privacySensitive()
                        Text("空白を除く20文字をUbuntuで入力してください。")
                            .font(.footnote).foregroundColor(Ink.muted)
                    }
                }
            }
            if link.online {
                RowValue("送信", "\(link.sentRate) 件/s")
                RowValue("破棄", "\(link.dropRate) 件/s")
            }
            ActionButton(title:link.active ? "ROS通信を停止" : "接続を待ち受ける",
                         icon:link.active ? "stop.fill" : "antenna.radiowaves.left.and.right",
                         stop:link.active) {
                if link.active {
                    link.stop()
                    if !local {sensors.stop()}
                } else { link.start() }
            }.disabled(!config.hasSensors).opacity(config.hasSensors ? 1 : 0.45)
            Text(local ? "通信を止めても単体計測は続きます。" : "Ubuntuの認証が完了すると計測を開始します。")
                .font(.footnote).foregroundColor(Ink.muted)
            if link.online {
                Button("イベントを記録") {link.emit("event",["tap"])}.foregroundColor(Ink.accent)
                if !link.feedback.isEmpty { Text("ROS  •  "+link.feedback) }
            }
            if !link.active {
                Divider()
                Text("接続キーはこのiPhoneのキーチェーンに保存されます。")
                    .font(.footnote).foregroundColor(Ink.muted)
                Button("キーを再発行") { renewConfirmation = true }
                    .foregroundColor(Ink.danger).frame(minHeight:44)
                    .confirmationDialog("以前の接続キーは無効になります。再発行しますか？",
                                        isPresented:$renewConfirmation,titleVisibility:.visible) {
                        Button("キーを再発行",role:.destructive) { link.renewKey() }
                        Button("キャンセル",role:.cancel) {}
                    }
            }
#else
            RowValue("状態","オフライン")
            RowValue("送信","0 件/s")
            RowValue("破棄","0 件/s")
            Text("サンプルのデータは端末内で生成します。実際の接続と送信はiPhoneで利用できます。")
                .font(.subheadline).foregroundColor(Ink.muted)
#endif
        }.tile()
#if os(iOS)
        DisclosureGroup("Ubuntuから接続する方法") {
            instructions.padding(.top,12)
        }.tile()
#else
        instructions.tile()
#endif
        Text("通信は暗号化されません。信頼できるLANか、Wi-Fiを切ったUSB接続を使用してください。")
            .font(.footnote).foregroundColor(Ink.muted)
    }

    private var instructions: some View {
        VStack(alignment:.leading,spacing:12) {
            Text("PhoneROSを前面にしたまま、Ubuntuでダウンロード先の端末を開きます。")
            Text("python3 PhoneROS-Connect.zip").font(.system(size:13,design:.monospaced)).foregroundColor(Ink.accent)
            Text("入力欄が出たらキーを入力します。Connected と Hz が出れば受信中です。Ctrl+C で終了します。")
            Text("RGB-Dの表示には --view、ROS 1 配信には --ros を追加します。")
            Text("Wi-Fiの場合は --host の後ろに上のIPアドレスを指定します。")
        }.frame(maxWidth:.infinity,alignment:.leading).font(.subheadline)
    }

    @ViewBuilder var settings: some View {
#if os(iOS)
        if locked {
            Text("表示は計測中も変更できます。センサの変更は計測と待受を停止してから行ってください。").font(.footnote).foregroundColor(Ink.warning)
        }
#else
        Text("サンプルデータを表示中です。設定を変えてもカメラやマイクは起動しません。")
            .font(.footnote).foregroundColor(Ink.muted)
#endif
        VStack(spacing:12) {
            VStack(spacing:13) {
                Heading(title:"カメラ・AR")
                Picker("カメラ",selection:$config.camera) {
                    Text("オフ").tag(0);Text("背面").tag(1);Text("前面").tag(2)
                }.pickerStyle(.segmented)
                if config.camera != 0 {
                    Stepper("最大 \(config.fps) fps",value:$config.fps,in:1...15)
                }
                if config.camera == 1 {
                    if lidarSupported {
                        Toggle("LiDAR 深度",isOn:$config.lidar)
                    }
                    if config.lidar && lidarSupported {
                        Toggle("信頼度",isOn:$config.confidence)
                        Text("「カメラ」→「RGB-D」で重ね合わせを表示します。Ubuntu版 1.2 で同期画像と色付き点群を配信できます。")
                            .font(.footnote).foregroundColor(Ink.muted)
                    }
#if os(iOS)
                    if !Sensors.supportsLiDAR { Text("この端末は背面LiDAR深度に非対応です。").font(.footnote).foregroundColor(Ink.warning) }
#endif
                }
            }.tile()
            VStack(spacing:16) {
                Heading(title:"モーション・環境")
                Toggle("加速度・角速度・姿勢",isOn:$config.motion)
                Toggle("地磁気",isOn:$config.magnetic)
                if config.motion || config.magnetic {
                    Picker("目標周波数",selection:$config.hz) {
                        ForEach([25,50,100,200],id:\.self){Text("\($0) Hz").tag($0)}
                    }.pickerStyle(.segmented)
                }
                Divider()
                Toggle("気圧・高度",isOn:$config.altitude)
                Toggle("歩数・距離",isOn:$config.steps)
                Divider()
                Toggle("位置情報と方位",isOn:$config.location)
                Toggle("マイク音声",isOn:$config.microphone)
                Toggle("近接（画面消灯あり）",isOn:$config.proximity)
                Toggle("電池・熱状態",isOn:$config.battery)
            }.tile()
        }.disabled(locked).font(.system(size:16))
        VStack(alignment:.leading,spacing:12) {
            Heading(title:"表示",note:"送信データには影響しません")
            Text("グラフの表示時間").font(.subheadline)
            Selector(labels:["1秒 / 10秒","3秒 / 30秒","5秒 / 60秒"],index:$display.timeIndex)
            Text("右側の秒数は気圧と相対高度に適用します。").font(.footnote).foregroundColor(Ink.muted)
            depthControls
        }.tile()
#if os(iOS)
        Text("設定はこの端末に保存します。起動し直すと位置情報・マイク・近接はオフに戻ります。バックグラウンドに移ると計測と待受を停止します。")
            .font(.footnote).foregroundColor(Ink.muted)
        Button("初期設定に戻す") {
            config = Options()
            display = DisplayOptions()
            shownAxes = [0,1,2]
            mode = 1
        }.foregroundColor(Ink.accent).disabled(locked)
        Text("PhoneROS 1.2").font(.caption).foregroundColor(Ink.muted)
#endif
    }

    var lidarSupported: Bool {
#if os(iOS)
        return Sensors.supportsLiDAR
#else
        return true
#endif
    }

    @ViewBuilder var depthControls: some View {
        Text("深度と点群の色分け").font(.subheadline)
        Selector(labels:["0.2–2 m","0.5–5 m","0.5–10 m"],index:$display.distanceIndex)
        if config.camera == 1 && config.lidar && config.confidence && lidarSupported {
            Text("点群の信頼度").font(.subheadline)
            Selector(labels:["すべて","中以上","高のみ"],index:$display.minConfidence)
        }
    }
}
