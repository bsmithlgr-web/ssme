import AppKit
import CoreImage
import Vision

struct Ink: Codable {
    var kind = "ink"
    var points: [[Double]]
    var breaks: [Int]
    var text = ""
    var color: String
    var fill: String
    var alpha = 1.0
    var width: Double
    var filled = true
}

struct Sketch: Codable {
    var shapes: [Ink]
    var cut: Double
    var picture: String
}

enum Sketcher {
    static let wide = 1000.0
    static let high = 750.0
    private static let side = 900.0
    private static let sRGB = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()

    static func sketch(_ data: Data, tones: Int = 7) -> Sketch? {
        guard let source = CIImage(data: data, options: [.applyOrientationProperty: true]) else { return nil }
        let scale = min(1, side / max(source.extent.width, source.extent.height))
        let small = source.transformed(by: CGAffineTransform(scaleX: scale, y: scale))
        guard let image = CIContext().createCGImage(small, from: small.extent.integral), let mask = subject(of: image) else { return nil }
        let w = image.width, h = image.height
        let inside = (0..<w * h).filter { mask[$0] > 0.5 }
        guard inside.count > w * h / 60, let channels = colours(of: image) else { return nil }
        let (middles, tone) = palette(channels, inside, tones)
        var left = w, right = 0, top = h, bottom = 0, border = 0
        for p in inside {
            let x = p % w, y = p / w
            left = min(left, x)
            right = max(right, x)
            top = min(top, y)
            bottom = max(bottom, y)
            if x < 3 || y < 3 || x > w - 4 || y > h - 4 { border += 1 }
        }
        let fit = min(wide * 0.94 / Double(right - left + 1), high * 0.94 / Double(bottom - top + 1))
        let shift = CGPoint(
            x: (wide - Double(right - left) * fit) / 2 - Double(left) * fit, y: (high - Double(bottom - top) * fit) / 2 - Double(top) * fit
        )
        func outlines(_ least: Double, _ on: (Int) -> Bool) -> [(points: [[Double]], breaks: [Int])] {
            contours(w, h, on).compactMap { rings in
                let placed = rings.map { $0.map { [round(($0.x * fit + shift.x) * 10) / 10, round(($0.y * fit + shift.y) * 10) / 10] } }.filter { area($0) > least }
                guard let first = placed.first, area(rings[0].map { [$0.x * fit, $0.y * fit] }) > least else { return nil }
                var points = first, breaks: [Int] = []
                for ring in placed.dropFirst() {
                    breaks.append(points.count)
                    points += ring
                }
                return (points, breaks)
            }
        }
        var shapes = outlines(500) { mask[$0] > 0.5 }.map {
            Ink(points: $0.points, breaks: $0.breaks, color: hex(middles[tones - 1], 0.55), fill: hex(middles[0]), width: 5)
        }
        for index in 1..<tones {
            shapes += outlines(index < 3 ? 160 : 70) { tone[$0] >= index }.map {
                Ink(points: $0.points, breaks: $0.breaks, color: hex(middles[index]), fill: hex(middles[index]), width: 0)
            }
        }
        guard !shapes.isEmpty else { return nil }
        return Sketch(shapes: shapes, cut: Double(border) / Double(2 * (w + h)), picture: picture(of: shapes))
    }

    private static func subject(of image: CGImage) -> [Float]? {
        let handler = VNImageRequestHandler(cgImage: image), request = VNGenerateForegroundInstanceMaskRequest()
        try? handler.perform([request])
        guard let seen = request.results?.first, !seen.allInstances.isEmpty,
              let buffer = try? seen.generateScaledMaskForImage(forInstances: seen.allInstances, from: handler) else { return nil }
        CVPixelBufferLockBaseAddress(buffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(buffer)?.assumingMemoryBound(to: Float.self) else { return nil }
        let wide = CVPixelBufferGetWidth(buffer), high = CVPixelBufferGetHeight(buffer), row = CVPixelBufferGetBytesPerRow(buffer) / 4
        var mask = [Float](repeating: 0, count: image.width * image.height)
        for y in 0..<image.height {
            for x in 0..<image.width {
                mask[y * image.width + x] = base[min(y * high / image.height, high - 1) * row + min(x * wide / image.width, wide - 1)]
            }
        }
        return mask
    }

    private static func colours(of image: CGImage) -> [[Float]]? {
        let w = image.width, h = image.height
        var raw = [UInt8](repeating: 0, count: w * h * 4)
        let drawn = raw.withUnsafeMutableBytes { bytes -> Bool in
            guard let context = CGContext(
                data: bytes.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: sRGB,
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
            ) else { return false }
            context.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
            return true
        }
        guard drawn else { return nil }
        return (0..<3).map { channel in soft(soft((0..<w * h).map { Float(raw[$0 * 4 + channel]) }, w, h, 2), w, h, 2) }
    }

    private static func light(_ c: [Float]) -> Float { 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2] }

    private static func palette(_ channels: [[Float]], _ inside: [Int], _ count: Int) -> ([[Float]], [Int]) {
        func colour(_ p: Int) -> [Float] { channels.map { $0[p] } }
        let sample = stride(from: 0, to: inside.count, by: max(1, inside.count / 6000)).map { inside[$0] }
        let ordered = sample.sorted { light(colour($0)) < light(colour($1)) }
        var middles = (0..<count).map { colour(ordered[(2 * $0 + 1) * ordered.count / (2 * count)]) }
        func nearest(_ p: Int) -> Int {
            var best = 0, least = Float.infinity
            for (index, middle) in middles.enumerated() {
                let r = channels[0][p] - middle[0], g = channels[1][p] - middle[1], b = channels[2][p] - middle[2]
                let gap = r * r * 0.8 + g * g * 1.4 + b * b * 0.6
                if gap < least { (best, least) = (index, gap) }
            }
            return best
        }
        for _ in 0..<12 {
            var sums = [[Float]](repeating: [0, 0, 0, 0], count: count)
            for p in sample {
                let index = nearest(p)
                for channel in 0..<3 { sums[index][channel] += channels[channel][p] }
                sums[index][3] += 1
            }
            for index in 0..<count where sums[index][3] > 0 { middles[index] = (0..<3).map { sums[index][$0] / sums[index][3] } }
        }
        middles.sort { light($0) > light($1) }
        var tone = [Int](repeating: -1, count: channels[0].count)
        for p in inside { tone[p] = nearest(p) }
        return (middles, tone)
    }

    private static func contours(_ w: Int, _ h: Int, _ on: (Int) -> Bool) -> [[[CGPoint]]] {
        var flat = [Float](repeating: 0, count: w * h)
        for p in 0..<w * h where on(p) { flat[p] = 255 }
        let bits = soft(flat, w, h, 2).map { $0 > 118 ? UInt8(255) : 0 }
        guard let provider = CGDataProvider(data: Data(bits) as CFData), let image = CGImage(
            width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 8, bytesPerRow: w, space: CGColorSpaceCreateDeviceGray(),
            bitmapInfo: CGBitmapInfo(rawValue: 0), provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent
        ) else { return [] }
        let request = VNDetectContoursRequest()
        request.contrastAdjustment = 1
        request.detectsDarkOnLight = false
        request.maximumImageDimension = 1024
        try? VNImageRequestHandler(cgImage: image).perform([request])
        var found: [[[CGPoint]]] = []
        func ring(_ contour: VNContour) -> [CGPoint] {
            ((try? contour.polygonApproximation(epsilon: 0.0009)) ?? contour).normalizedPoints.map {
                CGPoint(x: Double($0.x) * Double(w), y: (1 - Double($0.y)) * Double(h))
            }
        }
        func walk(_ contour: VNContour) {
            let rings = ([contour] + contour.childContours).map(ring).filter { $0.count > 3 }
            if !rings.isEmpty { found.append(rings) }
            for hole in contour.childContours { hole.childContours.forEach(walk) }
        }
        request.results?.first?.topLevelContours.forEach(walk)
        return found
    }

    private static func area(_ ring: [[Double]]) -> Double {
        var sum = 0.0
        for (index, a) in ring.enumerated() {
            let b = ring[(index + 1) % ring.count]
            sum += a[0] * b[1] - b[0] * a[1]
        }
        return abs(sum) / 2
    }

    private static func soft(_ a: [Float], _ w: Int, _ h: Int, _ r: Int) -> [Float] {
        var across = a, down = a
        let share = Float(2 * r + 1)
        for y in 0..<h {
            var sum: Float = 0
            for x in -r...r { sum += a[y * w + min(max(x, 0), w - 1)] }
            for x in 0..<w {
                across[y * w + x] = sum / share
                sum += a[y * w + min(x + r + 1, w - 1)] - a[y * w + max(x - r, 0)]
            }
        }
        for x in 0..<w {
            var sum: Float = 0
            for y in -r...r { sum += across[min(max(y, 0), h - 1) * w + x] }
            for y in 0..<h {
                down[y * w + x] = sum / share
                sum += across[min(y + r + 1, h - 1) * w + x] - across[max(y - r, 0) * w + x]
            }
        }
        return down
    }

    private static func hex(_ colour: [Float], _ strength: Float = 1) -> String {
        "#" + colour.map { String(format: "%02x", Int(min(255, max(0, $0 * strength)))) }.joined()
    }

    static func path(_ points: [[Double]], _ breaks: [Int], _ place: (Double, Double) -> CGPoint) -> CGPath {
        let path = CGMutablePath()
        for (index, point) in points.enumerated() where point.count == 2 {
            let spot = place(point[0], point[1])
            if index == 0 || breaks.contains(index) {
                if index > 0 { path.closeSubpath() }
                path.move(to: spot)
            } else {
                path.addLine(to: spot)
            }
        }
        path.closeSubpath()
        return path
    }

    private static func picture(of shapes: [Ink]) -> String {
        guard let context = CGContext(
            data: nil, width: 640, height: 480, bitsPerComponent: 8, bytesPerRow: 0, space: sRGB, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
        ) else { return "" }
        context.setFillColor(.white)
        context.fill(CGRect(x: 0, y: 0, width: 640, height: 480))
        for shape in shapes {
            let path = path(shape.points, shape.breaks) { CGPoint(x: $0 * 0.64, y: 480 - $1 * 0.64) }
            context.addPath(path)
            context.setFillColor(ScreenDrawingController.tint(shape.fill))
            context.fillPath(using: .evenOdd)
            if shape.width > 0 {
                context.addPath(path)
                context.setStrokeColor(ScreenDrawingController.tint(shape.color))
                context.setLineWidth(shape.width * 0.64)
                context.strokePath()
            }
        }
        guard let image = context.makeImage() else { return "" }
        return NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: 0.85])?.base64EncodedString() ?? ""
    }
}
