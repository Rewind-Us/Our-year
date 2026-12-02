import Foundation
import Vision
import AppKit
// 한 장당 JSON 한 줄: {"file":..., "w":..., "h":..., "lines":[{"t":..,"x":..,"y":..,"w":..,"h":..,"c":..}]}  (좌표는 0~1, y는 위에서부터)
for path in CommandLine.arguments.dropFirst() {
    guard let img = NSImage(contentsOfFile: path), let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { continue }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["ko-KR", "en-US"]
    req.usesLanguageCorrection = true
    try? VNImageRequestHandler(cgImage: cg).perform([req])
    var lines: [[String: Any]] = []
    for o in req.results ?? [] {
        guard let c = o.topCandidates(1).first else { continue }
        let b = o.boundingBox
        lines.append(["t": c.string, "x": b.minX, "y": 1 - b.maxY, "w": b.width, "h": b.height, "c": c.confidence])
    }
    let obj: [String: Any] = ["file": (path as NSString).lastPathComponent, "w": cg.width, "h": cg.height, "lines": lines]
    let d = try! JSONSerialization.data(withJSONObject: obj)
    print(String(data: d, encoding: .utf8)!)
}
