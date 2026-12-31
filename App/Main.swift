import SwiftUI
import Foundation

@main struct PhoneROS: App {
    var body: some Scene {
        WindowGroup {
            Console()
        }
    }
}

struct Console: View {
    @State var tab = 0
    @State var mode = 1
    @State var graph = 0
    @State var held: Snapshot?
    @State var shownAxes: Set<Int> = [0,1,2]
#if os(iOS)
    @StateObject var link = Link()
    @StateObject var sensors = Sensors()
    @Environment(\.scenePhase) var phase
    @State var config = Options.load()
    @State var display = DisplayOptions.load()
    @State var local = false
    @State var revealKey = false
    @State var renewConfirmation = false
#if PHONE_ROS_TEST && targetEnvironment(simulator)
    @State var fixture: Snapshot?
    var running: Bool { sensors.running || fixture != nil }
    var frame: Snapshot { fixture ?? sensors.display }
#else
    var running: Bool { sensors.running }
    var frame: Snapshot { sensors.display }
#endif
    var locked: Bool { running || link.active }
    var badge: String {
#if PHONE_ROS_TEST && targetEnvironment(simulator)
        if fixture != nil { return "テストデータ" }
#endif
        if link.online { return "ROS 送信中" }
        if link.active { return running ? "計測中・接続待ち" : "接続待ち" }
        return running ? "単体計測" : "停止中"
    }
    var body: some View {
        layout(frame)
#if PHONE_ROS_TEST && targetEnvironment(simulator)
            .onAppear { simulatorCheck() }
            .onChange(of:link.feedback) { if $0 == "ci-check" { sendTestFrame() } }
#endif
            .onChange(of:config) { value in
                value.save()
                if !value.channels.contains(where: { $0.rawValue == graph }) {
                    graph = value.channels.first?.rawValue ?? 0
                }
                if value.camera == 1 && (!value.lidar || !Sensors.supportsLiDAR) { mode = 0 }
            }
            .onChange(of:display) { $0.save() }
            .onChange(of:tab) { _ in held = nil; revealKey = false }
            .onChange(of:link.active) { _ in revealKey = false }
            .onChange(of:running) { if !$0 { held = nil } }
            .onChange(of: link.online) { ok in
                revealKey = false
                if ok && link.active && !running && phase != .background { sensors.start(link,config) }
                if !ok && !local { sensors.stop() }
            }
            .onChange(of: phase) { p in
                if p == .background { stopEverything() }
            }
    }
    func stopEverything() {
        held = nil
        revealKey = false
        local = false
        sensors.stop()
        link.stop()
    }
    func primary() {
        if running || link.active {
            stopEverything()
        } else {
            local = true
            sensors.start(link,config)
        }
    }
#else
    @State var config = Options(location:true,microphone:true,proximity:true,camera:1)
    @State var display = DisplayOptions()
    @State private var base = Date()
    @State private var accumulated = 0.0
    @State private var playing = true
    var running: Bool { playing }
    var locked: Bool { false }
    var badge: String { playing ? "サンプル" : "サンプル停止中" }
    var body: some View {
        TimelineView(.periodic(from:base, by:0.2)) { context in
            let t = accumulated + (playing ? max(0,context.date.timeIntervalSince(base)) : 0)
            layout(Sample.stream(t,config,includeRoom:tab == 0 || tab == 2))
        }
    }
    func primary() {
        if playing { accumulated += max(0,Date().timeIntervalSince(base)) }
        else { base = Date() }
        playing.toggle()
    }
#endif

    private func layout(_ sample: Snapshot) -> some View {
        VStack(spacing:0) {
            header(sample)
            ScrollView {
                VStack(alignment:.leading,spacing:12) {
                    measurementStatus
#if os(iOS)
                    if !sensors.warnings.isEmpty {
                        VStack(alignment:.leading,spacing:6) {
                            ForEach(sensors.warnings,id:\.self) { s in
                                Text(s).font(.footnote).foregroundColor(Ink.warning)
                            }
                        }.tile()
                    }
#endif
                    switch tab {
                    case 0: home(sample)
                    case 1: graphs(held ?? sample)
                    case 2: camera(held ?? sample)
                    case 3: networking
                    default: settings
                    }
                }
                .padding(.horizontal,16).padding(.vertical,12)
                .frame(maxWidth:640,alignment:.leading)
                .frame(maxWidth:.infinity)
            }.id(tab)
            bar
        }
        .foregroundColor(Ink.paper)
        .background(Ink.base.ignoresSafeArea())
        .tint(Ink.accent)
    }

    private func header(_ s:Snapshot) -> some View {
        let statusColor = running ? Ink.success : (locked ? Ink.warning : Ink.muted)
        return HStack(spacing:10) {
            Glyph(kind:5,color:Ink.panel,side:22)
                .frame(width:34,height:34).background(Ink.paper).clipShape(RoundedRectangle(cornerRadius:9))
            VStack(alignment:.leading,spacing:3) {
                HStack(spacing:6) {
                    Text("PhoneROS").font(.system(size:12,weight:.semibold)).foregroundColor(Ink.muted)
                    HStack(spacing:4) {
                        Circle().fill(statusColor).frame(width:6,height:6)
                        Text(badge).font(.system(size:10,weight:.semibold))
                    }.foregroundColor(statusColor).padding(.horizontal,7).padding(.vertical,3)
                        .background(statusColor.opacity(0.11)).clipShape(Capsule())
                }
                Text(["ホーム","グラフ","カメラ","ROS通信","設定"][tab])
                    .font(.system(size:20,weight:.semibold))
            }.lineLimit(1).minimumScaleFactor(0.75)
            Spacer(minLength:0)
#if os(iOS)
            if running || locked {
                HStack(spacing:5) {
                    if (tab == 1 || tab == 2) && running {
                        Button {
                            held = held == nil ? s : nil
                        } label: {
                            Image(systemName:held == nil ? "pause.fill":"play.fill")
                                .frame(width:44,height:44).foregroundColor(Ink.accent)
                                .background(Ink.panel).clipShape(Circle())
                        }.accessibilityLabel(held == nil ? "表示を固定" : "ライブに戻る")
                    } else if running {
                        Text(clockLabel(s.elapsed)).font(.subheadline.monospacedDigit()).foregroundColor(Ink.muted)
                    }
                    Button(action:primary) {
                        Image(systemName:"stop.fill").frame(width:44,height:44)
                            .foregroundColor(Ink.danger).background(Ink.danger.opacity(0.11)).clipShape(Circle())
                    }.accessibilityLabel(link.active ? "計測・待受を停止" : "計測を停止")
                }.buttonStyle(.plain)
            } else if tab == 1 || tab == 2 {
                Button(action:primary) {
                    Label("開始",systemImage:"play.fill").font(.subheadline.weight(.semibold))
                        .padding(.horizontal,16).frame(height:44)
                        .foregroundColor(.white).background(Ink.accent).clipShape(Capsule())
                }.buttonStyle(.plain).disabled(!config.hasSensors).accessibilityLabel("単体計測を開始")
            }
#else
            Button(action:primary) {
                Glyph(kind:running ? 6 : 7,color:Ink.accent,side:21)
                    .frame(width:44,height:44).background(Ink.panel).clipShape(Circle())
            }.buttonStyle(.plain).accessibilityLabel(running ? "一時停止" : "再生")
#endif
        }.padding(.horizontal,16).padding(.top,12).padding(.bottom,10)
            .background(Ink.base).overlay(Rectangle().fill(Ink.line).frame(height:0.5),alignment:.bottom)
    }

    @ViewBuilder private var measurementStatus: some View {
#if os(iOS)
        if !config.hasSensors {
            Button("計測するセンサを選択") {tab = 4}.foregroundColor(Ink.warning)
        }
        if let held {
            Text("\(clockLabel(held.elapsed)) の表示を固定中。計測と通信は続きます。")
                .font(.footnote).foregroundColor(Ink.warning)
        }
        if !locked && tab != 0 && tab != 4 && (config.camera > 0 || config.microphone || config.location) {
            Text([config.camera == 1 ? "背面カメラ" : (config.camera == 2 ? "前面カメラ" : ""),
                  config.location ? "位置情報" : "", config.microphone ? "マイク" : ""]
                .filter { !$0.isEmpty }.joined(separator:"・")+"を使用します")
                .font(.footnote).foregroundColor(Ink.muted)
        }
#endif
    }

    private var bar: some View {
        HStack(spacing:4) {
            ForEach(0..<5,id:\.self) { i in
                let active = i == tab
                let color = active ? Ink.accent : Ink.muted
                let text = ["ホーム","グラフ","カメラ","ROS通信","設定"][i]
                Button { tab = i } label: {
                    VStack(spacing:3) {
#if os(iOS)
                        let symbols = ["square.grid.2x2","waveform.path.ecg","camera","antenna.radiowaves.left.and.right","slider.horizontal.3"]
                        Image(systemName:symbols[i]).font(.system(size:19,weight:.medium))
                            .foregroundColor(color).frame(height:23)
#else
                        Glyph(kind:i,color:color,side:21)
#endif
                        Text(text).font(.system(size:11,weight:.semibold))
                            .foregroundColor(color).lineLimit(1)
                    }.frame(maxWidth:.infinity).frame(height:51)
                        .background(active ? Ink.panel : Color.clear).clipShape(RoundedRectangle(cornerRadius:13))
                        .contentShape(Rectangle())
                }.buttonStyle(.plain).accessibilityLabel(text)
            }
        }.padding(.horizontal,10).padding(.vertical,8)
            .background(Ink.base).overlay(Rectangle().fill(Ink.line).frame(height:0.5),alignment:.top)
    }
}

extension View {
    func tile() -> some View {
        self.padding(16).frame(maxWidth:.infinity,alignment:.leading)
            .background(Ink.panel).clipShape(RoundedRectangle(cornerRadius:20))
            .overlay(RoundedRectangle(cornerRadius:20).stroke(Ink.line,lineWidth:0.6))
    }
}

struct ActionButton: View {
    let title: String
    let icon: String
    var stop = false
    let action: () -> Void
    var body: some View {
        Button(action:action) {
#if os(iOS)
            Label(title,systemImage:icon)
                .font(.system(size:16,weight:.semibold))
                .foregroundColor(stop ? Ink.danger : .white).frame(maxWidth:.infinity).frame(height:48)
                .background(stop ? Ink.danger.opacity(0.1) : Ink.accent).clipShape(Capsule())
#else
            Text(title).foregroundColor(Ink.accent)
#endif
        }.buttonStyle(.plain)
    }
}

struct RowValue: View {
    let title, value: String
    init(_ title:String,_ value:String) { self.title = title; self.value = value }
    var body: some View {
        HStack(spacing:10) {
            Text(title).font(.system(size:14)).foregroundColor(Ink.muted)
            Spacer(minLength:4)
            Text(value).font(.system(size:15,weight:.medium)).monospacedDigit()
                .multilineTextAlignment(.trailing)
        }.padding(.vertical,3)
    }
}

struct Heading: View {
    let title: String
    var note = ""
    var body: some View {
        HStack(spacing:8) {
            Text(title).font(.system(size:16,weight:.semibold))
            Spacer(minLength:2)
            if !note.isEmpty { Text(note).font(.caption).foregroundColor(Ink.muted) }
        }
    }
}

struct Selector: View {
    let labels: [String]
    @Binding var index: Int
    var body: some View {
        HStack(spacing:3) {
            ForEach(labels.indices,id:\.self) { i in
                Button { index = i } label: {
                    Text(labels[i]).font(.system(size:14,weight:.semibold))
                        .foregroundColor(i == index ? Ink.accent : Ink.muted)
                        .frame(maxWidth:.infinity).frame(height:40)
                        .background(i == index ? Ink.panel : Color.clear)
                        .clipShape(RoundedRectangle(cornerRadius:10))
                }.buttonStyle(.plain)
            }
        }.padding(3).background(Ink.raised).clipShape(RoundedRectangle(cornerRadius:13))
    }
}
