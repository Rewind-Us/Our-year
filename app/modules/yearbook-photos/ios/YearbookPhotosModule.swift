import Darwin
import ExpoModulesCore
import Photos
import PhotosUI
import UIKit

private func pickerClockMs() -> Double {
  Double(DispatchTime.now().uptimeNanoseconds) / 1_000_000
}

public final class YearbookPhotosModule: Module {
  private var pickerDelegate: YearbookPickerDelegate?
  private var previousBatteryMonitoring: Bool?

  public func definition() -> ModuleDefinition {
    Name("YearbookPhotos")

    Function("pickerClockMs") {
      pickerClockMs()
    }

    AsyncFunction("setPerformanceMonitoring") { (on: Bool) in
      if on {
        if self.previousBatteryMonitoring == nil { self.previousBatteryMonitoring = UIDevice.current.isBatteryMonitoringEnabled }
        UIDevice.current.isBatteryMonitoringEnabled = true
      } else if let previous = self.previousBatteryMonitoring {
        UIDevice.current.isBatteryMonitoringEnabled = previous
        self.previousBatteryMonitoring = nil
      }
    }.runOnQueue(.main)

    AsyncFunction("readPerformance") { () -> [String: Any] in
      var info = mach_task_basic_info()
      var count = mach_msg_type_number_t(MemoryLayout<mach_task_basic_info>.size / MemoryLayout<integer_t>.size)
      let capacity = Int(count)
      let result = withUnsafeMutablePointer(to: &info) { pointer in
        pointer.withMemoryRebound(to: integer_t.self, capacity: capacity) {
          task_info(mach_task_self_, task_flavor_t(MACH_TASK_BASIC_INFO), $0, &count)
        }
      }
      let device = UIDevice.current
      let battery = device.batteryLevel
      var machine = utsname()
      uname(&machine)
      let deviceId = withUnsafeBytes(of: &machine.machine) { bytes in String(decoding: bytes.prefix { $0 != 0 }, as: UTF8.self) }
      return [
        "residentMb": result == KERN_SUCCESS ? Double(info.resident_size) / 1_048_576 : -1,
        "thermal": ProcessInfo.processInfo.thermalState.rawValue,
        "battery": battery, "device": deviceId, "ios": device.systemVersion
      ]
    }.runOnQueue(.main)

    AsyncFunction("pickPhotos") { (promise: Promise) in
      let auth = PHPhotoLibrary.authorizationStatus(for: .readWrite)
      guard auth == .authorized || auth == .limited else {
        return promise.reject("ERR_PHOTO_ACCESS", "Photo library read access is required.")
      }
      guard self.pickerDelegate == nil, let presenter = self.appContext?.utilities?.currentViewController() else {
        return promise.reject("ERR_PHOTO_PICKER", "The photo picker cannot be opened.")
      }

      var configuration = PHPickerConfiguration(photoLibrary: .shared())
      configuration.filter = .images
      configuration.selectionLimit = 0
      configuration.selection = .ordered
      configuration.preferredAssetRepresentationMode = .current

      let picker = PHPickerViewController(configuration: configuration)
      picker.isModalInPresentation = true
      let delegate = YearbookPickerDelegate { [weak self] results, timing in
        self?.pickerDelegate = nil
        guard !results.isEmpty else { return promise.resolve() }

        // 선택한 사진의 원본이나 itemProvider를 열지 않고 식별자와 촬영일만 넘겨요.
        let ids = results.compactMap(\.assetIdentifier)
        let fetched = PHAsset.fetchAssets(withLocalIdentifiers: ids, options: nil)
        var byId: [String: [String: Any]] = [:]
        fetched.enumerateObjects { asset, _, _ in
          guard let capturedAt = asset.creationDate else { return }
          byId[asset.localIdentifier] = [
            "id": asset.localIdentifier,
            "uri": "ph://\(asset.localIdentifier)",
            "creationTime": capturedAt.timeIntervalSince1970 * 1000
          ]
        }
        promise.resolve([
          "selectedCount": results.count,
          "photos": ids.compactMap { byId[$0] },
          "timing": timing
        ] as [String: Any])
      }
      self.pickerDelegate = delegate
      picker.delegate = delegate
      presenter.present(picker, animated: true)
    }.runOnQueue(.main)

    AsyncFunction("readThumbnail") { (id: String, promise: Promise) in
      guard let asset = PHAsset.fetchAssets(withLocalIdentifiers: [id], options: nil).firstObject else {
        return promise.resolve()
      }
      let size = CGSize(width: 224, height: 224)
      let options = PHImageRequestOptions()
      options.resizeMode = .exact
      options.deliveryMode = .fastFormat
      options.isNetworkAccessAllowed = false

      let manager = PHImageManager.default()
      var finished = false
      let request = manager.requestImage(for: asset, targetSize: size, contentMode: .aspectFit, options: options) { image, _ in
        DispatchQueue.main.async {
          guard !finished else { return }
          finished = true
          guard let image else { return promise.resolve() }
          let format = UIGraphicsImageRendererFormat()
          format.scale = 1
          format.preferredRange = .standard
          let renderer = UIGraphicsImageRenderer(size: size, format: format)
          let jpeg = renderer.jpegData(withCompressionQuality: 1) { _ in
            image.draw(in: CGRect(origin: .zero, size: size))
          }
          promise.resolve(jpeg.base64EncodedString())
        }
      }
      // 응답이 오지 않는 사진이 다음 사진의 분석까지 막지 않게 해요.
      DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
        guard !finished else { return }
        finished = true
        manager.cancelImageRequest(request)
        promise.resolve()
      }
    }.runOnQueue(.main)
  }
}

private final class YearbookPickerDelegate: NSObject, PHPickerViewControllerDelegate {
  private let finish: ([PHPickerResult], [String: Any]) -> Void
  private var checkedAtMs: Double?

  init(finish: @escaping ([PHPickerResult], [String: Any]) -> Void) {
    self.finish = finish
  }

  // 최신 PhotosUI가 기본 선택 버튼의 탭을 알려주면 결과를 받기 전에 기록해요.
  @available(iOS 27.3, *)
  @objc(pickerDidPerformPrimaryAction:)
  func pickerDidPerformPrimaryAction(_ picker: PHPickerViewController) {
    if checkedAtMs == nil { checkedAtMs = pickerClockMs() }
  }

  func picker(_ picker: PHPickerViewController, didFinishPicking results: [PHPickerResult]) {
    let resultsAtMs = pickerClockMs()
    let timing: [String: Any] = [
      "startedAtMs": checkedAtMs ?? resultsAtMs,
      "resultsAtMs": resultsAtMs,
      "source": checkedAtMs == nil ? "results" : "check"
    ]
    picker.dismiss(animated: true) { self.finish(results, timing) }
  }
}
