import AppKit
import MetalKit
import SwiftUI
import simd

struct SlimeUniforms {
    var frame = SIMD4<Float>(repeating: 0)
    var body = SIMD4<Float>(repeating: 0)
    var left = SIMD4<Float>(0.70, -0.42, 0.42, 0)
    var right = SIMD4<Float>(0.70, -0.42, 0.42, 0)
    var look = SIMD4<Float>(repeating: 0)
    var eyes = SIMD4<Float>(1, 1, 0, 0)
    var brows = SIMD4<Float>(0, 0, 0.75, 0)
    var mouth = SIMD4<Float>(0, 0.5, 0.8, 0)
    var skin = SIMD4<Float>(0.8, 0, 0, 0)
    var tint = SIMD4<Float>(1, 1, 1, 0)
    var dye = SIMD4<Float>(0.33, 0.67, 1, 0)
}

final class GelRenderer {
    static let shared = GelRenderer()
    let device: MTLDevice
    private let queue: MTLCommandQueue
    private let pipeline: MTLRenderPipelineState

    init?() {
        guard let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue() else { return nil }
        do {
            let library = try device.makeLibrary(source: SlimeShader.source, options: nil)
            let plan = MTLRenderPipelineDescriptor()
            plan.vertexFunction = library.makeFunction(name: "slime_vertex")
            plan.fragmentFunction = library.makeFunction(name: "slime_fragment")
            plan.colorAttachments[0].pixelFormat = .bgra8Unorm
            pipeline = try device.makeRenderPipelineState(descriptor: plan)
        } catch {
            fputs("SSMESlime: \(error)\n", stderr)
            return nil
        }
        self.device = device
        self.queue = queue
    }

    func encode(_ slime: SlimeUniforms, pass: MTLRenderPassDescriptor, into buffer: MTLCommandBuffer) {
        guard let encoder = buffer.makeRenderCommandEncoder(descriptor: pass) else { return }
        var data = slime
        encoder.setRenderPipelineState(pipeline)
        encoder.setFragmentBytes(&data, length: MemoryLayout<SlimeUniforms>.stride, index: 0)
        encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        encoder.endEncoding()
    }

    func buffer() -> MTLCommandBuffer? { queue.makeCommandBuffer() }

    func picture(_ slime: SlimeUniforms, size: Int) -> (image: CGImage, milliseconds: Double)? {
        let plan = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: size, height: size, mipmapped: false)
        plan.usage = [.renderTarget, .shaderRead]
        plan.storageMode = .shared
        guard let texture = device.makeTexture(descriptor: plan), let buffer = buffer() else { return nil }
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = texture
        pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].storeAction = .store
        pass.colorAttachments[0].clearColor = MTLClearColor(red: 0, green: 0, blue: 0, alpha: 0)
        var data = slime
        data.frame.x = Float(size)
        data.frame.y = Float(size)
        encode(data, pass: pass, into: buffer)
        buffer.commit()
        buffer.waitUntilCompleted()
        var bytes = [UInt8](repeating: 0, count: size * size * 4)
        texture.getBytes(&bytes, bytesPerRow: size * 4, from: MTLRegionMake2D(0, 0, size, size), mipmapLevel: 0)
        let info = CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)
        guard let source = CGDataProvider(data: Data(bytes) as CFData),
              let image = CGImage(
                width: size, height: size, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: size * 4,
                space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: info, provider: source,
                decode: nil, shouldInterpolate: true, intent: .defaultIntent
              ) else { return nil }
        return (image, (buffer.gpuEndTime - buffer.gpuStartTime) * 1000)
    }
}
