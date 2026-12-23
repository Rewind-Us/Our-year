import CoreGraphics
import Foundation
import ImageIO
import Vision

// 캡처 모델(gp2-v1)은 macOS Vision이 이 설정으로 읽은 글자로 학습했어요(KAN-128).
// 설정이나 좌표 계산을 바꾸면 모델 입력이 학습 때와 달라져요. 자세한 내용은 docs/shots-api.md에 있어요.
// 맥에서도 그대로 돌려 학습 데이터와 비교할 수 있게 Expo와 UIKit은 쓰지 않아요.
enum ShotTextReader {
  enum Failure: Error {
    case unreadableImage
  }

  /// {"w", "h": 픽셀 크기, "lines": [{"t", "x", "y", "w", "h", "c"}]}. 좌표는 0~1이고 원점은 왼쪽 위예요.
  static func read(_ data: Data) throws -> [String: Any] {
    guard let source = CGImageSourceCreateWithData(data as CFData, nil),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil)
    else { throw Failure.unreadableImage }
    let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any]
    let raw = (properties?[kCGImagePropertyOrientation] as? NSNumber)?.uint32Value ?? 1
    let orientation = CGImagePropertyOrientation(rawValue: raw) ?? .up

    let request = VNRecognizeTextRequest()
    request.revision = VNRecognizeTextRequestRevision3
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["ko-KR", "en-US"]
    request.usesLanguageCorrection = true
    request.automaticallyDetectsLanguage = false
    request.minimumTextHeight = 0
    try VNImageRequestHandler(cgImage: image, orientation: orientation, options: [:]).perform([request])

    // 좌표는 반올림하지 않아요. 반올림하면 서버의 문단 합치기 결과가 달라져요.
    let lines: [[String: Any]] = (request.results ?? []).compactMap { observation in
      guard let text = observation.topCandidates(1).first else { return nil }
      let box = observation.boundingBox
      return [
        "t": text.string,
        "x": Double(box.minX),
        "y": Double(1 - box.maxY),
        "w": Double(box.width),
        "h": Double(box.height),
        "c": Double(text.confidence)
      ]
    }
    let sideways = [.left, .leftMirrored, .right, .rightMirrored].contains(orientation)
    return [
      "w": sideways ? image.height : image.width,
      "h": sideways ? image.width : image.height,
      "lines": lines
    ]
  }
}
