import Foundation
import FoundationModels

struct Failure: Error { let kind: String; let text: String }

final class Mouth: @unchecked Sendable {
    private let lock = NSLock()
    func say(_ value: [String: Any]) {
        guard var data = try? JSONSerialization.data(withJSONObject: value) else { return }
        data.append(0x0A)
        lock.withLock { FileHandle.standardOutput.write(data) }
    }
}

struct SchemaBuilder {
    private var count = 0

    mutating func build(_ node: [String: Any]) throws -> DynamicGenerationSchema {
        count += 1
        let name = "part\(count)", about = node["description"] as? String
        if let choices = node["enum"] as? [String] {
            guard !choices.isEmpty else { throw Failure(kind: "request", text: "empty choice") }
            return DynamicGenerationSchema(name: name, description: about, anyOf: choices)
        }
        switch node["type"] as? String {
        case "object":
            let rows = node["fields"] as? [[Any]] ?? []
            var fields: [DynamicGenerationSchema.Property] = []
            for row in rows {
                guard row.count == 2, let key = row[0] as? String, let child = row[1] as? [String: Any] else { continue }
                fields.append(.init(name: key, description: child["description"] as? String, schema: try build(child)))
            }
            return DynamicGenerationSchema(name: name, description: about, properties: fields)
        case "array":
            let item = try build(node["items"] as? [String: Any] ?? ["type": "string"])
            return DynamicGenerationSchema(arrayOf: item, minimumElements: node["min"] as? Int, maximumElements: node["max"] as? Int)
        case "boolean": return DynamicGenerationSchema(type: Bool.self)
        case "integer": return DynamicGenerationSchema(type: Int.self)
        case "number": return DynamicGenerationSchema(type: Double.self)
        default: return DynamicGenerationSchema(type: String.self)
        }
    }
}

func answer(_ ask: [String: Any]) async throws -> Any {
    let model = SystemLanguageModel(guardrails: .permissiveContentTransformations)
    guard case .available = model.availability else {
        throw Failure(kind: "missing_key", text: "the on-device model is off: turn on Apple Intelligence in System Settings")
    }
    let session = LanguageModelSession(model: model, instructions: ask["system"] as? String ?? "")
    let options = GenerationOptions(sampling: .greedy, maximumResponseTokens: ask["max"] as? Int)
    let text = ask["prompt"] as? String ?? ""
    let prompt: Prompt
    if let path = ask["image"] as? String, #available(macOS 27.0, *) {
        prompt = Prompt { Attachment(imageURL: URL(fileURLWithPath: path)); text }
    } else {
        prompt = Prompt(text)
    }
    guard let shape = ask["schema"] as? [String: Any] else {
        return try await session.respond(to: prompt, options: options).content
    }
    var builder = SchemaBuilder()
    let schema = try GenerationSchema(root: builder.build(shape), dependencies: [])
    let most = ask["chars"] as? Int ?? 4000
    var json = "{}"
    for try await part in session.streamResponse(to: prompt, schema: schema, includeSchemaInPrompt: ask["show_schema"] as? Bool ?? true, options: options) {
        json = part.rawContent.jsonString
        if json.count > most { break }
    }
    return try JSONSerialization.jsonObject(with: Data(json.utf8), options: [.fragmentsAllowed])
}

func kind(of error: Error) -> String {
    let text = String(describing: error).lowercased()
    if text.contains("contextwindow") || text.contains("context size") { return "too_long" }
    if text.contains("guardrail") || text.contains("refus") { return "refusal" }
    if text.contains("ratelimit") { return "rate" }
    return "request"
}

let mouth = Mouth()
while let line = readLine() {
    guard let data = line.data(using: .utf8), let ask = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { continue }
    let id = ask["id"] as? Int ?? 0, started = Date()
    do {
        let value = try await answer(ask)
        mouth.say(["id": id, "value": value, "ms": Int(Date().timeIntervalSince(started) * 1000)])
    } catch let failure as Failure {
        mouth.say(["id": id, "error": failure.kind, "text": failure.text])
    } catch {
        mouth.say(["id": id, "error": kind(of: error), "text": String(String(describing: error).prefix(400))])
    }
}
