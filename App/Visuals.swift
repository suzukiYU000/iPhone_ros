import SwiftUI
import Foundation
#if os(iOS)
import UIKit
#endif

enum Ink {
    // The phone follows the system appearance. Use status colors only for state.
    static let base = adaptive(0xF5F5F7,0x000000)
    static let panel = adaptive(0xFFFFFF,0x1C1C1E)
    static let raised = adaptive(0xF2F2F7,0x2C2C2E)
    static let paper = adaptive(0x1D1D1F,0xF5F5F7)
    static let muted = adaptive(0x6E6E73,0xA1A1A6)
    static let accent = adaptive(0x0071E3,0x0A84FF)
    static let success = adaptive(0x248A3D,0x30D158)
    static let warning = adaptive(0xB25000,0xFF9F0A)
    static let danger = adaptive(0xD70015,0xFF453A)
    static let line = adaptive(0x000000,0xFFFFFF).opacity(0.11)
    static let axes = [accent,adaptive(0xBF5700,0xFF9F0A),adaptive(0x7651BE,0xBF9CFF)]
    static let optical = color(0x0A0A0D)
    static func adaptive(_ light:Int,_ dark:Int) -> Color {
#if os(iOS)
        Color(uiColor:UIColor { trait in
            let code = trait.userInterfaceStyle == .dark ? dark : light
            return UIColor(red:CGFloat((code>>16)&255)/255,green:CGFloat((code>>8)&255)/255,
                           blue:CGFloat(code&255)/255,alpha:1)
        })
#else
        color(light)
#endif
    }
    static func color(_ hex: Int) -> Color {
        Color(red: Double((hex>>16)&255)/255, green: Double((hex>>8)&255)/255, blue: Double(hex&255)/255)
    }
    static let spectrum: [Color] = {
        let stops = [0xFF515E,0xFF8D42,0xFFDE54,0xB0F455,0x38E89F,0x18D0D6,0x2096F4,0x3458E8,0x502EAC,0x29155F]
        var result = [Color]()
        for i in 0..<(stops.count-1) {
            for k in 0..<10 {
                func channel(_ n:Int) -> Double {
                    let first = (stops[i] >> n) & 255
                    let next = (stops[i+1] >> n) & 255
                    return Double(first * (10-k) + next * k) / 2550
                }
                result.append(Color(red:channel(16),green:channel(8),blue:channel(0)))
            }
        }
        return result
    }()
#if !os(iOS) || (PHONE_ROS_TEST && targetEnvironment(simulator))
    static let roomPalette: [Int] = [
        0xDACFBB,0xBAC6C5,0xD3E8E7,0x95C6DA,0xF7F2E5,0xC2AC9C,0x947963,0xB9987B,
        0x654239,0xAA7451,0x4D3534,0x97634C,0xCDA478,0x795245,
        0xB97947,0xEAC18B,0x805233,0x275F91,0x629BC1,0x1A4064,0xD57336,0xF0B669,0xA14B2D,
        0xB4483B,0xEA786A,0x843F34,0x54888B,0x81B8BA,0xC2E9E1,0xE1F6EA,0xAECFC8,
        0x4C282B,0x65272C,0x802B30,0x962E31,0xAC3535,0xBE3C39,0xD54C3B,0xE25940,0xEE674B,
        0xF77952,0xFE865A,0xFF986B,0xFFAA78,0xFFB885
    ]
    static let roomColors = roomPalette.map { color($0) }
#endif
}

struct Glyph: View {
    // Compact line icons also work where SF Symbols are unavailable.
    let kind: Int
    var color: Color = Ink.muted
    var side: CGFloat = 22
    var body: some View {
        Canvas { ctx,size in
            let r = size.width/24
            var p = Path()
            func line(_ coords: [CGFloat]) {
                p.move(to:CGPoint(x:coords[0]*r,y:coords[1]*r))
                for i in stride(from:2,to:coords.count,by:2) {
                    p.addLine(to:CGPoint(x:coords[i]*r,y:coords[i+1]*r))
                }
            }
            func ring(_ x:CGFloat,_ y:CGFloat,_ rad:CGFloat) {
                p.addEllipse(in:CGRect(x:(x-rad)*r,y:(y-rad)*r,width:rad*2*r,height:rad*2*r))
            }
            switch kind {
            case 0:
                for x:CGFloat in [3,14] {
                    for y:CGFloat in [3,14] {
                        p.addRoundedRect(in:CGRect(x:x*r,y:y*r,width:7*r,height:7*r),cornerSize:CGSize(width:r*1.5,height:r*1.5))
                    }
                }
            case 1: line([1,13,6,13,9,4,14,20,17,10,19,13,23,13])
            case 2:
                line([2,7,7,7,9,4,15,4,17,7,22,7,22,20,2,20,2,7])
                ring(12,13,4)
            case 3:
                line([6,17,12,6,18,17,6,17])
                for xy in [[6,17],[12,6],[18,17]] {
                    let q = Path(ellipseIn:CGRect(x:CGFloat(xy[0]-3)*r,y:CGFloat(xy[1]-3)*r,width:6*r,height:6*r))
                    ctx.fill(q,with:.color(color))
                }
            case 4:
                line([2,7,7,7]); ring(10,7,3); line([13,7,22,7])
                line([2,17,12,17]);ring(15,17,3);line([18,17,22,17])
            case 5:
                for i in 0..<5 {
                    let h:CGFloat = [3,7,10,6,2][i]
                    let x = CGFloat(2 + 5*i)
                    line([x,12-h,x,12+h])
                }
            case 6: line([8,6,8,18]);line([16,6,16,18])
            case 7: line([7,4,20,12,7,20,7,4])
            case 8: line([9,5,16,12,9,19])
            case 9: line([3,9,3,3,9,3]);line([15,21,21,21,21,15]);line([3,3,10,10]);line([21,21,14,14])
            default: break
            }
            if kind == 7 {ctx.fill(p,with:.color(color))}
            else { ctx.stroke(p,with:.color(color),style:StrokeStyle(lineWidth:r*(kind == 6 ? 4 : 2),lineCap:.round,lineJoin:.round)) }
        }.frame(width:side,height:side).allowsHitTesting(false).accessibilityHidden(true)
    }
}

// Batch equal-colour runs into one path per palette entry. Never create a
// SwiftUI view per pixel. Raw data sent to ROS is not resampled here.
struct Raster: View {
    let width, height: Int
    var depths: [Float] = []
    var shades: [Int] = []
    let palette: [Color]
    var display = DisplayOptions()
    var body: some View {
        Canvas { ctx,size in
            let strideXY = max(1,width/160)
            let dx = size.width / CGFloat(width)
            let dy = size.height / CGFloat(height)
            var bins = Array(repeating:Path(),count:palette.count)
            for y in stride(from:0,to:height,by:strideXY) {
                var current = -1, start = 0
                for x in stride(from:0,to:width+strideXY,by:strideXY) {
                    let i = y * width + x
                    var b = -1
                    if x < width {
                        b = depths.isEmpty ? shades[i] : display.band(Double(depths[i]))
                    }
                    if b != current {
                        if current >= 0 && current < bins.count {
                            bins[current].addRect(CGRect(x:CGFloat(start)*dx,y:CGFloat(y)*dy,
                                width:CGFloat(x-start)*dx + 0.45,height:CGFloat(strideXY)*dy + 0.45))
                        }
                        current = b; start = x
                    }
                }
            }
            for i in bins.indices where !bins[i].isEmpty {ctx.fill(bins[i],with:.color(palette[i]))}
        }.allowsHitTesting(false).accessibilityHidden(true)
    }
}

struct DepthScale: View {
    let display: DisplayOptions
    var body: some View {
        HStack(spacing:10) {
            Text(decimal(display.near,1)+" m")
            LinearGradient(colors:Ink.spectrum,startPoint:.leading,endPoint:.trailing)
                .frame(height:7).clipShape(Capsule())
            Text(decimal(display.far,0)+" m+")
        }.font(.system(size:12,weight:.medium,design:.monospaced)).foregroundColor(Ink.muted)
    }
}

struct CloudPlot: View {
    let points: [V3]
    let display: DisplayOptions
    let yaw, pitch, zoom: Double
    var offset = CGPoint.zero
    var body: some View {
        Canvas { ctx,size in
            let w = Double(size.width), h = Double(size.height)
            let a = cos(yaw), b = sin(yaw), c = cos(pitch), d = sin(pitch)
            let focal = min(w,h)*0.96*zoom
            let originX = w/2 + Double(offset.x), originY = h*0.49 + Double(offset.y)
            let pivot = display.far * 0.5
            func projected(_ x:Double,_ y:Double,_ z:Double) -> CGPoint? {
                let u = a*x + b*(z-pivot), v = -b*x + a*(z-pivot)
                let depth = 1.55*pivot - d*y + c*v
                guard depth > 0.15 else {return nil}
                return CGPoint(x:originX+u*focal/depth,y:originY+(c*y+d*v)*focal/depth)
            }
            var grid = Path()
            for i in 0...10 {
                let f = Double(i)*pivot/5
                if let l = projected(-pivot,pivot*0.58,f), let r = projected(pivot,pivot*0.58,f) {
                    grid.move(to:l); grid.addLine(to:r)
                }
                if let t = projected(f-pivot,pivot*0.58,0), let e = projected(f-pivot,pivot*0.58,2*pivot) {
                    grid.move(to:t); grid.addLine(to:e)
                }
            }
            ctx.stroke(grid,with:.color(.white.opacity(0.18)),lineWidth:0.65)
            var dots = Array(repeating:Path(),count:Ink.spectrum.count)
            for point in points {
                guard let p = projected(point.x,point.y,point.z),
                      p.x >= 0,p.x < size.width,p.y >= 0,p.y < size.height else {continue}
                let radius = CGFloat(max(0.7,min(2.4,1.5*zoom*sqrt(2/point.z))))
                dots[display.band(point.z)].addRect(CGRect(x:p.x-radius,y:p.y-radius,width:2*radius,height:2*radius))
            }
            for i in dots.indices.reversed() where !dots[i].isEmpty {
                ctx.fill(dots[i],with:.color(Ink.spectrum[i]))
            }
        }.allowsHitTesting(false).accessibilityHidden(true)
    }
}

struct Traces: View {
    let trace: Trace
    let channel: Channel
    let axes: [Int]
    let seconds: Double
    let compact: Bool
    private var limits: ClosedRange<Double> {
        var low = Double.infinity, high = -Double.infinity
        for reading in trace.values {
            for i in axes where reading.v[i].isFinite {
                low = min(low,reading.v[i])
                high = max(high,reading.v[i])
            }
        }
        guard low.isFinite, high.isFinite else { return -1...1 }
        let margin = max(channel == .audio ? 0.0001 : 0.005,(high-low)*0.1)
        return (low-margin)...(high+margin)
    }
    var body: some View {
        let range = limits
        HStack(spacing:6) {
            if !compact {
                let delta = range.upperBound-range.lowerBound
                let precision = delta < 0.01 ? 5 : (delta < 0.5 ? 3 : channel.digits)
                VStack(alignment:.trailing,spacing:0) {
                    Text(decimal(range.upperBound,precision))
                    Spacer()
                    Text(decimal((range.lowerBound+range.upperBound)*0.5,precision))
                    Spacer()
                    Text(decimal(range.lowerBound,precision))
                }.font(.system(size:11,design:.monospaced)).foregroundColor(Ink.muted)
            }
            plot(range)
        }
    }
    private func plot(_ range:ClosedRange<Double>) -> some View {
        Canvas { ctx,size in
            let w = size.width, h = size.height
            var grid = Path()
            for i in 0...4 {
                let y = h*CGFloat(i)/4
                grid.move(to:CGPoint(x:0,y:y));grid.addLine(to:CGPoint(x:w,y:y))
            }
            for i in 0...10 {
                let x = w*CGFloat(i)/10
                grid.move(to:CGPoint(x:x,y:0));grid.addLine(to:CGPoint(x:x,y:h))
            }
            ctx.stroke(grid,with:.color(Ink.line),lineWidth:0.7)
            guard let last = trace.values.last, let first = trace.values.first else {return}
            let delta = range.upperBound-range.lowerBound
            let span = channel == .audio ? max(0.000001,last.t-first.t) : seconds
            for i in axes {
                var path = Path(), end = CGPoint.zero
                var started = false
                for s in trace.values where s.v[i].isFinite {
                    let f = 1 - (last.t - s.t)/span
                    if f < -0.001 {continue}
                    let v = (range.upperBound-s.v[i])/delta
                    end = CGPoint(x:CGFloat(f)*(w-4),y:CGFloat(v)*h)
                    if started {path.addLine(to:end)} else {path.move(to:end);started = true}
                }
                guard started else {continue}
                ctx.stroke(path,with:.color(Ink.axes[i]),lineWidth:1.9)
                ctx.fill(Path(ellipseIn:CGRect(x:end.x-3,y:end.y-3,width:6,height:6)),with:.color(Ink.axes[i]))
            }
        }.allowsHitTesting(false).accessibilityHidden(true)
    }
}

struct AttitudePlot: View {
    let angles: V3
    var body: some View {
        Canvas { ctx,size in
            let a = cos(angles.x), b = sin(angles.x), c = cos(angles.y)
            let d = sin(angles.y), e = cos(angles.z), f = sin(angles.z)
            // Rotate the handset around X, Y, Z and view it from above.
            func vertex(_ x:Double,_ y:Double,_ z:Double) -> CGPoint {
                let ry = a*y - b*z, rz = b*y + a*z
                let xx = c*x + d*rz, zz = -d*x + c*rz
                let u = e*xx - f*ry, v = f*xx + e*ry
                let scale = Double(min(size.width,size.height))*0.37
                return CGPoint(x:Double(size.width)*0.5+scale*(0.87*u+0.5*v),
                    y:Double(size.height)*0.54+scale*(0.26*u-0.45*v-0.85*zz))
            }
            for z in [-0.09,0.09] {
                var p = Path()
                p.move(to:vertex(-0.51,-1,z));p.addLine(to:vertex(0.51,-1,z))
                p.addLine(to:vertex(0.51,1,z));p.addLine(to:vertex(-0.51,1,z));p.closeSubpath()
                ctx.fill(p,with:.color(z < 0 ? Ink.base : Ink.raised))
                ctx.stroke(p,with:.color(Ink.muted),lineWidth:1.4)
            }
            var slot = Path()
            slot.move(to:vertex(-0.18,0.83,0.1));slot.addLine(to:vertex(0.18,0.83,0.1))
            ctx.stroke(slot,with:.color(Ink.paper),lineWidth:3)
            for i in 0...2 {
                let pt = vertex(i == 0 ? 1.18 : 0,i == 1 ? 1.3 : 0,i == 2 ? 1.25 : 0)
                var line = Path()
                line.move(to:vertex(0,0,0.1));line.addLine(to:pt)
                ctx.stroke(line,with:.color(Ink.axes[i]),lineWidth:2)
                ctx.fill(Path(ellipseIn:CGRect(x:pt.x-3,y:pt.y-3,width:6,height:6)),with:.color(Ink.axes[i]))
            }
        }.frame(height:144).allowsHitTesting(false).accessibilityHidden(true)
    }
}
