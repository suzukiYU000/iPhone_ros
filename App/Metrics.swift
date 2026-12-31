import SwiftUI
import Foundation

struct Options: Codable, Equatable {
    var hz = 100
    var location = false, microphone = false, proximity = false
    var camera = 0
    var fps = 5
    var lidar = true, confidence = true
    var motion = true, magnetic = true, altitude = true, steps = true, battery = true

    var channels: [Channel] {
        Channel.allCases.filter {
            switch $0 {
            case .acceleration, .linear, .rotation: return motion
            case .magnetic: return magnetic
            case .pressure, .height: return altitude
            case .audio: return microphone
            }
        }
    }
    var hasSensors: Bool {
        !channels.isEmpty || camera != 0 || location || steps || battery || proximity
    }
#if os(iOS)
    static func load() -> Self {
        guard let data = UserDefaults.standard.data(forKey:"capture.v1"),
              let saved = try? JSONDecoder().decode(Self.self,from:data),
              [25,50,100,200].contains(saved.hz), (1...15).contains(saved.fps),
              (0...2).contains(saved.camera) else { return Self() }
        return saved
    }
    func save() {
        // These opt-ins last only for this app session.
        var saved = self
        saved.location = false
        saved.microphone = false
        saved.proximity = false
        if let data = try? JSONEncoder().encode(saved) {
            UserDefaults.standard.set(data,forKey:"capture.v1")
        }
    }
#endif
}

// All display transforms are independent of the capture and ROS payloads.
struct DisplayOptions: Equatable, Codable {
    var timeIndex = 2
    var distanceIndex = 1
    var minConfidence = 0
#if os(iOS)
    var turns = 1
    static func load() -> Self {
        guard let data = UserDefaults.standard.data(forKey:"display.v1"),
              let saved = try? JSONDecoder().decode(Self.self,from:data),
              (0...2).contains(saved.timeIndex), (0...2).contains(saved.distanceIndex),
              (0...2).contains(saved.minConfidence), (0...3).contains(saved.turns)
        else { return Self() }
        return saved
    }
    func save() {
        if let data = try? JSONEncoder().encode(self) {
            UserDefaults.standard.set(data,forKey:"display.v1")
        }
    }
#else
    var turns = 0
#endif
    var near: Double { distanceIndex == 0 ? 0.2 : 0.5 }
    var far: Double { [2.0,5.0,10.0][distanceIndex] }
    func band(_ depth: Double) -> Int {
        guard depth.isFinite, depth > 0 else {return -1}
        return Int(max(0,min(89,(depth-near)*90/(far-near))))
    }
    func orient(_ point: V3) -> V3 {
        switch turns {
        case 1: return V3(-point.y,point.x,point.z)
        case 2: return V3(-point.x,-point.y,point.z)
        case 3: return V3(point.y,-point.x,point.z)
        default: return point
        }
    }
}

func decimal(_ n: Double?, _ digits: Int = 2) -> String {
    guard let n, n.isFinite else { return "—" }
    let m = [1,10,100,1000,10000,100000,1000000][digits]
    guard abs(n) < 1_000_000_000 else { return "—" }
    let a = Int((abs(n) * Double(m)).rounded())
    let sign = (n < 0 && a != 0) ? "−" : ""
    let fraction = String(m + a % m).dropFirst()
    return sign + String(a / m) + (digits == 0 ? "" : "." + fraction)
}

struct V3 {
    let x, y, z: Double
    init(_ x: Double, _ y: Double = 0, _ z: Double = 0) {
        self.x = x; self.y = y; self.z = z
    }
    subscript(_ i: Int) -> Double { i == 0 ? x : (i == 1 ? y : z) }
}

struct Reading {
    var t: Double
    var v: V3
}

enum Channel: Int, CaseIterable {
    case acceleration, rotation, magnetic, linear, pressure, height, audio
    var label: String { ["加速度","角速度","磁場","線形加速度","気圧","相対高度","マイク"][rawValue] }
    var unit: String { ["m/s²","rad/s","µT","m/s²","hPa","m","振幅"][rawValue] }
    var axes: Int { rawValue < 4 ? 3 : 1 }
    var windows: [Int] { self == .pressure || self == .height ? [10,30,60] : [1,3,5] }
    var digits: Int { self == .magnetic || self == .pressure ? 1 : 2 }
}

struct Trace {
    var values: [Reading] = []
    var latest: V3?
    func window(_ seconds: Double) -> Trace {
        guard let end = values.last else { return self }
        let readings = values.drop(while: { end.t - $0.t > seconds })
        return Trace(values:Array(readings),latest:end.v)
    }
    // Keep the rolling display bounded. Network packets retain the sensor cadence.
    mutating func push(_ v: V3, at t: Double, window: Double = 5) {
        latest = v
        if let last = values.last, t - last.t < 0.015 { return }
        values.append(Reading(t:t, v:v))
        while let first = values.first, t - first.t > window || values.count > 350 {
            values.removeFirst()
        }
    }
}

struct Fix {
    var latitude, longitude, accuracy, speed: Double
    var altitude: Double?
}

struct Intrinsics {
    var fx, fy, cx, cy: Double
    func unproject(x: Int, y: Int, z: Double) -> V3 {
        V3((Double(x) - cx) * z / fx, (Double(y) - cy) * z / fy, z)
    }
}

// Optical coordinates: x right, y down, z forward. Depth is axial in metres.
struct RangeImage {
    let width, height: Int
    let z: [Float]
    let intrinsics: Intrinsics?
    var confidence: [UInt8] = []
    var centerIndex: Int { (height / 2) * width + width / 2 }
    func pixel(u:Double,v:Double,turns:Int) -> Int? {
        guard u >= 0, u < 1, v >= 0, v < 1, width > 0, height > 0 else { return nil }
        let x = Int(u * Double(turns % 2 == 1 ? height : width))
        let y = Int(v * Double(turns % 2 == 1 ? width : height))
        switch turns {
        case 1: return (height-1-x)*width+y
        case 2: return (height-1-y)*width+width-1-x
        case 3: return x*width+width-1-y
        default: return y*width+x
        }
    }
    var center: Double? { depth(at:centerIndex) }
    func depth(at index:Int) -> Double? {
        guard z.indices.contains(index) else { return nil }
        let d = Double(z[index])
        return d.isFinite && d > 0 ? d : nil
    }
    var hasConfidence: Bool { !confidence.isEmpty && confidence.count == z.count }
    func quality(at index:Int) -> String {
        guard hasConfidence, depth(at:index) != nil else { return "—" }
        switch confidence[index] {
        case 0: return "低"
        case 1: return "中"
        case 2: return "高"
        default: return "—"
        }
    }
    func points(_ display:DisplayOptions) -> [V3] {
        guard let k = intrinsics, k.fx > 0, k.fy > 0, z.count == width*height else { return [] }
        var result = [V3]()
        let step = max(1,(width + 95) / 96)
        let filter = hasConfidence && display.minConfidence > 0
        for y in stride(from:0, to:height, by:step) {
            for x in stride(from:0, to:width, by:step) {
                let index = y * width + x
                if filter && Int(confidence[index]) < display.minConfidence { continue }
                if let d = depth(at:index), d < 100 {
                    result.append(display.orient(k.unproject(x:x, y:y, z:d)))
                }
            }
        }
        return result
    }
}

struct Snapshot {
    var elapsed: Double = 0
    var channels = Array(repeating: Trace(), count: Channel.allCases.count)
    var attitude: V3? // roll, pitch, yaw in radians
    var gravity: V3?
    var altitude: Double?
    var heading: Double?
    var trueNorth = false
    var fix: Fix?
    var steps: Int?
    var distance: Double?
    var floorsUp: Int?, floorsDown: Int?
    var cadence: Double?, pace: Double?
    var battery: Double?, thermal: Int?, proximity: Bool?
    var light: Double?, kelvin: Double?
    var pose: V3?
    var sampleRate: Double?, db: Double?
    var depth: RangeImage?
#if os(iOS)
    var rgb: CGImage?
#else
    var rgb: [Int] = []
#endif
    var hasRGB: Bool {
#if os(iOS)
        return rgb != nil
#else
        return !rgb.isEmpty
#endif
    }
    var registeredRGB: Bool {
        guard let depth else { return false }
#if os(iOS)
        guard let rgb else { return false }
        return abs(rgb.height*depth.width - rgb.width*depth.height) <= depth.width
#else
        return hasRGB && Sample.height*depth.width == Sample.width*depth.height
#endif
    }
    subscript(_ channel: Channel) -> Trace {
        get { channels[channel.rawValue] }
        set { channels[channel.rawValue] = newValue }
        _modify { yield &channels[channel.rawValue] }
    }
    var thermalLabel: String {
        guard let t = thermal, (0...3).contains(t) else { return "—" }
        return ["正常","やや高い","高い","危険"][t]
    }
}

func clockLabel(_ t: Double) -> String {
    let s = max(0,Int(t))
    func two(_ x: Int) -> String { (x < 10 ? "0" : "") + String(x) }
    return two(s / 3600) + ":" + two(s / 60 % 60) + ":" + two(s % 60)
}
