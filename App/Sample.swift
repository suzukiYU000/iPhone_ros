#if !os(iOS) || (PHONE_ROS_TEST && targetEnvironment(simulator))
import Foundation
import SwiftUI
#if os(iOS)
import UIKit
#endif

// The preview has no network or sensor backends. Each camera mode sees the
// same scene, sampled by a pinhole camera, with depths in camera coordinates.
enum Sample {
    static let width = 160, height = 120
    static let lens = Intrinsics(fx:118, fy:118, cx:79.5, cy:37.5)
    struct Room {
        var rgb: [Int] = []
        var z: [Float] = []
        var quality: [UInt8] = []
    }
    // A small cache keeps ray casting out of the display loop.
    private final class Cache {
        var frames: [Int: Room] = [:]
        func frame(_ phase: Int) -> Room {
            if let room = frames[phase] { return room }
            let room = Sample.render(phase)
            frames[phase] = room
            return room
        }
    }
    private static let cache = Cache()
    private static func render(_ phase: Int) -> Room {
        let offset = 0.115 * sin(Double(phase) * .pi / 10)
        var room = Room()
        for j in 0..<height {
            let v = (lens.cy - Double(j)) / lens.fy
            for i in 0..<width {
                let u = (Double(i) - lens.cx) / lens.fx
                // Rays start at (offset, 1.43, 0); all intersections compare Z.
                var z = 4.75
                var shade = 0
                let bx = offset + z * u, by = 1.43 + z * v
                if bx > -1.85 && bx < 0.25 && by > 0.9 && by < 2.58 {
                    shade = (abs(bx + 0.8) < 0.04 || abs(by - 1.76) < 0.04) ? 4 : (by > 1.76 ? 3 : 2)
                    z = 4.68
                }
                if abs(u) > 0.001 {
                    let wall = ((u < 0 ? -2.0 : 2.15) - offset) / u
                    if wall < z { z = wall; shade = u < 0 ? 1 : 5 }
                }
                if v < 0 && -1.43 / v < z {
                    z = -1.43 / v
                    let seam = Int((offset + u*z + 3) * 32) % 16 == 0
                    shade = seam ? 6 : 7
                }
                // Axis-aligned solids use ray slab intervals, including top and side faces.
                func box(_ x: Double,_ y: Double,_ d: Double,_ w: Double,_ h: Double,_ l: Double,_ color: Int) {
                    let a = (x - offset) / u, b = (x + w - offset) / u
                    let c = (y - 1.43) / v, e = (y + h - 1.43) / v
                    let left = min(a,b), top = min(c,e)
                    let near = max(d, left, top)
                    if near < z && near <= min(d + l, max(a,b), max(c,e)) {
                        z = near
                        shade = color + (near == d ? 0 : (near == top ? 1 : 2))
                    }
                }
                box(0.68,0,3.83,1.2,2.28,0.85,8)
                for k in 0..<4 {
                    box(0.73,0.09 + Double(k)*0.54,3.74,1.1,0.48,0.11,11)
                }
                box(-1.93,0,2.63,0.69,1.13,0.9,8)
                box(-1.86,1.13,2.76,0.45,0.45,0.47,20)
                // Desk, legs, stacked blocks and books.
                for x in [-0.99,0.88] {
                    box(x,0,1.56,0.12,0.71,0.13,8)
                    box(x,0,2.55,0.12,0.71,0.13,8)
                }
                box(-1.06,0.69,1.46,2.12,0.1,1.28,14)
                box(0.34,0.79,2.08,0.51,0.56,0.47,17)
                box(0.4,1.35,2.16,0.36,0.35,0.34,20)
                box(-0.26,0.79,1.59,0.57,0.065,0.38,23)
                box(-0.22,0.855,1.63,0.52,0.058,0.32,17)
                // Round vase, with a narrower neck.
                func cylinder(_ x: Double, _ d: Double, _ radius: Double, _ bottom: Double, _ top: Double) {
                    let a = 1 + u*u, b = (offset-x)*u - d
                    let delta = b*b - a*((offset-x)*(offset-x) + d*d - radius*radius)
                    guard delta > 0 else { return }
                    let entry = (-b - sqrt(delta))/a
                    let p = (bottom-1.43)/v, q = (top-1.43)/v
                    let hit = max(entry,min(p,q))
                    if hit < z && hit <= min(max(p,q), (-b+sqrt(delta))/a) {
                        z = hit
                        let nx = (offset+u*z-x)/radius
                        shade = hit > entry ? 28 : 26 + Int(2.45*(1-nx))
                    }
                }
                cylinder(0.025,2.27,0.20,0.79,1.41)
                cylinder(0.025,2.27,0.105,1.41,1.62)
                let sx = offset + 0.54, sy = 1.43 - 1.158, sz = -2.04
                let b = sx*u + sy*v + sz, a = 1 + u*u + v*v
                let disc = b*b - a*(sx*sx+sy*sy+sz*sz-0.368*0.368)
                if disc > 0 {
                    let hit = (-b-sqrt(disc))/a
                    if hit < z {
                        z = hit
                        let lum = (-0.6*(sx+u*z)+0.7*(sy+v*z)-0.45*(sz+z))/0.368
                        shade = 31 + Int(max(0,min(1,lum))*13)
                    }
                }
                if shade == 15 {
                    let x = offset + u*z
                    let dx = (x + 0.45)/0.39, dz = (z-2.09)/0.31
                    let vx = (x - 0.11)/0.26, vz = (z-2.32)/0.21
                    if dx*dx + dz*dz < 1 || vx*vx + vz*vz < 1 { shade = 14 }
                }
                room.z.append(Float(z))
                room.rgb.append(shade)
                room.quality.append(z > 4 || (i + 13*j) % 41 == 0 ? 1 : 2)
            }
        }
        return room
    }

    static func stream(_ time: Double, _ config: Options, includeRoom: Bool) -> Snapshot {
        var s = Snapshot()
        s.elapsed = time
        let t = time + 70
        let rate = min(config.hz,50)
        for i in 0...(5*rate) {
            let a = t - Double(5*rate-i)/Double(rate)
            if config.motion {
                let x = sin(a*3.5) + 0.21*sin(a*15) + 0.12*cos(a*24)
                let y = 0.66*cos(a*5.2) + 0.31*sin(a*7.7)
                let z = 0.65*sin(2.6*a+0.9) - 0.14*cos(14*a)
                let roll = 0.21*cos(a*0.8), pitch = -0.11*sin(a*1.1)
                let g = V3(9.80665*sin(pitch), -9.80665*cos(pitch)*sin(roll), -9.80665*cos(pitch)*cos(roll))
                s.gravity = g
                s[.linear].push(V3(x,y,z),at:a)
                s[.acceleration].push(V3(g.x+x,g.y+y,g.z+z),at:a)
                let dr = -0.168*sin(a*0.8), dp = -0.121*cos(a*1.1), dy = 0.3*cos(a*0.6)
                let rateX = dr - dy*sin(pitch)
                let rateY = dp*cos(roll) + dy*sin(roll)*cos(pitch)
                let rateZ = -dp*sin(roll) + dy*cos(roll)*cos(pitch)
                s[.rotation].push(V3(rateX,rateY,rateZ),at:a)
            }
            if config.magnetic {
                s[.magnetic].push(V3(22.1+3*sin(a),-8.3+4*cos(a),-32+cos(3*a)),at:a)
            }
        }
        if config.motion { s.attitude = V3(0.21*cos(t*0.8), -0.11*sin(t*1.1), 0.5*sin(t*0.6)) }
        if config.altitude {
            for i in 0...60 {
                let a = t - Double(60-i)
                let h = 2.6+1.42*sin(a/7)+0.29*cos(2*a)
                s[.height].push(V3(h),at:a,window:60)
                s[.pressure].push(V3(1012.32-0.12*h),at:a,window:60)
            }
            s.altitude = 27.5 + (s[.height].latest?.x ?? 0)
        }
        if config.steps {
            s.steps = Int(time*1.65)
            s.distance = Double(s.steps ?? 0)*0.73
            s.cadence = 1.65; s.pace = 0.83; s.floorsUp = 0; s.floorsDown = 0
        }
        if config.location {
            s.fix = Fix(latitude:35.68124 + sin(t/10)*0.0001,longitude:139.76712+cos(t/10)*0.0001,accuracy:3.5,speed:1.2,altitude:28.3)
            s.heading = 122+18*cos(t*0.9); s.trueNorth = true
        }
        if config.battery { s.battery = 0.82; s.thermal = 0 }
        if config.proximity { s.proximity = false }
        if config.microphone {
            s.sampleRate = 48000
            var energy:Double = 0
            for i in 0..<256 {
                let a = Double(i)*0.21 + t*2.3
                let y = (sin(a)+0.4*sin(a*4.1))*(0.23+0.17*cos(a*0.41+t))
                energy += y*y
                s[.audio].values.append(Reading(t:Double(i)/48000, v:V3(y)))
            }
            s.db = 10*log10(energy/256)
            s[.audio].latest = s[.audio].values.last?.v
        }
        if config.camera > 0 {
            let phase = Int(time * Double(min(config.fps,6))) % 20
            s.light = 930 + 25*sin(t); s.kelvin = 5400
            s.pose = V3(0.115*sin(Double(phase) * .pi / 10),0,0)
            if includeRoom {
                let scene = cache.frame(phase)
#if !os(iOS)
                s.rgb = scene.rgb
#else
                var pixels = Data(capacity:width*height*4)
                for shade in scene.rgb {
                    let hex = Ink.roomPalette[shade]
                    pixels.append(UInt8(truncatingIfNeeded:hex >> 16))
                    pixels.append(UInt8(truncatingIfNeeded:hex >> 8))
                    pixels.append(UInt8(truncatingIfNeeded:hex))
                    pixels.append(255)
                }
                s.rgb = CGImage(width:width,height:height,bitsPerComponent:8,bitsPerPixel:32,
                    bytesPerRow:width*4,space:CGColorSpaceCreateDeviceRGB(),
                    bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.noneSkipLast.rawValue),
                    provider:CGDataProvider(data:pixels as CFData)!,decode:nil,shouldInterpolate:false,
                    intent:.defaultIntent)
#endif
                if config.camera == 1 && config.lidar {
                    s.depth = RangeImage(width:width,height:height,z:scene.z,intrinsics:lens,
                                         confidence:config.confidence ? scene.quality : [])
                }
            }
        }
        return s
    }
}

#if PHONE_ROS_TEST && targetEnvironment(simulator)
// Only compiled for the disposable simulator on a GitHub-hosted runner.
extension Console {
    func sendTestFrame() {
        guard let check = ProcessInfo.processInfo.environment["PHONE_ROS_CHECK"],
              ["link","renew"].contains(check) else { return }
        let frame = Sample.stream(12,Options(camera:1),includeRoom:true)
        guard let rgb = frame.rgb, let depth = frame.depth, let k = depth.intrinsics,
              let jpeg = UIImage(cgImage:rgb).jpegData(compressionQuality:0.85)
        else { preconditionFailure() }
        let t = Date().timeIntervalSince1970
        link.emit("jpeg",[rgb.width,rgb.height,k.fx,k.fy,k.cx,k.cy,"sceneDepth",jpeg.base64EncodedString()],t)
        link.emit("depth",[depth.width,depth.height,depth.z.withUnsafeBytes { Data($0).base64EncodedString() }],t)
        link.emit("event",["tap"])
    }
    func simulatorCheck() {
        guard let name = ProcessInfo.processInfo.environment["PHONE_ROS_CHECK"] else { return }
        if name == "settings" { tab = 4; return }
        if name == "network" { tab = 3; return }
        if name == "link" || name == "renew" {
            config = Options(motion:false,magnetic:false,altitude:false,steps:false)
            if name == "renew" { link.renewKey() }
            link.start()
            precondition(link.key.count == 20, "Simulator could not read its Keychain item")
            let cache = FileManager.default.urls(for:.cachesDirectory,in:.userDomainMask)[0]
            let url = cache.appendingPathComponent("phone-ros-check")
            try! Data(link.key.utf8).write(to:url,options:.atomic)
            return
        }
        config = Options(camera:1)
        display.turns = 0 // The test room is already upright.
        let data = Sample.stream(12,config,includeRoom:true)
        guard let depth = data.depth else { preconditionFailure() }
        precondition(data.registeredRGB)
        for turns in 0...3 {
            var view = DisplayOptions()
            view.turns = turns
            for i in [0,depth.width-1,depth.centerIndex,depth.z.count-1] {
                let x = (Double(i % depth.width)+0.5)/Double(depth.width)-0.5
                let y = (Double(i / depth.width)+0.5)/Double(depth.height)-0.5
                let p = view.orient(V3(x,y))
                precondition(depth.pixel(u:p.x+0.5,v:p.y+0.5,turns:turns) == i)
            }
        }
        let points = depth.points(display)
        var high = display
        high.minConfidence = 2
        precondition(!points.isEmpty && depth.points(high).count < points.count)
        precondition(data[.acceleration].window(1).values.count < data[.acceleration].values.count)
        checkOrbit()
        fixture = data
        tab = name == "graph" ? 1 : 2
        mode = name == "rgbd" ? 3 : (["points","spin"].contains(name) ? 2 : 1)
    }
    private func checkOrbit() {
        var a = CloudPose()
        a.fling(CGPoint(x:330,y:65))
        var b = a
        for _ in 0..<30 { a.advance(1.0/30) }
        for _ in 0..<120 { b.advance(1.0/120) }
        precondition(abs(a.yaw-b.yaw) < 1e-8 && abs(a.pitch-b.pitch) < 1e-8)
        precondition(a.yawSpeed > 0 && a.yawSpeed < 0.1)
        a.advance(2)
        precondition(!a.moving)
        b.stop()
        let angle = b.yaw
        b.advance(0.1)
        precondition(!b.moving && b.yaw == angle)
        b.pan(CGPoint(x:20,y:-30),in:CGSize(width:310,height:305))
        b.magnify(2)
        precondition(b.offset == CGPoint(x:20,y:-30) && b.zoom == 2 && b.yaw == angle)
        b.turn(0,9)
        precondition(b.pitch == 1.5)
    }
}
#endif
#endif
