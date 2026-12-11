import AVFoundation
import CoreVideo
import ExpoModulesCore
import UIKit

// 이어북 영상(KAN-88). 앱이 그린 장면 이미지(PNG/JPEG 파일)를 차례로 이어 세로 MP4를 만들어요.
// 소리는 넣지 않아요(배경음악 라이선스를 정하면 추가). 모든 처리는 휴대폰 안에서 해요.
//
//   makeVideo({ frames: ["file:///.../0.png", ...], seconds: [1.2, 1.6, ...], width: 1080, height: 1920, fps: 30 })
//     → "file:///.../yearbook-<시각>.mp4"
public final class YearbookVideoModule: Module {
  public func definition() -> ModuleDefinition {
    Name("YearbookVideo")

    AsyncFunction("makeVideo") { (options: [String: Any], promise: Promise) in
      DispatchQueue.global(qos: .userInitiated).async {
        do {
          let url = try YearbookVideoWriter(options: options).write()
          promise.resolve(url.absoluteString)
        } catch let error as YearbookVideoError {
          promise.reject("ERR_YEARBOOK_VIDEO", error.message)
        } catch {
          promise.reject("ERR_YEARBOOK_VIDEO", error.localizedDescription)
        }
      }
    }
  }
}

struct YearbookVideoError: Error {
  let message: String
}

final class YearbookVideoWriter {
  private let frames: [URL]
  private let seconds: [Double]
  private let width: Int
  private let height: Int
  private let fps: Int32

  init(options: [String: Any]) throws {
    let paths = options["frames"] as? [String] ?? []
    frames = paths.compactMap { path in
      path.hasPrefix("file://") ? URL(string: path) : URL(fileURLWithPath: path)
    }
    guard !frames.isEmpty, frames.count == paths.count else {
      throw YearbookVideoError(message: "No frame images.")
    }
    let given = (options["seconds"] as? [NSNumber])?.map(\.doubleValue) ?? []
    seconds = frames.indices.map { index in index < given.count ? max(0.2, given[index]) : 1.5 }
    width = (options["width"] as? NSNumber)?.intValue ?? 1080
    height = (options["height"] as? NSNumber)?.intValue ?? 1920
    fps = Int32((options["fps"] as? NSNumber)?.intValue ?? 30)
    guard width % 2 == 0, height % 2 == 0, width > 0, height > 0, fps > 0 else {
      throw YearbookVideoError(message: "Invalid video size.")
    }
  }

  func write() throws -> URL {
    let output = FileManager.default.temporaryDirectory
      .appendingPathComponent("yearbook-\(Int(Date().timeIntervalSince1970 * 1000)).mp4")
    try? FileManager.default.removeItem(at: output)

    let writer = try AVAssetWriter(outputURL: output, fileType: .mp4)
    let settings: [String: Any] = [
      AVVideoCodecKey: AVVideoCodecType.h264,
      AVVideoWidthKey: width,
      AVVideoHeightKey: height,
      AVVideoCompressionPropertiesKey: [
        AVVideoAverageBitRateKey: 6_000_000,
        AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel,
        AVVideoMaxKeyFrameIntervalKey: Int(fps),
      ],
    ]
    let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
    input.expectsMediaDataInRealTime = false
    let adaptor = AVAssetWriterInputPixelBufferAdaptor(
      assetWriterInput: input,
      sourcePixelBufferAttributes: [
        kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32ARGB,
        kCVPixelBufferWidthKey as String: width,
        kCVPixelBufferHeightKey as String: height,
        kCVPixelBufferCGImageCompatibilityKey as String: true,
        kCVPixelBufferCGBitmapContextCompatibilityKey as String: true,
      ]
    )
    guard writer.canAdd(input) else { throw YearbookVideoError(message: "Cannot add video input.") }
    writer.add(input)
    guard writer.startWriting() else {
      throw YearbookVideoError(message: writer.error?.localizedDescription ?? "Cannot start writing.")
    }
    writer.startSession(atSourceTime: .zero)

    var frameIndex: Int64 = 0
    for (index, url) in frames.enumerated() {
      guard let image = UIImage(contentsOfFile: url.path)?.cgImage else {
        writer.cancelWriting()
        throw YearbookVideoError(message: "Cannot read frame \(index).")
      }
      let buffer = try pixelBuffer(for: image, pool: adaptor.pixelBufferPool)
      let count = max(1, Int64((seconds[index] * Double(fps)).rounded()))
      for _ in 0..<count {
        while !input.isReadyForMoreMediaData { Thread.sleep(forTimeInterval: 0.005) }
        let time = CMTime(value: frameIndex, timescale: fps)
        if !adaptor.append(buffer, withPresentationTime: time) {
          writer.cancelWriting()
          throw YearbookVideoError(message: writer.error?.localizedDescription ?? "Cannot append frame.")
        }
        frameIndex += 1
      }
    }
    input.markAsFinished()
    writer.endSession(atSourceTime: CMTime(value: frameIndex, timescale: fps))

    let done = DispatchSemaphore(value: 0)
    writer.finishWriting { done.signal() }
    done.wait()
    guard writer.status == .completed else {
      throw YearbookVideoError(message: writer.error?.localizedDescription ?? "Cannot finish video.")
    }
    return output
  }

  // 장면 이미지를 영상 크기에 꽉 채워(가운데 기준으로 잘라) 그려요.
  private func pixelBuffer(for image: CGImage, pool: CVPixelBufferPool?) throws -> CVPixelBuffer {
    var made: CVPixelBuffer?
    if let pool {
      CVPixelBufferPoolCreatePixelBuffer(nil, pool, &made)
    } else {
      CVPixelBufferCreate(nil, width, height, kCVPixelFormatType_32ARGB, [
        kCVPixelBufferCGImageCompatibilityKey: true,
        kCVPixelBufferCGBitmapContextCompatibilityKey: true,
      ] as CFDictionary, &made)
    }
    guard let buffer = made else { throw YearbookVideoError(message: "Cannot make pixel buffer.") }
    CVPixelBufferLockBaseAddress(buffer, [])
    defer { CVPixelBufferUnlockBaseAddress(buffer, []) }
    guard let context = CGContext(
      data: CVPixelBufferGetBaseAddress(buffer),
      width: width,
      height: height,
      bitsPerComponent: 8,
      bytesPerRow: CVPixelBufferGetBytesPerRow(buffer),
      space: CGColorSpaceCreateDeviceRGB(),
      bitmapInfo: CGImageAlphaInfo.noneSkipFirst.rawValue
    ) else { throw YearbookVideoError(message: "Cannot draw frame.") }

    context.setFillColor(UIColor.white.cgColor)
    context.fill(CGRect(x: 0, y: 0, width: width, height: height))
    let scale = max(Double(width) / Double(image.width), Double(height) / Double(image.height))
    let drawWidth = Double(image.width) * scale
    let drawHeight = Double(image.height) * scale
    let rect = CGRect(x: (Double(width) - drawWidth) / 2, y: (Double(height) - drawHeight) / 2, width: drawWidth, height: drawHeight)
    context.interpolationQuality = .high
    context.draw(image, in: rect)
    return buffer
  }
}
