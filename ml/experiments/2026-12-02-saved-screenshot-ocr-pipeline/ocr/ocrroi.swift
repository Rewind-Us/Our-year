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
    let phone = Double(cg.height) / Double(cg.width) > 1.7
    if phone { req.regionOfInterest = CGRect(x: 0, y: 0.07, width: 1, height: 0.875) }
    req.minimumTextHeight = Float(ProcessInfo.processInfo.environment["MINH"] ?? "0") ?? 0
    try? VNImageRequestHandler(cgImage: cg).perform([req])
    var lines: [[String: Any]] = []
    for o in req.results ?? [] {
        guard let c = o.topCandidates(1).first else { continue }
        let b0 = o.boundingBox; let b = phone ? CGRect(x: b0.minX, y: 0.07 + b0.minY*0.875, width: b0.width, height: b0.height*0.875) : b0
        lines.append(["t": c.string, "x": b.minX, "y": 1 - b.maxY, "w": b.width, "h": b.height, "c": c.confidence])
    }
    let obj: [String: Any] = ["file": (path as NSString).lastPathComponent, "w": cg.width, "h": cg.height, "lines": lines]
    let d = try! JSONSerialization.data(withJSONObject: obj)
    print(String(data: d, encoding: .utf8)!)
}
