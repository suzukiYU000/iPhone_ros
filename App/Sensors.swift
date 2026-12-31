#if os(iOS)
import SwiftUI
import CoreMotion
import CoreLocation
import AVFoundation
import ARKit
import CoreImage
import UIKit
import simd

final class Sensors:NSObject, ObservableObject, CLLocationManagerDelegate, ARSessionDelegate {
    @Published var warnings = [String]()
    @Published private(set) var display = Snapshot()
    @Published private(set) var running = false
    private var readings = Snapshot()
    private var displayTimer: Timer?
    private let gravityScale = 9.80665
    let motion = CMMotionManager(), alt = CMAltimeter(), steps = CMPedometer()
    let gps = CLLocationManager()
    private var ar: ARSession?
    private lazy var ci = CIContext()
    private lazy var audio = AVAudioEngine()
    var out:Link?
    var timer:Timer?
    var tap = false
    var offset = 0.0, last = -100.0
    var options = Options()
    var generation = UUID()
    func warn(_ s:String) {
        if !warnings.contains(s) {warnings.append(s)}
    }
    func start(_ link:Link,_ config:Options) {
        guard !running else {return}
        running = true
        let id = generation
        let startTime = ProcessInfo.processInfo.systemUptime
        let refresh = Timer(timeInterval:0.1,repeats:true) { [weak self] _ in
            guard let self, self.generation == id else {return}
            self.readings.elapsed = ProcessInfo.processInfo.systemUptime - startTime
            self.display = self.readings
        }
        displayTimer = refresh
        RunLoop.main.add(refresh,forMode:.common)
        out = link; options = config; warnings = []
        UIApplication.shared.isIdleTimerDisabled = true
        offset = Date().timeIntervalSince1970 - ProcessInfo.processInfo.systemUptime
        let dt = 1/Double(config.hz)
        motion.accelerometerUpdateInterval = dt
        motion.gyroUpdateInterval = dt
        motion.magnetometerUpdateInterval = dt
        motion.deviceMotionUpdateInterval = dt
        if config.motion {
            if motion.isAccelerometerAvailable {
                motion.startAccelerometerUpdates(to:.main) { [weak self] d,_ in
                    guard let self, self.generation == id, let d else {return}
                    let a = d.acceleration
                    let g = self.gravityScale
                    self.readings[.acceleration].push(V3(a.x*g,a.y*g,a.z*g),at:d.timestamp)
                    self.out?.emit("accel", [a.x,a.y,a.z],self.offset+d.timestamp)
                }
            } else {warn("加速度なし")}
            if motion.isGyroAvailable {
                motion.startGyroUpdates(to:.main) { [weak self] d,_ in
                    guard let self, self.generation == id, let d else {return}
                    let v = d.rotationRate
                    self.readings[.rotation].push(V3(v.x,v.y,v.z),at:d.timestamp)
                    self.out?.emit("gyro",[v.x,v.y,v.z],self.offset+d.timestamp)
                }
            } else {warn("ジャイロなし")}
        }
        if config.magnetic {
            if motion.isMagnetometerAvailable {
                motion.startMagnetometerUpdates(to:.main) { [weak self] d,_ in
                    guard let self, self.generation == id, let d else {return}
                    let v = d.magneticField
                    self.readings[.magnetic].push(V3(v.x,v.y,v.z),at:d.timestamp)
                    self.out?.emit("mag",[v.x,v.y,v.z],self.offset+d.timestamp)
                }
            } else {warn("磁気なし")}
        }
        if config.motion {
            if motion.isDeviceMotionAvailable {
                motion.startDeviceMotionUpdates(using:.xArbitraryZVertical,to:.main) { [weak self] d,_ in
                    guard let self, self.generation == id, let d else {return}
                    let q = d.attitude.quaternion, v = d.rotationRate, a = d.userAcceleration, g = d.gravity
                    let f = self.gravityScale
                    self.readings[.linear].push(V3(a.x*f,a.y*f,a.z*f),at:d.timestamp)
                    self.readings.gravity = V3(g.x*f,g.y*f,g.z*f)
                    self.readings.attitude = V3(d.attitude.roll,d.attitude.pitch,d.attitude.yaw)
                    self.out?.emit("imu",[q.x,q.y,q.z,q.w,v.x,v.y,v.z,a.x,a.y,a.z,g.x,g.y,g.z],self.offset+d.timestamp)
                }
            } else {warn("姿勢推定なし")}
        }
        if config.altitude {
            if CMAltimeter.isRelativeAltitudeAvailable() {
                alt.startRelativeAltitudeUpdates(to:.main) { [weak self] d,_ in
                    guard let self, self.generation == id else {return}
                    guard let d else { self.warn("気圧を取得できません"); return }
                    self.readings[.pressure].push(V3(d.pressure.doubleValue*10),at:d.timestamp,window:60)
                    self.readings[.height].push(V3(d.relativeAltitude.doubleValue),at:d.timestamp,window:60)
                    self.out?.emit("baro",[d.pressure,d.relativeAltitude],self.offset+d.timestamp)
                }
            } else {warn("気圧なし")}
            if CMAltimeter.isAbsoluteAltitudeAvailable() {
                alt.startAbsoluteAltitudeUpdates(to:.main) { [weak self] d,_ in
                    guard let self, self.generation == id, let d else {return}
                    self.readings.altitude = Double(d.altitude)
                    self.out?.emit("altitude",[d.altitude,d.accuracy,d.precision],self.offset+d.timestamp)
                }
            }
        }
        if config.steps {
            if CMPedometer.isStepCountingAvailable() {
                steps.startUpdates(from:Date()) { [weak self] d,_ in
                    DispatchQueue.main.async {
                        guard let self, self.generation == id else {return}
                        guard let d else { self.warn("歩数を取得できません"); return }
                        self.readings.steps = d.numberOfSteps.intValue
                        self.readings.distance = d.distance?.doubleValue
                        self.readings.cadence = d.currentCadence?.doubleValue
                        self.readings.pace = d.currentPace?.doubleValue
                        self.readings.floorsUp = d.floorsAscended?.intValue
                        self.readings.floorsDown = d.floorsDescended?.intValue
                        self.out?.emit("steps",[d.numberOfSteps,d.distance ?? -1,d.floorsAscended ?? -1,d.floorsDescended ?? -1,d.currentPace ?? -1,d.currentCadence ?? -1],d.endDate.timeIntervalSince1970)
                    }
                }
            } else {warn("歩数計なし")}
        }
        if config.location {
            gps.delegate = self; gps.desiredAccuracy = kCLLocationAccuracyBest
            gps.requestWhenInUseAuthorization()
            locationManagerDidChangeAuthorization(gps)
        }
        let device = UIDevice.current
        device.isBatteryMonitoringEnabled = config.battery
        device.isProximityMonitoringEnabled = config.proximity
        if config.proximity && !device.isProximityMonitoringEnabled {warn("近接センサなし")}
        // A sparse selection must not let the receiver reach its 6 s timeout.
        let heartbeat = Timer(timeInterval:1,repeats:true) { [weak self] _ in
            guard let self, self.generation == id else {return}
            let level: Float = config.battery ? device.batteryLevel : -1
            let state = config.battery ? device.batteryState.rawValue : 0
            let thermal = config.battery ? ProcessInfo.processInfo.thermalState.rawValue : -1
            let proximity = device.isProximityMonitoringEnabled ? (device.proximityState ? 1 : 0) : -1
            self.readings.battery = level >= 0 ? Double(level) : nil
            self.readings.thermal = config.battery ? thermal : nil
            self.readings.proximity = proximity >= 0 ? (proximity == 1) : nil
            if config.battery || config.proximity {
                self.out?.emit("device",[level,state,proximity,thermal])
            } else {
                self.out?.emit("heartbeat",[])
            }
        }
        timer = heartbeat
        RunLoop.main.add(heartbeat,forMode:.common)
        if config.camera != 0 {
            AVCaptureDevice.requestAccess(for:.video) { ok in
                DispatchQueue.main.async { [weak self] in
                    guard let self, self.generation == id else {return}
                    if ok {self.video()} else {self.warn("カメラ権限なし")}
                }
            }
        }
        if config.microphone {
            AVAudioSession.sharedInstance().requestRecordPermission { ok in
                DispatchQueue.main.async { [weak self] in
                    guard let self, self.generation == id else {return}
                    if ok {self.record()} else {self.warn("マイク権限なし")}
                }
            }
        }
    }
    func locationManagerDidChangeAuthorization(_ manager:CLLocationManager) {
        guard out != nil, options.location else {return}
        switch manager.authorizationStatus {
        case .authorizedAlways,.authorizedWhenInUse:
            manager.startUpdatingLocation()
            if CLLocationManager.headingAvailable() {manager.startUpdatingHeading()}
        case .denied,.restricted: warn("位置情報権限なし")
        default: break
        }
    }
    func locationManager(_ manager:CLLocationManager,didUpdateLocations locations:[CLLocation]) {
        guard running, options.location else { return }
        for l in locations where l.horizontalAccuracy >= 0 {
            readings.fix = Fix(latitude:l.coordinate.latitude,longitude:l.coordinate.longitude,
                               accuracy:l.horizontalAccuracy,speed:l.speed,
                               altitude:l.verticalAccuracy >= 0 ? l.ellipsoidalAltitude : nil)
            out?.emit("gps",[l.coordinate.latitude,l.coordinate.longitude,l.ellipsoidalAltitude,l.horizontalAccuracy,l.verticalAccuracy,l.speed,l.course],l.timestamp.timeIntervalSince1970)
        }
    }
    func locationManager(_ manager:CLLocationManager,didUpdateHeading h:CLHeading) {
        guard running, options.location, h.headingAccuracy >= 0 else { return }
        readings.trueNorth = h.trueHeading >= 0
        readings.heading = readings.trueNorth ? h.trueHeading : h.magneticHeading
        out?.emit("heading",[h.magneticHeading,h.trueHeading,h.headingAccuracy],h.timestamp.timeIntervalSince1970)
    }
    func locationManager(_ manager:CLLocationManager,didFailWithError error:Error) {warn(error.localizedDescription)}
    func record() {
        do {
            let s = AVAudioSession.sharedInstance()
            try s.setCategory(.record,mode:.measurement)
            try s.setActive(true)
            let node = audio.inputNode, id = generation
            let fmt = node.outputFormat(forBus:0)
            guard fmt.channelCount > 0, fmt.sampleRate > 0 else {warn("音声入力なし");return}
            node.installTap(onBus:0,bufferSize:2048,format:fmt) { [weak self] b,t in
                guard let p = b.floatChannelData else {return}
                let n = Int(b.frameLength)
                guard n > 0 else {return}
                let samples = Array(UnsafeBufferPointer(start:p[0], count:n))
                let ts = t.isHostTimeValid ? AVAudioTime.seconds(forHostTime:t.hostTime) : ProcessInfo.processInfo.systemUptime
                DispatchQueue.main.async {
                    guard let self, self.generation == id else {return}
                    var wave = Trace()
                    var energy = 0.0
                    let step = max(1,(n+511)/512)
                    for i in samples.indices {
                        let y = Double(samples[i])
                        energy += y*y
                        if i % step == 0 {wave.values.append(Reading(t:Double(i)/fmt.sampleRate,v:V3(y)))}
                    }
                    wave.latest = wave.values.last?.v
                    self.readings[.audio] = wave
                    self.readings.db = 10*log10(max(1e-12,energy/Double(n)))
                    self.readings.sampleRate = fmt.sampleRate
                    if let link = self.out, link.online {
                        let bytes = samples.withUnsafeBytes { Data($0) }
                        link.emit("audio",[fmt.sampleRate,bytes.base64EncodedString()],self.offset+ts)
                    }
                }
            }
            tap = true; try audio.start()
        } catch {warn(error.localizedDescription)}
    }
    static var supportsLiDAR: Bool {
        ARWorldTrackingConfiguration.supportsFrameSemantics(.sceneDepth)
    }
    func video() {
        let c:ARConfiguration
        if options.camera == 1 && ARWorldTrackingConfiguration.isSupported {
            let world = ARWorldTrackingConfiguration()
            if options.lidar {
                if Self.supportsLiDAR {world.frameSemantics.insert(.sceneDepth)}
                else {warn("背面LiDAR深度なし")}
            }
            c = world
        } else if options.camera == 2 && ARFaceTrackingConfiguration.isSupported {
            c = ARFaceTrackingConfiguration()
        } else {warn("このカメラ構成は非対応");return}
        c.isLightEstimationEnabled = true
        // An IMU-only run and simulator startup do not need an AR session.
        let session = ARSession()
        ar = session
        session.delegateQueue = .main
        session.delegate = self
        session.run(c,options:[.resetTracking,.removeExistingAnchors])
    }
    func session(_ session:ARSession,didFailWithError error:Error) {
        guard running, session === ar else {return}
        clearFrame()
        warn(error.localizedDescription)
    }
    private func clearFrame() {
        readings.rgb = nil; readings.depth = nil; readings.pose = nil
        readings.light = nil; readings.kelvin = nil
    }
    func sessionWasInterrupted(_ session: ARSession) {
        guard session === ar else {return}
        clearFrame()
    }
    func session(_ session:ARSession,didUpdate frame:ARFrame) {
        guard running, session === ar, let out, options.camera != 0, frame.timestamp-last >= 0.98/Double(options.fps) else {return}
        last = frame.timestamp
        let t = offset+last, cam = frame.camera, k = cam.intrinsics
        readings.light = frame.lightEstimate.map { Double($0.ambientIntensity) }
        readings.kelvin = frame.lightEstimate.map { Double($0.ambientColorTemperature) }
        if let light = frame.lightEstimate {out.emit("light",[light.ambientIntensity,light.ambientColorTemperature],t)}
        let m = cam.transform, q = simd_quatf(m)
        if case .normal = cam.trackingState {
            let p = m.columns.3
            readings.pose = V3(Double(p.x),Double(p.y),Double(p.z))
            out.emit("pose",[p.x,p.y,p.z,q.imag.x,q.imag.y,q.imag.z,q.real],t)
        } else {
            readings.pose = nil
        }
        // Use the sensor orientation for both RGB and depth. Do not retain ARFrames.
        let src = CIImage(cvPixelBuffer:frame.capturedImage)
        let scale = min(1,960/src.extent.width)
        let img = src.transformed(by:CGAffineTransform(scaleX:scale,y:scale))
        readings.rgb = ci.createCGImage(img,from:img.extent)
        if out.online, let data = ci.jpegRepresentation(of:img,colorSpace:CGColorSpaceCreateDeviceRGB(),options:[:]) {
            let r = Double(scale)
            // Keep the JPEG at the last index for older receivers. Only sceneDepth
            // from this very ARFrame shares RGB calibration and the timestamp.
            let registered = options.camera == 1 && options.lidar && frame.sceneDepth != nil
            out.emit("jpeg",[Int(img.extent.width),Int(img.extent.height),Double(k[0][0])*r,
                Double(k[1][1])*r,Double(k[2][0])*r,Double(k[2][1])*r,
                registered ? "sceneDepth" : "rgb",data.base64EncodedString()],t)
        }
        if options.camera == 1, options.lidar, let depth = frame.sceneDepth {
            readings.depth = rangeImage(depth.depthMap, camera:k, reference:cam.imageResolution,
                confidence:options.confidence ? depth.confidenceMap : nil, stamp:t)
        } else if options.camera == 2, let d = frame.capturedDepthData {
            let converted = d.converting(toDepthDataType:kCVPixelFormatType_DepthFloat32)
            let calibration = converted.cameraCalibrationData
            readings.depth = rangeImage(converted.depthDataMap, camera:calibration?.intrinsicMatrix,
                reference:calibration?.intrinsicMatrixReferenceDimensions, confidence:nil,
                stamp:offset + frame.capturedDepthDataTimestamp)
        } else {
            readings.depth = nil
        }
    }

    private func rangeImage(_ buffer:CVPixelBuffer, camera:simd_float3x3?, reference:CGSize?,
                            confidence:CVPixelBuffer?, stamp:Double) -> RangeImage? {
        let w = CVPixelBufferGetWidth(buffer), h = CVPixelBufferGetHeight(buffer)
        guard w > 0, h > 0, CVPixelBufferGetPixelFormatType(buffer) == kCVPixelFormatType_DepthFloat32,
              let z:[Float] = copyRows(buffer) else {return nil}
        var k: Intrinsics?
        if let matrix = camera, let size = reference, size.width > 0, size.height > 0 {
            let x = Double(w)/Double(size.width), y = Double(h)/Double(size.height)
            k = Intrinsics(fx:Double(matrix[0][0])*x, fy:Double(matrix[1][1])*y,
                           cx:Double(matrix[2][0])*x, cy:Double(matrix[2][1])*y)
        }
        var quality = [UInt8]()
        if let c = confidence, CVPixelBufferGetWidth(c) == w, CVPixelBufferGetHeight(c) == h,
           let bytes:[UInt8] = copyRows(c) { quality = bytes }
        if let link = out, link.online {
            let packed = z.withUnsafeBytes { Data($0).base64EncodedString() }
            link.emit("depth",[w,h,packed],stamp)
            if !quality.isEmpty {link.emit("confidence",[w,h,Data(quality).base64EncodedString()],stamp)}
        }
        return RangeImage(width:w,height:h,z:z,intrinsics:k,confidence:quality)
    }

    // Only used with tightly packed pixel samples (Float32 and UInt8).
    private func copyRows<T>(_ b:CVPixelBuffer) -> [T]? {
        guard CVPixelBufferLockBaseAddress(b,.readOnly) == kCVReturnSuccess else {return nil}
        defer {CVPixelBufferUnlockBaseAddress(b,.readOnly)}
        let w = CVPixelBufferGetWidth(b), h = CVPixelBufferGetHeight(b)
        let strideBytes = CVPixelBufferGetBytesPerRow(b)
        guard let p = CVPixelBufferGetBaseAddress(b), strideBytes >= w * MemoryLayout<T>.stride else {return nil}
        var pixels = [T]()
        pixels.reserveCapacity(w*h)
        for i in 0..<h {
            let row = p.advanced(by:i*strideBytes).assumingMemoryBound(to:T.self)
            pixels.append(contentsOf:UnsafeBufferPointer(start:row,count:w))
        }
        return pixels
    }
    func stop() {
        guard running else {return}
        running = false
        displayTimer?.invalidate(); displayTimer = nil
        gps.delegate = nil
        ar?.delegate = nil; ar?.pause(); ar = nil
        readings = Snapshot(); display = Snapshot(); warnings = []
        out = nil; generation = UUID(); timer?.invalidate(); timer = nil
        motion.stopAccelerometerUpdates(); motion.stopGyroUpdates(); motion.stopMagnetometerUpdates(); motion.stopDeviceMotionUpdates()
        alt.stopRelativeAltitudeUpdates(); alt.stopAbsoluteAltitudeUpdates(); steps.stopUpdates()
        gps.stopUpdatingLocation(); gps.stopUpdatingHeading(); last = -100
        if tap {audio.stop(); audio.inputNode.removeTap(onBus:0); tap = false}
        if options.microphone {try? AVAudioSession.sharedInstance().setActive(false)}
        UIDevice.current.isProximityMonitoringEnabled = false
        UIDevice.current.isBatteryMonitoringEnabled = false
        UIApplication.shared.isIdleTimerDisabled = false
    }
}
#endif
