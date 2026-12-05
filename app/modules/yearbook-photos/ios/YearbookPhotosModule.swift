import ExpoModulesCore
import Photos
import PhotosUI
import UIKit

public final class YearbookPhotosModule: Module {
  private var pickerDelegate: YearbookPickerDelegate?

  public func definition() -> ModuleDefinition {
    Name("YearbookPhotos")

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
      let delegate = YearbookPickerDelegate { [weak self] results in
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
        promise.resolve(["selectedCount": results.count, "photos": ids.compactMap { byId[$0] }] as [String: Any])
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
  private let finish: ([PHPickerResult]) -> Void

  init(finish: @escaping ([PHPickerResult]) -> Void) {
    self.finish = finish
  }

  func picker(_ picker: PHPickerViewController, didFinishPicking results: [PHPickerResult]) {
    picker.dismiss(animated: true) { self.finish(results) }
  }
}
