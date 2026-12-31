import SwiftUI
import Foundation
#if os(iOS)
import UIKit
#endif

extension Console {
    @ViewBuilder func camera(_ s:Snapshot) -> some View {
        Selector(labels:["RGB","深度","3D点群","RGB-D"],index:$mode)
        if config.camera == 0 {
            cameraHint("設定で背面カメラとLiDARをオンにすると、深度と点群を確認できます。")
        } else if mode == 3 && config.camera != 1 {
            cameraHint("RGB-Dは背面LiDAR用です。前面のRGBと深度は別々に確認できます。")
        } else if mode > 0 && config.camera == 1 && !config.lidar {
            cameraHint("背面カメラのLiDARがオフです。設定でオンにしてください。")
        } else if mode == 0 && s.hasRGB {
            RGBPicture(s:s,turns:display.turns).frame(height:365).background(Ink.panel).clipShape(RoundedRectangle(cornerRadius:18))
        } else if mode > 0, let depth = s.depth {
            if mode == 1 {
                DepthPicture(image:depth,display:display,compact:false,rear:config.camera == 1)
            } else if mode == 3 {
                if s.registeredRGB {
                    DepthPicture(image:depth,display:display,compact:false,rear:true,color:s)
                } else {
                    cameraHint("同じフレームで画角の一致するRGBと深度を待っています。")
                }
            } else if depth.intrinsics != nil {
                PointsView(depth:depth,display:display)
            } else {
                cameraHint("この深度フレームには点群変換に必要なカメラ校正値がありません。")
            }
            VStack(alignment:.leading,spacing:12) {
                DepthScale(display:display)
                depthControls
                RowValue("深度解像度","\(depth.width) × \(depth.height)")
                if mode == 3 {
                    Text("同一フレームのRGBと深度を重ねます。濃さと回転は端末表示専用です。")
                        .font(.footnote).foregroundColor(Ink.muted)
                }
            }.tile()
        } else {
            cameraHint(cameraMessage)
        }
        if config.camera != 0 {
            HStack {
                Text("表示の向き  \(display.turns * 90)°").font(.subheadline).foregroundColor(Ink.muted)
                Spacer()
                Button("90° 回転") { display.turns = (display.turns+1)%4 }
                    .foregroundColor(Ink.accent).padding(.vertical,6)
            }
        }
        VStack(spacing:10) {
            Heading(title:"ARトラッキング",note:config.camera == 0 ? "オフ" : "最大 \(config.fps) fps")
            RowValue("カメラ位置  X / Y / Z",vectorLabel(s.pose)+" m")
            RowValue("推定光束",decimal(s.light,0)+" lm")
            RowValue("色温度",decimal(s.kelvin,0)+" K")
        }.tile()
        Text("深度は光軸方向の距離で、暖色ほど近く、寒色ほど遠い位置を示します。点群には現在の1フレームを使います。")
            .font(.footnote).foregroundColor(Ink.muted)
    }
    var cameraMessage: String {
#if os(iOS)
        if !running { return "単体計測を開始すると、選択したカメラの映像を表示します。" }
        if mode > 0 && config.camera == 1 && !Sensors.supportsLiDAR { return "背面LiDARに非対応です。RGBを選んでください。" }
#else
        if config.camera == 2 && mode > 0 { return "サンプルの深度は背面カメラで確認できます。" }
#endif
        return mode == 0 ? "カメラのフレームを待っています。" : "深度データ待ちです。対応するカメラとアクセス権を確認してください。"
    }
    func cameraHint(_ message:String) -> some View {
        VStack(spacing:16) {
            Glyph(kind:2,color:Ink.muted,side:32)
            Text(message).multilineTextAlignment(.center).font(.subheadline)
#if os(iOS)
            if !locked && lidarSupported && (config.camera != 1 || !config.lidar) {
                Button("背面 RGB-D を選択") {
                    config.camera = 1
                    config.lidar = true
                    mode = 3
                    tab = 2
                }.foregroundColor(Ink.accent)
            }
#endif
            Button("設定を開く") { tab = 4 }.foregroundColor(Ink.accent)
        }.padding(18).frame(maxWidth:.infinity,minHeight:190)
            .background(Ink.panel).clipShape(RoundedRectangle(cornerRadius:18))
    }
}

struct RGBPicture: View {
    let s: Snapshot
    let turns: Int
    var body: some View {
#if os(iOS)
        if let frame = s.rgb {
            let orientations: [Image.Orientation] = [.up,.right,.down,.left]
            Image(decorative:frame,scale:1,orientation:orientations[turns]).resizable().scaledToFit()
        }
#else
        Raster(width:Sample.width,height:Sample.height,shades:s.rgb,palette:Ink.roomColors)
            .aspectRatio(4.0/3.0,contentMode:.fit)
#endif
    }
}

struct DepthPicture: View {
    let image: RangeImage
    let display: DisplayOptions
    let compact: Bool
    let rear: Bool
    var color: Snapshot?
    @State private var opacity = 0.45
    // Keep a sensor-space pixel selected as the display rotates.
    @State private var probe: Int?
    private var index: Int {
        guard !compact, let probe, image.z.indices.contains(probe) else { return image.centerIndex }
        return probe
    }
    private var measurement: String {
        guard let depth = image.depth(at:index) else { return "無効" }
        return decimal(depth)+" m"
    }
    var body: some View {
        VStack(spacing:10) {
            GeometryReader { geo in
                let swapped = display.turns % 2 == 1
                let w = CGFloat(swapped ? image.height : image.width)
                let h = CGFloat(swapped ? image.width : image.height)
                let sx = geo.size.width/w, sy = geo.size.height/h
                let scale = compact ? max(sx,sy) : min(sx,sy)
                let x = (CGFloat(index % image.width)+0.5)/CGFloat(image.width)-0.5
                let y = (CGFloat(index / image.width)+0.5)/CGFloat(image.height)-0.5
                let pos = display.orient(V3(Double(x),Double(y)))
                let px = geo.size.width/2 + CGFloat(pos.x)*w*scale
                let py = geo.size.height/2 + CGFloat(pos.y)*h*scale
                ZStack {
                    ZStack {
                        if let color { RGBPicture(s:color,turns:0) }
                        Raster(width:image.width,height:image.height,depths:image.z,palette:Ink.spectrum,display:display)
                            .opacity(color == nil ? 1 : opacity)
                    }
                    .frame(width:scale*CGFloat(image.width),height:scale*CGFloat(image.height))
                    .rotationEffect(.degrees(Double(display.turns)*90))
                    .position(x:geo.size.width/2,y:geo.size.height/2)
                    ZStack {
                        Circle().stroke(Color.black.opacity(0.6),lineWidth:4)
                        Circle().stroke(Color.white,lineWidth:2)
                        Circle().fill(Color.white).frame(width:4,height:4)
                    }.frame(width:17,height:17).position(x:px,y:py)
                    Text(measurement).foregroundColor(.white).font(.system(size:14,weight:.bold,design:.monospaced))
                        .padding(.horizontal,9).padding(.vertical,5)
                        .background(Color.black.opacity(0.72)).clipShape(Capsule())
                        .position(x:min(geo.size.width-50,max(50,px)),y:py > geo.size.height-54 ? py-32 : py+32)
                    if compact {
                        VStack {
                            HStack {
                                Text(rear ? "LiDAR  /  深度" : "前面  /  深度").foregroundColor(.white).font(.system(size:13,weight:.bold))
                                    .padding(.horizontal,10).padding(.vertical,6)
                                    .background(Ink.optical.opacity(0.75)).clipShape(Capsule())
                                Spacer()
                                Glyph(kind:9,color:.white,side:17)
                                    .padding(7).background(Ink.optical.opacity(0.75)).clipShape(Circle())
                            }
                            Spacer()
                        }.padding(12)
                    }
                }
#if os(iOS)
                if !compact {
                    Color.clear.frame(width:geo.size.width,height:geo.size.height)
                        .contentShape(Rectangle())
                        .onTapGesture(coordinateSpace:.local) { point in
                            let u = (point.x-geo.size.width/2)/(w*scale)+0.5
                            let v = (point.y-geo.size.height/2)/(h*scale)+0.5
                            if let pixel = image.pixel(u:Double(u),v:Double(v),turns:display.turns) {
                                probe = pixel
                            }
                        }
                }
#endif
            }.frame(maxWidth:.infinity).frame(height:compact ? 208 : 365)
                .background(Color.black).clipShape(RoundedRectangle(cornerRadius:18))
            if !compact {
                if color != nil {
                    HStack(spacing:10) {
                        Text("RGB")
                        Slider(value:$opacity,in:0...1,step:0.05).accessibilityLabel("深度の濃さ")
                        Text("深度 \(Int((opacity*100).rounded()))%").monospacedDigit()
                    }.font(.footnote).foregroundColor(Ink.muted)
                }
                HStack {
                    Text("(\(index % image.width), \(index / image.width))  "+measurement)
                        .font(.system(size:14,weight:.bold,design:.monospaced))
                    Spacer()
                    if image.hasConfidence {
                        Text("信頼度 "+image.quality(at:index)).font(.footnote).foregroundColor(Ink.muted)
                    }
                }
#if os(iOS)
                HStack {
                    Text("タップで測定位置を変更").foregroundColor(Ink.muted)
                    Spacer()
                    Button("中央に戻す") { probe = nil }.foregroundColor(Ink.accent)
                }.font(.footnote)
#endif
            }
        }
    }
}

struct PointsView: View {
    let depth: RangeImage
    let display: DisplayOptions
    var body: some View {
        // Keep unprojection outside the animation loop.
        CloudViewer(points:depth.points(display),display:display)
    }
}

struct CloudPose {
    var yaw = -0.35, pitch = -0.20, zoom = 1.0
    var offset = CGPoint.zero
    private(set) var yawSpeed = 0.0, pitchSpeed = 0.0
    var moving: Bool { yawSpeed != 0 || pitchSpeed != 0 }

    mutating func turn(_ x:Double,_ y:Double) {
        yaw = (yaw + x).truncatingRemainder(dividingBy:2 * .pi)
        pitch = max(-1.5,min(1.5,pitch + y))
        if abs(pitch) >= 1.5 { pitchSpeed = 0 }
    }
    mutating func pan(_ delta:CGPoint,in size:CGSize) {
        let limitX = size.width * 0.65, limitY = size.height * 0.65
        offset.x = max(-limitX,min(limitX,offset.x + delta.x))
        offset.y = max(-limitY,min(limitY,offset.y + delta.y))
    }
    mutating func magnify(_ factor:Double) {
        zoom = max(0.4,min(4,zoom*factor))
    }
    mutating func stop() { yawSpeed = 0; pitchSpeed = 0 }
    mutating func fling(_ velocity:CGPoint) {
        yawSpeed = max(-6,min(6,Double(velocity.x)/110))
        pitchSpeed = max(-4,min(4,Double(velocity.y)/130))
        if hypot(yawSpeed,pitchSpeed) < 0.18 { stop() }
    }
    mutating func advance(_ seconds:Double) {
        guard moving, seconds > 0 else { return }
        // Exact integral of an exponentially decaying angular velocity.
        let damping = 3.6
        let decay = exp(-damping * seconds)
        let travel = (1-decay)/damping
        turn(yawSpeed*travel,pitchSpeed*travel)
        yawSpeed *= decay
        pitchSpeed *= decay
        if hypot(yawSpeed,pitchSpeed) < 0.025 { stop() }
    }
}

private struct CloudViewer: View {
    let points: [V3]
    let display: DisplayOptions
    @State private var pose = CloudPose()
#if os(iOS)
    @Environment(\.accessibilityReduceMotion) var reduceMotion
    @Environment(\.scenePhase) var phase
    @AppStorage("cloud.inertia") private var inertia = true
    @State private var dragMode = 0
#else
    @GestureState private var drag = CGSize.zero
#endif
    var body: some View {
        VStack(spacing:12) {
            ZStack(alignment:.topLeading) {
                Ink.optical
#if os(iOS)
                CloudPlot(points:points,display:display,yaw:pose.yaw,pitch:pose.pitch,zoom:pose.zoom,offset:pose.offset)
#else
                CloudPlot(points:points,display:display,yaw:pose.yaw+Double(drag.width)/110,
                          pitch:max(-1.5,min(1.5,pose.pitch+Double(drag.height)/130)),zoom:pose.zoom)
#endif
                Text("\(points.count) 点").foregroundColor(.white).font(.caption.monospacedDigit()).padding(10)
                    .background(Ink.optical.opacity(0.8)).clipShape(Capsule()).padding(6)
                if points.isEmpty {
                    Text("表示できる点がありません。深度と信頼度を確認してください。")
                        .font(.footnote).foregroundColor(.white).multilineTextAlignment(.center).padding(20)
                        .frame(maxWidth:.infinity,maxHeight:.infinity)
                }
#if os(iOS)
                CloudGestures(pose:$pose,translate:dragMode == 1,
                              inertia:inertia && !reduceMotion && phase == .active)
                    .frame(maxWidth:.infinity,maxHeight:.infinity)
                    .onChange(of:phase) { if $0 != .active { pose.stop() } }
                    .onChange(of:reduceMotion) { if $0 { pose.stop() } }
                    .onChange(of:inertia) { if !$0 { pose.stop() } }
#endif
            }.frame(height:330).clipShape(RoundedRectangle(cornerRadius:15))
                .contentShape(Rectangle())
#if os(iOS)
            HStack(spacing:10) {
                Picker("1本指の操作",selection:$dragMode) {
                    Text("回転").tag(0)
                    Text("移動").tag(1)
                }.pickerStyle(.segmented).onChange(of:dragMode) { _ in pose.stop() }
                Button("リセット") { pose = CloudPose() }
                    .foregroundColor(Ink.accent).font(.subheadline).padding(.vertical,6)
            }
            HStack {
                Text(pose.moving ? "タップで回転を停止" : "2本指で移動・ピンチで拡縮")
                    .foregroundColor(pose.moving ? Ink.accent : Ink.muted)
                Spacer(minLength:3)
                if reduceMotion {
                    Text("視差効果を減らす設定がオン").foregroundColor(Ink.muted)
                } else {
                    Toggle("慣性",isOn:$inertia).fixedSize()
                }
            }.font(.footnote)
#else
                .gesture(DragGesture(minimumDistance:3)
                    .updating($drag) { value,state,_ in state = value.translation }
                    .onEnded { value in
                        pose.turn(Double(value.translation.width)/110,Double(value.translation.height)/130)
                    })
#endif
            HStack(spacing:8) {
                control("↶","左へ回転") {pose.turn(-.pi/8,0)}
                control("↷","右へ回転") {pose.turn(.pi/8,0)}
                Spacer(minLength:2)
                control("−","縮小") {pose.magnify(1/1.2)}
                Text(decimal(pose.zoom,1)+"×").font(.system(size:13,weight:.bold,design:.monospaced))
                control("＋","拡大") {pose.magnify(1.2)}
            }
#if !os(iOS)
            HStack {
                Text("ドラッグで回転").foregroundColor(Ink.muted)
                Spacer()
                Button("視点をリセット") { pose = CloudPose() }.foregroundColor(Ink.accent)
            }.font(.subheadline)
#endif
        }.tile()
    }
    func control(_ text:String,_ name:String,_ action:@escaping ()->Void) -> some View {
        Button(action:{ pose.stop(); action() }) {
            Text(text).font(.system(size:21,weight:.medium)).frame(width:44,height:40)
                .background(Ink.raised).clipShape(RoundedRectangle(cornerRadius:10))
        }.buttonStyle(.plain).accessibilityLabel(name)
    }
}

#if os(iOS)
// UIKit supplies the actual release velocity and the number of fingers. The
// parent scroll view continues to handle gestures that begin outside the plot.
private struct CloudGestures: UIViewRepresentable {
    @Binding var pose: CloudPose
    let translate: Bool
    let inertia: Bool

    func makeCoordinator() -> Coordinator { Coordinator(self) }
    func makeUIView(context:Context) -> UIView {
        let surface = UIView()
        surface.isMultipleTouchEnabled = true
        let c = context.coordinator
        let pan = UIPanGestureRecognizer(target:c,action:#selector(Coordinator.pan(_:)))
        let pinch = UIPinchGestureRecognizer(target:c,action:#selector(Coordinator.pinch(_:)))
        let tap = UITapGestureRecognizer(target:c,action:#selector(Coordinator.tap))
        pan.delegate = c
        pinch.delegate = c
        surface.addGestureRecognizer(pan)
        surface.addGestureRecognizer(pinch)
        surface.addGestureRecognizer(tap)
#if PHONE_ROS_TEST && targetEnvironment(simulator)
        if ProcessInfo.processInfo.environment["PHONE_ROS_CHECK"] == "spin" {
            DispatchQueue.main.asyncAfter(deadline:.now()+0.4) { [weak c] in
                c?.release(CGPoint(x:330,y:65))
            }
        }
#endif
        return surface
    }
    func updateUIView(_ surface:UIView, context:Context) {
        context.coordinator.owner = self
        if !pose.moving { context.coordinator.invalidate() }
    }
    static func dismantleUIView(_ view:UIView, coordinator:Coordinator) {
        coordinator.invalidate()
    }

    @MainActor final class Coordinator: NSObject, UIGestureRecognizerDelegate {
        var owner: CloudGestures
        private var translating = false
        private var previousDrag = CGPoint.zero
        private var clock: CADisplayLink?
        private var previous = 0.0
        init(_ owner:CloudGestures) { self.owner = owner }

        func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer,
                               shouldRecognizeSimultaneouslyWith other: UIGestureRecognizer) -> Bool {
            gestureRecognizer.view === other.view
        }
        func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer,
                               shouldBeRequiredToFailBy other: UIGestureRecognizer) -> Bool {
            guard let scroll = other.view as? UIScrollView else { return false }
            return other === scroll.panGestureRecognizer
        }
        @objc func tap() {
            invalidate()
            owner.pose.stop()
        }
        @objc func pan(_ gesture:UIPanGestureRecognizer) {
            guard let surface = gesture.view else { return }
            switch gesture.state {
            case .began:
                tap()
                translating = owner.translate || gesture.numberOfTouches > 1
                previousDrag = .zero
                fallthrough
            case .changed:
                // Never fling when lifting the last finger of a two-finger pan.
                if gesture.numberOfTouches > 1 { translating = true }
                // Resetting the recognizer's translation also clears its velocity.
                let total = gesture.translation(in:surface)
                let delta = CGPoint(x:total.x-previousDrag.x,y:total.y-previousDrag.y)
                previousDrag = total
                if translating { owner.pose.pan(delta,in:surface.bounds.size) }
                else { owner.pose.turn(Double(delta.x)/110,Double(delta.y)/130) }
            case .ended:
                if !translating { release(gesture.velocity(in:surface)) }
            default: tap()
            }
        }
        @objc func pinch(_ gesture:UIPinchGestureRecognizer) {
            if gesture.state == .began {
                tap()
                translating = true
            }
            if gesture.state == .changed || gesture.state == .ended {
                owner.pose.magnify(Double(gesture.scale))
                gesture.scale = 1
            }
        }
        func release(_ velocity:CGPoint) {
            guard owner.inertia else { return }
            invalidate()
            owner.pose.fling(velocity)
            guard owner.pose.moving else { return }
            previous = CACurrentMediaTime()
            let link = CADisplayLink(target:self,selector:#selector(step(_:)))
            link.preferredFramesPerSecond = 60
            link.add(to:.main,forMode:.common)
            clock = link
        }
        @objc private func step(_ link:CADisplayLink) {
            guard owner.inertia, owner.pose.moving else { tap(); return }
            let now = link.targetTimestamp
            owner.pose.advance(max(0,now-previous))
            previous = now
            if !owner.pose.moving {
                invalidate()
#if PHONE_ROS_TEST && targetEnvironment(simulator)
                if ProcessInfo.processInfo.environment["PHONE_ROS_CHECK"] == "spin" {
                    precondition(owner.pose.yaw > 0.42 && owner.pose.yaw < 0.50)
                    let cache = FileManager.default.urls(for:.cachesDirectory,in:.userDomainMask)[0]
                    try! Data("ok".utf8).write(to:cache.appendingPathComponent("orbit-check"),options:.atomic)
                }
#endif
            }
        }
        func invalidate() {
            clock?.invalidate()
            clock = nil
        }
    }
}
#endif
