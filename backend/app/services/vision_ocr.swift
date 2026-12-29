// Only the fixed operation and PDF page numbers travel in argv. Input stays in memory.
import Foundation
import CoreGraphics
import ImageIO
import Vision

enum InputError: Error { case invalid }

let maxEdge: CGFloat = 2400

func photo(_ data: Data) throws -> CGImage {
    guard let file = CGImageSourceCreateWithData(data as CFData, nil),
          let kind = CGImageSourceGetType(file) as String?,
          ["public.jpeg", "public.png", "public.heic", "public.heif"].contains(kind),
          CGImageSourceGetCount(file) == 1,
          let metadata = CGImageSourceCopyPropertiesAtIndex(file, 0, nil) as? [CFString: Any],
          let width = metadata[kCGImagePropertyPixelWidth] as? Int,
          let height = metadata[kCGImagePropertyPixelHeight] as? Int,
          width > 0, height > 0, width <= 60_000_000 / height else { throw InputError.invalid }
    let options: [CFString: Any] = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: Int(maxEdge)
    ]
    guard let image = CGImageSourceCreateThumbnailAtIndex(file, 0, options as CFDictionary)
    else { throw InputError.invalid }
    return image
}

func render(_ document: CGPDFDocument, _ number: Int) throws -> CGImage {
    guard let page = document.page(at: number) else { throw InputError.invalid }
    let box = page.getBoxRect(.cropBox)
    guard box.width.isFinite, box.height.isFinite, box.width >= 1, box.height >= 1
    else { throw InputError.invalid }
    let scale = maxEdge / max(box.width, box.height)
    let rotated = page.rotationAngle % 180 != 0
    let width = Int((rotated ? box.height : box.width) * scale)
    let height = Int((rotated ? box.width : box.height) * scale)
    guard let canvas = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
            bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
    else { throw InputError.invalid }
    let rect = CGRect(x: 0, y: 0, width: width, height: height)
    canvas.setFillColor(gray: 1, alpha: 1)
    canvas.fill(rect)
    canvas.scaleBy(x: scale, y: scale)
    let target = CGRect(x: 0, y: 0, width: CGFloat(width) / scale, height: CGFloat(height) / scale)
    canvas.concatenate(page.getDrawingTransform(.cropBox, rect: target, rotate: 0, preserveAspectRatio: true))
    canvas.drawPDFPage(page)
    guard let result = canvas.makeImage() else { throw InputError.invalid }
    return result
}

func read(_ image: CGImage) throws -> String {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["zh-Hans", "zh-Hant", "en-US"]
    // Do not substitute plausible names or terms on financial documents.
    request.usesLanguageCorrection = false
    try VNImageRequestHandler(cgImage: image).perform([request])
    // Form fields separated by a long blank often appear as distinct text boxes.
    // Rejoin boxes on the same baseline before advancing to the next line.
    let blocks = (request.results ?? []).sorted { $0.boundingBox.midY > $1.boundingBox.midY }
    var rows = [[VNRecognizedTextObservation]]()
    for block in blocks {
        let rect = block.boundingBox
        if let previous = rows.last?.first?.boundingBox,
           previous.midY - rect.midY < min(previous.height, rect.height) * 0.5 {
            rows[rows.count - 1].append(block)
        } else {
            rows.append([block])
        }
    }
    return rows.map { row in
        row.sorted { $0.boundingBox.minX < $1.boundingBox.minX }
            .compactMap { $0.topCandidates(1).first?.string }
            .joined(separator: " ")
    }.joined(separator: "\n")
}

do {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    var result = [String]()
    if CommandLine.arguments[1] == "image" {
        result.append(try read(photo(data)))
    } else {
        guard let provider = CGDataProvider(data: data as CFData),
              let document = CGPDFDocument(provider), !document.isEncrypted else {
            throw InputError.invalid
        }
        for arg in CommandLine.arguments.dropFirst(2) {
            guard let number = Int(arg) else { throw InputError.invalid }
            try autoreleasepool {
                result.append(try read(render(document, number)))
            }
        }
    }
    FileHandle.standardOutput.write(try JSONEncoder().encode(result))
} catch {
    exit(1)
}
