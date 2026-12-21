import Foundation
import FoundationModels

struct Message: Decodable {
    let role: String
    let content: String
}

struct Observation: Decodable {
    let remaining_lookups: Int
}

let lookup = DynamicGenerationSchema(name: "Read", properties: [
    .init(name: "lookup", description: "Exact source name to read", schema: .init(type: String.self))
])
let decision = DynamicGenerationSchema(name: "Decision", properties: [
    .init(name: "verdict", schema: .init(name: "Verdict", anyOf: ["close", "defer", "escalate"])),
    .init(name: "action", schema: .init(name: "Action", anyOf: ["record", "request_evidence", "page_ir"])),
    .init(name: "citations", description: "Copy the matching event id and review id fields. Never cite ref or subject.",
          schema: .init(arrayOf: .init(type: String.self), minimumElements: 2, maximumElements: 2))
])
do {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    let messages = try JSONDecoder().decode([Message].self, from: data)
    guard let system = messages.first, system.role == "system",
          let last = messages.last, last.role == "user" else { exit(2) }
    let state = try JSONDecoder().decode(Observation.self, from: Data(last.content.utf8))
    let session = LanguageModelSession(instructions: system.content)
    let history = messages.dropFirst().map { "\($0.role): \($0.content)" }.joined(separator: "\n")
    let options = GenerationOptions(samplingMode: .greedy, maximumResponseTokens: 160)
    let schema = try GenerationSchema(root: state.remaining_lookups == 0 ? decision : lookup, dependencies: [])
    let response = try await session.respond(to: history, schema: schema, options: options)
    print(response.content.jsonString)
} catch {
    FileHandle.standardError.write(Data("Local model request failed. Check Apple Intelligence availability.\n".utf8))
    exit(1)
}
