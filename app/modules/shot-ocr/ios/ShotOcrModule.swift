import ExpoModulesCore
import Foundation
import Photos

public final class ShotOcrModule: Module {
  // 글자 읽기는 메모리와 연산을 많이 써서 한 번에 두 장까지만 해요.
  private let queue: OperationQueue = {
    let queue = OperationQueue()
    queue.maxConcurrentOperationCount = 2
    queue.qualityOfService = .userInitiated
    return queue
  }()

  public func definition() -> ModuleDefinition {
    Name("ShotOcr")

    // 사진첩 ID로 캡처 원본을 열어 글자를 읽어요. 이미지는 기기 밖으로 나가지 않아요.
    AsyncFunction("readText") { (id: String, promise: Promise) in
      guard let asset = PHAsset.fetchAssets(withLocalIdentifiers: [id], options: nil).firstObject else {
        return promise.reject("ERR_SHOT_NOT_FOUND", "The screenshot is not in the photo library.")
      }
      let options = PHImageRequestOptions()
      options.version = .current
      options.deliveryMode = .highQualityFormat
      options.isNetworkAccessAllowed = true // iCloud에만 있는 원본은 내려받아요.
      PHImageManager.default().requestImageDataAndOrientation(for: asset, options: options) { data, _, _, _ in
        guard let data else {
          return promise.reject("ERR_SHOT_READ", "The screenshot could not be loaded.")
        }
        self.queue.addOperation {
          autoreleasepool {
            do {
              promise.resolve(try ShotTextReader.read(data))
            } catch {
              promise.reject("ERR_SHOT_READ", "The text in the screenshot could not be read.")
            }
          }
        }
      }
    }
  }
}
