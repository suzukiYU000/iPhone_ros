import SwiftUI
import Foundation

func vectorLabel(_ v: V3?, _ digits:Int = 2) -> String {
    guard let v else { return "—" }
    return [v.x,v.y,v.z].map {decimal($0,digits)}.joined(separator:"  ")
}

extension Console {
    @ViewBuilder func home(_ s:Snapshot) -> some View {
#if os(iOS)
        if running { dashboard(s) }
        else { setup }
#else
        dashboard(s)
#endif
    }

#if os(iOS)
    @ViewBuilder private var setup: some View {
        VStack(spacing:16) {
            HStack {
                Label("単体計測",systemImage:"waveform").font(.headline)
                Spacer()
                Text("iPhone").font(.subheadline).foregroundColor(Ink.muted)
            }
            VStack(spacing:6) {
                Text("00:00:00").font(.system(size:46,weight:.medium)).monospacedDigit()
                Text("計測時間").font(.footnote).foregroundColor(Ink.muted)
            }.padding(.vertical,12)
            if locked {
                Text("PCの認証が完了すると計測を始めます。").font(.subheadline).foregroundColor(Ink.muted)
                ActionButton(title:"接続状態を確認",icon:"antenna.radiowaves.left.and.right") { tab = 3 }
            } else {
                ActionButton(title:"単体計測を開始",icon:"play.fill",action:primary)
                    .disabled(!config.hasSensors).opacity(config.hasSensors ? 1 : 0.5)
            }
        }.tile()
        HStack(spacing:12) {
            Menu {
                ForEach([25,50,100,200],id:\.self) { hz in
                    Button("\(hz) Hz") { config.hz = hz; config.motion = true }
                }
                Button("オフ") { config.motion = false }
            } label: {
                quickSetting("モーション",config.motion ? "\(config.hz) Hz" : "オフ","waveform.path.ecg")
            }
            Menu {
                Button("オフ") {config.camera = 0}
                Button("背面 RGB") {config.camera = 1; config.lidar = false; mode = 0}
                if lidarSupported {
                    Button("背面 RGB-D") {config.camera = 1; config.lidar = true; mode = 3}
                }
                Button("前面") {config.camera = 2; mode = 0}
            } label: {
                quickSetting("カメラ",cameraLabel,"camera")
            }
        }.disabled(locked)
        VStack(spacing:12) {
            Button { tab = 3 } label: {
                HStack(spacing:12) {
                    Image(systemName:"antenna.radiowaves.left.and.right").foregroundColor(Ink.accent)
                        .font(.title3).frame(width:28)
                    VStack(alignment:.leading,spacing:5) {
                        Text("ROS通信").font(.headline)
                        Text(link.active ? link.status : "USB または Wi-Fi で Ubuntu に接続")
                            .font(.footnote).foregroundColor(Ink.muted)
                    }
                    Spacer()
                    Image(systemName:"chevron.right").font(.footnote.weight(.semibold)).foregroundColor(Ink.muted)
                }.frame(minHeight:44).contentShape(Rectangle())
            }.buttonStyle(.plain)
            Divider()
            Button { tab = 4 } label: {
                HStack(spacing:12) {
                    Image(systemName:"slider.horizontal.3").foregroundColor(Ink.accent)
                        .font(.title3).frame(width:28)
                    VStack(alignment:.leading,spacing:5) {
                        Text("センサ設定").font(.headline)
                        Text([config.magnetic ? "磁場" : "",config.altitude ? "気圧" : "",
                              config.steps ? "歩数" : "",config.battery ? "電池" : "",
                              config.proximity ? "近接" : "",config.location ? "位置情報" : "",
                              config.microphone ? "マイク" : ""].filter{ !$0.isEmpty }.joined(separator:"・"))
                            .font(.footnote).foregroundColor(Ink.muted).multilineTextAlignment(.leading)
                    }
                    Spacer()
                    Image(systemName:"chevron.right").font(.footnote.weight(.semibold)).foregroundColor(Ink.muted)
                }.frame(minHeight:44).contentShape(Rectangle())
            }.buttonStyle(.plain)
        }.tile()
    }
    private var cameraLabel: String {
        if config.camera == 0 { return "オフ" }
        if config.camera == 2 { return "前面" }
        return config.lidar && lidarSupported ? "背面 RGB-D" : "背面 RGB"
    }
    private func quickSetting(_ name:String,_ value:String,_ icon:String) -> some View {
        VStack(alignment:.leading,spacing:14) {
            HStack(spacing:6) {
                Image(systemName:icon).foregroundColor(Ink.accent)
                Text(name).font(.subheadline).foregroundColor(Ink.muted)
            }
            HStack {
                Text(value).font(.system(size:19,weight:.semibold)).foregroundColor(Ink.paper)
                    .lineLimit(1).minimumScaleFactor(0.73)
                Spacer(minLength:2)
                Image(systemName:"chevron.up.chevron.down").font(.footnote.weight(.semibold)).foregroundColor(Ink.muted)
            }
        }.tile()
    }
#endif

    @ViewBuilder func dashboard(_ s:Snapshot) -> some View {
        if let depth = s.depth {
            Button { mode = config.camera == 1 && s.registeredRGB ? 3 : 1; tab = 2 } label: {
                DepthPicture(image:depth,display:display,compact:true,rear:config.camera == 1)
            }.buttonStyle(.plain).accessibilityLabel("深度を開く、中央 \(decimal(depth.center)) メートル")
        } else if s.hasRGB {
            Button { mode = 0; tab = 2 } label: {
                RGBPicture(s:s,turns:display.turns).frame(height:208).frame(maxWidth:.infinity)
                    .background(Ink.panel).clipShape(RoundedRectangle(cornerRadius:18))
            }.buttonStyle(.plain).accessibilityLabel("RGBを開く")
        } else if config.camera > 0 {
            cameraHint(cameraMessage)
        }
        if config.motion {
            Button {graph = Channel.linear.rawValue; tab = 1} label: {
                PlotCard(sample:s,channel:.linear,compact:true,timeIndex:display.timeIndex)
            }.buttonStyle(.plain).accessibilityLabel("線形加速度のグラフを開く")
        }
        if config.motion || config.magnetic {
            VStack(alignment:.leading,spacing:10) {
                Heading(title:"モーション",note:"X   /   Y   /   Z")
                if config.motion {
                    RowValue("加速度  m/s²",vectorLabel(s[.acceleration].latest))
                    RowValue("角速度  rad/s",vectorLabel(s[.rotation].latest))
                    RowValue("重力  m/s²",vectorLabel(s.gravity))
                }
                if config.magnetic {RowValue("磁場  µT",vectorLabel(s[.magnetic].latest,1))}
            }.tile()
        }
        if config.motion {
            VStack(alignment:.leading,spacing:4) {
                Heading(title:"端末の姿勢",note:"度")
                if let a = s.attitude {AttitudePlot(angles:a)}
                AxisValues(value:s.attitude.map {V3($0.x*180 / .pi,$0.y*180 / .pi,$0.z*180 / .pi)},
                           labels:["Roll","Pitch","Yaw"],digits:1)
            }.tile()
        }
        otherReadings(s)
    }

    @ViewBuilder private func otherReadings(_ s: Snapshot) -> some View {
        if config.altitude || config.location {
            VStack(spacing:9) {
                Heading(title:"環境・位置")
                if config.altitude {
                    RowValue("気圧",decimal(s[.pressure].latest?.x,1)+" hPa")
                    RowValue("相対高度",decimal(s[.height].latest?.x)+" m")
                    RowValue("海抜高度",decimal(s.altitude,1)+" m")
                }
                if config.location {
                    RowValue("緯度 / 経度",decimal(s.fix?.latitude,5)+"  "+decimal(s.fix?.longitude,5))
                    RowValue("水平精度",decimal(s.fix?.accuracy,1)+" m")
                    RowValue("速度",decimal(s.fix.flatMap { $0.speed >= 0 ? $0.speed : nil })+" m/s")
                    RowValue("楕円体高",decimal(s.fix?.altitude,1)+" m")
                    RowValue(s.trueNorth ? "方位（真北）" : "方位（磁北）",decimal(s.heading,1)+"°")
                }
            }.tile()
        }
        if config.steps {
            VStack(spacing:8) {
                Heading(title:"歩行")
                RowValue("歩数",s.steps.map { "\($0) 歩" } ?? "—")
                RowValue("距離",decimal(s.distance,1)+" m")
                RowValue("上り / 下り", (s.floorsUp.map(String.init) ?? "—")+" / "+(s.floorsDown.map(String.init) ?? "—")+" 階")
                RowValue("歩調",decimal(s.cadence)+" 歩/s")
                RowValue("ペース",decimal(s.pace)+" s/m")
            }.tile()
        }
        if config.microphone {
            Button {graph = Channel.audio.rawValue; tab = 1} label: {
                PlotCard(sample:s,channel:.audio,compact:true)
            }.buttonStyle(.plain).accessibilityLabel("マイク波形を開く")
        }
        if config.battery || config.proximity {
            VStack(spacing:8) {
                Heading(title:"デバイス")
                if config.battery {
                    RowValue("バッテリー",decimal(s.battery.map {$0*100},0)+" %")
                    RowValue("熱状態",s.thermalLabel)
                }
                if config.proximity { RowValue("近接",s.proximity.map {$0 ? "近い":"遠い"} ?? "—") }
            }.tile()
        }
        if config.camera > 0 {
            VStack(spacing:8) {
                Heading(title:"カメラ",note:config.camera == 1 ? "背面":"前面")
                RowValue("推定光束 / 色温度",decimal(s.light,0)+" lm  "+decimal(s.kelvin,0)+" K")
                RowValue("AR位置  m",vectorLabel(s.pose))
                RowValue("中央の深度",decimal(s.depth?.center)+" m")
            }.tile()
        }
        Button("センサ設定を開く") { tab = 4 }.foregroundColor(Ink.accent)
    }

    @ViewBuilder func graphs(_ s:Snapshot) -> some View {
        let choices = config.channels
        if let channel = choices.first(where: { $0.rawValue == graph }) ?? choices.first {
#if os(iOS)
            HStack(spacing:8) {
                Menu {
                    ForEach(choices,id:\.rawValue) { c in
                        Button {graph = c.rawValue} label: {
                            if c == channel { Label(c.label,systemImage:"checkmark") }
                            else { Text(c.label) }
                        }
                    }
                } label: {
                    HStack(spacing:6) {
                        Text(channel.label).font(.system(size:16,weight:.semibold)).foregroundColor(Ink.paper)
                        Image(systemName:"chevron.down").font(.caption.weight(.semibold)).foregroundColor(Ink.accent)
                    }.padding(.horizontal,12).frame(minHeight:44).background(Ink.panel).clipShape(Capsule())
                }.fixedSize()
                Spacer(minLength:0)
                if channel != .audio {
                    Selector(labels:channel.windows.map { "\($0)秒" },index:$display.timeIndex)
                        .frame(maxWidth:205)
                }
            }
#else
            VStack(spacing:7) {
                HStack(spacing:6) {
                    ForEach(Array(choices.prefix(4)),id:\.rawValue) { c in
                        graphButton(c.rawValue,active:c == channel)
                    }
                }
                if choices.count > 4 {
                    HStack(spacing:6) {
                        ForEach(Array(choices.dropFirst(4)),id:\.rawValue) { c in
                            graphButton(c.rawValue,active:c == channel)
                        }
                    }
                }
            }
            if channel != .audio {
                Selector(labels:channel.windows.map { "\($0) 秒" },index:$display.timeIndex)
            }
#endif
            let axes = channel.axes == 1 ? [0] : shownAxes.sorted()
            let seconds = Double(channel.windows[display.timeIndex])
            let values = s[channel].window(seconds).values
            PlotCard(sample:s,channel:channel,compact:false,timeIndex:display.timeIndex,axes:axes)
            if channel.axes == 3 {
                HStack(spacing:8) {
                    ForEach(0..<3,id:\.self) { i in
                        let active = shownAxes.contains(i)
                        Button {
                            if !active { shownAxes.insert(i) }
                            else if shownAxes.count > 1 { shownAxes.remove(i) }
                        } label: {
                            Text((active ? "●  " : "○  ")+["X","Y","Z"][i])
                                .font(.subheadline.bold()).foregroundColor(active ? Ink.axes[i] : Ink.muted)
                                .frame(maxWidth:.infinity).frame(height:44)
                                .background(active ? Ink.axes[i].opacity(0.13) : Ink.panel)
                                .clipShape(RoundedRectangle(cornerRadius:12))
                        }.buttonStyle(.plain)
                    }
                }
            }
            if values.isEmpty {
                Text(running ? "センサの応答待ちです。取得状況と権限を確認してください。" : "計測を始めると波形を表示します。")
                    .font(.footnote).foregroundColor(Ink.muted)
                Button("センサ設定を開く") {tab = 4}.foregroundColor(Ink.accent)
            } else {
                statistics(values,channel,axes)
            }
            Text(channel == .audio ? "最新の音声バッファの波形です。音量はデジタル信号の実効値です。" :
                    "縦軸は選択した軸の表示範囲に合わせて調整します。統計には画面に表示している標本を使います。")
                .font(.footnote).foregroundColor(Ink.muted)
        } else {
            VStack(alignment:.leading,spacing:12) {
                Heading(title:"グラフに表示するセンサがオフです")
                Text("モーション、地磁気、気圧・高度、マイクのいずれかをオンにしてください。").font(.subheadline)
                Button("センサ設定を開く") {tab = 4}.foregroundColor(Ink.accent)
            }.tile()
        }
    }
    private func statistics(_ values:[Reading],_ channel:Channel,_ axes:[Int]) -> some View {
            VStack(spacing:10) {
                Heading(title:"表示区間の統計",note:channel.unit)
                HStack {
                    Text("軸").frame(width:20)
                    ForEach(["最小","平均","最大"],id:\.self) { key in
                        Text(key).frame(maxWidth:.infinity,alignment:.trailing)
                    }
                }.font(.caption).foregroundColor(Ink.muted)
                ForEach(axes,id:\.self) { i in
                    let numbers = values.map { $0.v[i] }
                    let avg = numbers.reduce(0,+)/Double(numbers.count)
                    HStack {
                        Text(channel.axes == 1 ? "•" : ["X","Y","Z"][i]).foregroundColor(Ink.axes[i]).frame(width:20)
                        statistic(numbers.min(),channel)
                        statistic(avg,channel)
                        statistic(numbers.max(),channel)
                    }.font(.system(size:14,weight:.medium,design:.monospaced))
                }
            }.tile()
    }
    func statistic(_ n:Double?,_ channel:Channel) -> some View {
        Text(decimal(n,channel.digits)).frame(maxWidth:.infinity,alignment:.trailing)
    }
    func graphButton(_ i:Int,active:Bool) -> some View {
        Button {graph = i} label: {
            Text(Channel.allCases[i].label).font(.system(size:13,weight:.semibold))
                .lineLimit(1).minimumScaleFactor(0.75)
                .frame(maxWidth:.infinity).frame(height:38)
                .foregroundColor(active ? Color.white : Ink.muted)
                .background(active ? Ink.accent : Ink.panel)
                .clipShape(RoundedRectangle(cornerRadius:11))
        }.buttonStyle(.plain)
    }
}

struct AxisValues: View {
    let value: V3?
    var labels = ["X","Y","Z"]
    let digits: Int
    var active = [0,1,2]
    var body: some View {
        HStack(spacing:6) {
            ForEach(0..<3,id:\.self) { i in
                HStack(spacing:5) {
                    Text(labels[i]).font(.system(size:12,weight:.bold))
                    Text(decimal(value?[i],digits)).font(.system(size:15,weight:.semibold,design:.monospaced))
                        .lineLimit(1).minimumScaleFactor(0.68)
                }.foregroundColor(Ink.axes[i]).opacity(active.contains(i) ? 1 : 0.35).frame(maxWidth:.infinity,alignment:.leading)
            }
        }
    }
}

struct PlotCard: View {
    let sample: Snapshot
    let channel: Channel
    let compact: Bool
    var timeIndex = 2
    var axes = [0,1,2]
    var body: some View {
        let seconds = Double(channel.windows[timeIndex])
        let trace = sample[channel].window(seconds)
        let active = channel.axes == 1 ? [0] : axes
        VStack(spacing:13) {
            HStack(spacing:8) {
                Text(channel.label).font(.system(size:16,weight:.semibold))
                Text(channel.unit).font(.subheadline).foregroundColor(Ink.muted)
                Spacer()
                if channel == .audio {
                    Text(decimal(sample.sampleRate,0)+" Hz").font(.caption).foregroundColor(Ink.muted)
                } else if channel != .height && channel != .pressure {
                    Text(channel == .magnetic ? "MAG" : "IMU").font(.caption.bold()).foregroundColor(Ink.muted)
                }
                if compact {Glyph(kind:8,side:16)}
            }
            if trace.values.isEmpty {
                Text("データ待ち").font(.footnote)
                    .foregroundColor(Ink.muted).frame(height:62)
            } else {
                Traces(trace:trace,channel:channel,axes:active,seconds:seconds,compact:compact).frame(height:compact ? 104 : 215)
                if !compact {
                    let span = (trace.values.last?.t ?? 0)-(trace.values.first?.t ?? 0)
                    HStack {
                        Text(channel == .audio ? decimal(span*1000,1)+" ms 前":"\(Int(seconds)) 秒前")
                        Spacer()
                        Text("0 秒")
                    }.font(.caption).foregroundColor(Ink.muted)
                }
                if channel.axes == 3 {
                    AxisValues(value:trace.latest,digits:channel.digits,active:active)
                        .padding(10).background(Ink.raised).clipShape(RoundedRectangle(cornerRadius:13))
                } else {
                    RowValue(channel == .audio ? "音量" : "現在値",
                             channel == .audio ? decimal(sample.db,1)+" dBFS" : decimal(trace.latest?.x,channel.digits)+" "+channel.unit)
                }
            }
        }.tile()
    }
}
