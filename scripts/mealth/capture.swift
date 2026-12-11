// MEALTH: a 3D model from a folder of photos, made on this Mac with Apple's Object Capture (RealityKit).
// Nothing leaves the Mac. Usage: mealth-capture <photos folder> <out.usdz> <out.obj>
// Prints one JSON line per event: {"event":"progress","fraction":0.4}, {"event":"done"}, {"event":"error","message":…}.
// Needs macOS 12 or later on a Mac that Object Capture supports (Apple silicon, or a Mac with a capable GPU).
import Foundation
import ModelIO
import RealityKit

func say(_ fields: [String: Any]) {
    if let data = try? JSONSerialization.data(withJSONObject: fields), let line = String(data: data, encoding: .utf8) {
        print(line)
        fflush(stdout)
    }
}

let args = CommandLine.arguments
guard args.count == 4 else {
    say(["event": "error", "message": "usage: mealth-capture <photos folder> <out.usdz> <out.obj>"])
    exit(2)
}
let input = URL(fileURLWithPath: args[1], isDirectory: true)
let usdz = URL(fileURLWithPath: args[2])
let obj = URL(fileURLWithPath: args[3])

guard #available(macOS 12.0, *) else {
    say(["event": "unsupported", "message": "Object Capture needs macOS 12 or later"])
    exit(3)
}
guard PhotogrammetrySession.isSupported else {
    say(["event": "unsupported", "message": "Object Capture is not supported on this Mac"])
    exit(3)
}

var configuration = PhotogrammetrySession.Configuration()
configuration.sampleOrdering = .unordered
configuration.featureSensitivity = .normal
let session: PhotogrammetrySession
do {
    session = try PhotogrammetrySession(input: input, configuration: configuration)
} catch {
    say(["event": "error", "message": "\(error)"])
    exit(1)
}

Task {
    do {
        for try await output in session.outputs {
            switch output {
            case .requestProgress(_, let fraction):
                say(["event": "progress", "fraction": fraction])
            case .requestComplete(_, let result):
                if case .modelFile(let url) = result {
                    // the same model as OBJ, so the page can draw it without a USDZ reader
                    let asset = MDLAsset(url: url)
                    try? asset.export(to: obj)
                    say(["event": "model", "usdz": url.path, "obj": obj.path])
                }
            case .requestError(_, let error):
                say(["event": "error", "message": "\(error)"])
                exit(1)
            case .processingComplete:
                say(["event": "done"])
                exit(0)
            case .invalidSample(let id, let reason):
                say(["event": "skipped", "sample": id, "reason": reason])
            default:
                break
            }
        }
    } catch {
        say(["event": "error", "message": "\(error)"])
        exit(1)
    }
}

do {
    try session.process(requests: [.modelFile(url: usdz, detail: .reduced)])
} catch {
    say(["event": "error", "message": "\(error)"])
    exit(1)
}
dispatchMain()
