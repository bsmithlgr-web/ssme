import AppKit
import QuartzCore
import Vision

public struct DrawnShape: Decodable, Equatable {
    public let kind: String
    public let points: [[Double]]
    public let text: String
    public let color: String
    public let width: Double
    public let filled: Bool
    public var fill: String?
    public var alpha: Double?
    public var breaks: [Int]?
}

public struct DrawPayload: Decodable, Equatable {
    public let clear: Bool
    public let shapes: [DrawnShape]
}

@MainActor
final class ScreenDrawingController {
    private let panel: FloatingSlimePanel
    private let canvas = CALayer()
    private var nextStart: CFTimeInterval = 0
    private(set) var shapeCount = 0

    var letsMouseThrough: Bool { panel.ignoresMouseEvents && !panel.canBecomeKey }
    var isShown: Bool { panel.isVisible }

    init() {
        let frame = (NSScreen.main ?? NSScreen.screens.first)?.frame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        panel = FloatingSlimePanel(contentRect: frame)
        panel.ignoresMouseEvents = true
        panel.level = .statusBar
        let view = NSView(frame: NSRect(origin: .zero, size: frame.size))
        view.wantsLayer = true
        canvas.frame = view.bounds
        view.layer?.addSublayer(canvas)
        panel.contentView = view
    }

    static func color(_ hex: String) -> NSColor {
        let value = UInt32(hex.dropFirst(), radix: 16) ?? 0x4FD8FF
        return NSColor(
            red: CGFloat((value >> 16) & 0xFF) / 255, green: CGFloat((value >> 8) & 0xFF) / 255,
            blue: CGFloat(value & 0xFF) / 255, alpha: 1
        )
    }

    nonisolated static func tint(_ hex: String) -> CGColor {
        let value = UInt32(hex.dropFirst(), radix: 16) ?? 0x4FD8FF
        return CGColor(
            srgbRed: CGFloat((value >> 16) & 0xFF) / 255, green: CGFloat((value >> 8) & 0xFF) / 255, blue: CGFloat(value & 0xFF) / 255, alpha: 1
        )
    }

    static func path(for shape: DrawnShape, in size: CGSize) -> CGPath? {
        let points = shape.points.compactMap { pair -> CGPoint? in
            guard pair.count == 2 else { return nil }
            return CGPoint(x: pair[0] / 1000 * size.width, y: (1 - pair[1] / 1000) * size.height)
        }
        guard let first = points.first, points.count >= 2 else { return nil }
        let last = points[points.count - 1]
        let box = CGRect(x: min(first.x, last.x), y: min(first.y, last.y), width: abs(last.x - first.x), height: abs(last.y - first.y))
        let path = CGMutablePath()
        switch shape.kind {
        case "ellipse":
            path.addEllipse(in: box)
        case "rect":
            path.addRoundedRect(in: box, cornerWidth: min(6, box.width / 2), cornerHeight: min(6, box.height / 2))
        case "arrow":
            path.move(to: first)
            path.addLine(to: last)
            let angle = atan2(last.y - first.y, last.x - first.x)
            let length = max(14, shape.width * 4)
            for side in [CGFloat.pi * 0.84, -CGFloat.pi * 0.84] {
                path.move(to: last)
                path.addLine(to: CGPoint(x: last.x + cos(angle + side) * length, y: last.y + sin(angle + side) * length))
            }
        default:
            let closed = shape.kind == "polygon"
            if points.count < (closed ? 8 : 5) {
                path.addLines(between: points)
            } else {
                let count = points.count
                func at(_ index: Int) -> CGPoint { closed ? points[(index + count) % count] : points[min(max(index, 0), count - 1)] }
                path.move(to: first)
                for index in 0..<(closed ? count : count - 1) {
                    let a = at(index - 1), b = at(index), c = at(index + 1), d = at(index + 2)
                    path.addCurve(
                        to: c, control1: CGPoint(x: b.x + (c.x - a.x) / 6, y: b.y + (c.y - a.y) / 6),
                        control2: CGPoint(x: c.x - (d.x - b.x) / 6, y: c.y - (d.y - b.y) / 6)
                    )
                }
            }
            if closed { path.closeSubpath() }
        }
        return path
    }

    func apply(_ payload: DrawPayload) {
        if payload.clear { clear() }
        guard !payload.shapes.isEmpty else { return }
        fill(payload)
        panel.orderFrontRegardless()
    }

    func fill(_ payload: DrawPayload) {
        let now = canvas.convertTime(CACurrentMediaTime(), from: nil)
        var start = max(now, nextStart)
        let ink = payload.shapes.filter { $0.kind == "ink" }, rest = payload.shapes.filter { $0.kind != "ink" }.map(onScreen)
        if !ink.isEmpty { start = paint(ink, at: start) }
        let pace = min(0.45, 6.0 / Double(max(rest.count, 1)))
        for shape in rest {
            add(shape, at: start, duration: pace)
            start += shape.kind == "picture" ? 2.6 : pace
        }
        nextStart = start
    }

    private var sheetFit: (scale: Double, left: Double, low: Double) {
        let size = canvas.bounds.size, scale = min(size.width / Sketcher.wide, size.height / Sketcher.high) * 0.88
        return (scale, (size.width - Sketcher.wide * scale) / 2, (size.height - Sketcher.high * scale) / 2)
    }

    private func onScreen(_ shape: DrawnShape) -> DrawnShape {
        guard shape.kind == "cutout" else { return shape }
        let size = canvas.bounds.size, fit = sheetFit
        let points = shape.points.filter { $0.count == 2 }.map {
            [(fit.left + $0[0] * fit.scale) / size.width * 1000, (1 - (fit.low + (Sketcher.high - $0[1]) * fit.scale) / size.height) * 1000]
        }
        return DrawnShape(kind: "picture", points: points, text: shape.text, color: shape.color, width: shape.width, filled: shape.filled)
    }

    private func paint(_ shapes: [DrawnShape], at begin: CFTimeInterval) -> CFTimeInterval {
        let size = canvas.bounds.size, (scale, left, low) = sheetFit
        let sheet = CALayer()
        sheet.frame = CGRect(origin: .zero, size: size)
        sheet.shadowColor = NSColor.black.cgColor
        sheet.shadowOpacity = 0.32
        sheet.shadowRadius = 9
        sheet.shadowOffset = CGSize(width: 0, height: -3)
        canvas.addSublayer(sheet)
        func outline(_ shape: DrawnShape) -> CGPath {
            Sketcher.path(shape.points, shape.breaks ?? []) { CGPoint(x: left + $0 * scale, y: low + (Sketcher.high - $1) * scale) }
        }
        var passes: [[DrawnShape]] = []
        for shape in shapes {
            if let last = passes.last?.first, last.fill == shape.fill, passes[passes.count - 1].count < 200 {
                passes[passes.count - 1].append(shape)
            } else {
                passes.append([shape])
            }
        }
        let drawing = 1.9, each = max(0.14, min(0.62, 4.6 / Double(passes.count)))
        let whole = CGMutablePath()
        shapes.filter { $0.width > 0 }.forEach { whole.addPath(outline($0)) }
        if whole.isEmpty, let first = shapes.first { whole.addPath(outline(first)) }
        var start = begin + drawing * 0.82
        for pass in passes {
            let coat = CALayer()
            coat.frame = sheet.bounds
            let area = CGMutablePath()
            for shape in pass {
                let layer = CAShapeLayer(), path = outline(shape)
                layer.path = path
                layer.fillRule = .evenOdd
                layer.fillColor = (shape.fill ?? "").isEmpty ? nil : Self.tint(shape.fill ?? shape.color)
                layer.strokeColor = shape.width > 0 ? Self.tint(shape.color) : nil
                layer.lineWidth = shape.width * scale
                layer.lineJoin = .round
                layer.opacity = Float(shape.alpha ?? 1)
                coat.addSublayer(layer)
                area.addPath(path)
                shapeCount += 1
            }
            coat.mask = brush(over: area.boundingBox.insetBy(dx: -8, dy: -8), at: start, duration: each * 1.5)
            sheet.addSublayer(coat)
            start += each
        }
        let pen = CAShapeLayer()
        pen.path = whole
        pen.fillColor = nil
        pen.strokeColor = NSColor(white: 0.15, alpha: 1).cgColor
        pen.lineWidth = max(2, 4 * scale)
        pen.lineCap = .round
        pen.lineJoin = .round
        pen.opacity = 0
        let line = CABasicAnimation(keyPath: "strokeEnd")
        line.fromValue = 0
        line.toValue = 1
        line.duration = drawing
        line.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        let fade = CAKeyframeAnimation(keyPath: "opacity")
        fade.values = [1, 1, 0]
        fade.keyTimes = [0, 0.8, 1]
        fade.duration = drawing + 1.2
        let both = CAAnimationGroup()
        both.animations = [line, fade]
        both.beginTime = begin
        both.duration = fade.duration
        pen.add(both, forKey: "draw")
        canvas.addSublayer(pen)
        return start + 0.4
    }

    private func brush(over box: CGRect, at start: CFTimeInterval, duration: CFTimeInterval) -> CAShapeLayer {
        let band = max(24, min(box.width, box.height) / 5), path = CGMutablePath()
        var reach = -box.height, up = true
        while reach < box.width + band {
            let low = CGPoint(x: box.minX + reach, y: box.minY - band), high = CGPoint(x: box.minX + reach + box.height, y: box.maxY + band)
            if path.isEmpty { path.move(to: low) }
            path.addLine(to: up ? low : high)
            path.addLine(to: up ? high : low)
            up.toggle()
            reach += band * 0.72
        }
        let mask = CAShapeLayer()
        mask.path = path
        mask.fillColor = nil
        mask.strokeColor = NSColor.black.cgColor
        mask.lineWidth = band * 1.5
        mask.lineCap = .round
        mask.lineJoin = .round
        let sweep = CABasicAnimation(keyPath: "strokeEnd")
        sweep.fromValue = 0
        sweep.toValue = 1
        sweep.beginTime = start
        sweep.duration = duration
        sweep.fillMode = .backwards
        mask.add(sweep, forKey: "sweep")
        return mask
    }

    func snapshot() -> CGImage? {
        let size = canvas.bounds.size
        guard let context = CGContext(
            data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { return nil }
        context.setFillColor(NSColor.white.cgColor)
        context.fill(CGRect(origin: .zero, size: size))
        canvas.render(in: context)
        return context.makeImage()
    }

    private func add(_ shape: DrawnShape, at start: CFTimeInterval, duration: CFTimeInterval) {
        if shape.kind == "picture" { return trace(shape, at: start) }
        let color = Self.color(shape.color)
        let layer: CALayer
        let animation: CABasicAnimation
        if shape.kind == "text" {
            guard let point = shape.points.first, point.count == 2 else { return }
            let size = max(16, shape.width * 5)
            let label = CATextLayer()
            label.string = shape.text
            label.font = NSFont.systemFont(ofSize: size, weight: .bold)
            label.fontSize = size
            label.foregroundColor = color.cgColor
            label.contentsScale = panel.backingScaleFactor
            let measured = (shape.text as NSString).size(withAttributes: [.font: NSFont.systemFont(ofSize: size, weight: .bold)])
            label.frame = CGRect(
                x: point[0] / 1000 * canvas.bounds.width,
                y: (1 - point[1] / 1000) * canvas.bounds.height - measured.height,
                width: measured.width + 8, height: measured.height + 4
            )
            layer = label
            animation = CABasicAnimation(keyPath: "opacity")
        } else {
            guard let path = Self.path(for: shape, in: canvas.bounds.size) else { return }
            let stroke = CAShapeLayer()
            stroke.path = path
            stroke.strokeColor = color.cgColor
            stroke.fillColor = shape.filled ? color.withAlphaComponent(0.35).cgColor : nil
            stroke.lineWidth = shape.width
            stroke.lineCap = .round
            stroke.lineJoin = .round
            layer = stroke
            animation = CABasicAnimation(keyPath: shape.filled ? "opacity" : "strokeEnd")
        }
        layer.shadowColor = NSColor.black.cgColor
        layer.shadowOpacity = 0.35
        layer.shadowRadius = 2
        layer.shadowOffset = .zero
        animation.fromValue = 0
        animation.toValue = 1
        animation.beginTime = start
        animation.duration = duration
        animation.fillMode = .backwards
        layer.add(animation, forKey: "appear")
        canvas.addSublayer(layer)
        shapeCount += 1
    }

    nonisolated static func artwork(_ text: String, side: CGFloat) -> CGImage? {
        let words = NSAttributedString(string: text, attributes: [.font: NSFont(name: "AppleColorEmoji", size: side * 0.78) ?? .systemFont(ofSize: side * 0.78)])
        let size = words.size()
        guard let context = CGContext(
            data: nil, width: Int(side), height: Int(side), bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { return nil }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
        words.draw(at: CGPoint(x: (side - size.width) / 2, y: (side - size.height) / 2))
        NSGraphicsContext.restoreGraphicsState()
        return context.makeImage()
    }

    nonisolated static func lines(of image: CGImage) -> CGPath? {
        let side = CGFloat(image.width)
        guard let context = CGContext(
            data: nil, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue
        ) else { return nil }
        context.setFillColor(gray: 1, alpha: 1)
        context.fill(CGRect(x: 0, y: 0, width: side, height: side))
        context.draw(image, in: CGRect(x: 0, y: 0, width: side, height: side))
        guard let flat = context.makeImage() else { return nil }
        let request = VNDetectContoursRequest()
        request.contrastAdjustment = 2.2
        request.detectsDarkOnLight = true
        try? VNImageRequestHandler(cgImage: flat).perform([request])
        return request.results?.first?.normalizedPath
    }

    private func trace(_ shape: DrawnShape, at start: CFTimeInterval) {
        guard let first = shape.points.first, let last = shape.points.last, first.count == 2, last.count == 2 else { return }
        let size = canvas.bounds.size
        let side = max(120, min(abs(last[0] - first[0]) / 1000 * size.width, abs(last[1] - first[1]) / 1000 * size.height))
        let middle = CGPoint(x: (first[0] + last[0]) / 2000 * size.width, y: (1 - (first[1] + last[1]) / 2000) * size.height)
        let frame = CGRect(x: middle.x - side / 2, y: middle.y - side / 2, width: side, height: side)
        guard let image = Self.artwork(shape.text, side: 1024) else { return }
        let picture = CALayer()
        picture.frame = frame
        picture.contents = image
        let appear = CABasicAnimation(keyPath: "opacity")
        appear.fromValue = 0
        appear.toValue = 1
        appear.beginTime = start + 1.7
        appear.duration = 0.8
        appear.fillMode = .backwards
        picture.add(appear, forKey: "appear")
        canvas.addSublayer(picture)
        shapeCount += 1
        guard let outline = Self.lines(of: image) else { return }
        var place = CGAffineTransform(scaleX: side, y: side)
        let pen = CAShapeLayer()
        pen.frame = frame
        pen.path = outline.copy(using: &place)
        pen.fillColor = nil
        pen.strokeColor = NSColor(white: 0.16, alpha: 1).cgColor
        pen.lineWidth = max(1.6, side / 260)
        pen.lineCap = .round
        pen.lineJoin = .round
        pen.opacity = 0
        let draw = CABasicAnimation(keyPath: "strokeEnd")
        draw.fromValue = 0
        draw.toValue = 1
        draw.duration = 1.9
        draw.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        let fade = CAKeyframeAnimation(keyPath: "opacity")
        fade.values = [1, 1, 0]
        fade.keyTimes = [0, 0.76, 1]
        fade.duration = 2.7
        let both = CAAnimationGroup()
        both.animations = [draw, fade]
        both.beginTime = start
        both.duration = 2.7
        pen.add(both, forKey: "draw")
        canvas.addSublayer(pen)
    }

    func clear() {
        canvas.sublayers?.forEach { $0.removeFromSuperlayer() }
        nextStart = 0
        shapeCount = 0
        panel.orderOut(nil)
    }
}
