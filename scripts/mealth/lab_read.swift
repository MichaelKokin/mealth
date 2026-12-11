// MEALTH lab reader: the text of lab reports (PDF, photos, scans), on this Mac only.
//
// A PDF page with a text layer is read with PDFKit. A page without one (a scan) and a photo go through the
// Vision framework's text recognition, which is part of macOS: nothing is downloaded and nothing leaves the Mac.
// Words keep their places: words on one line are joined by a space, a wide gap between columns becomes four spaces,
// so the parser can tell a test's name from its value, unit and range.
//
// Usage: lab-read [--lang en|ru|es] FILE...   Prints one JSON array: [{"file", "pages": [{"text", "how"}], "error"}].
import CoreGraphics
import Foundation
import ImageIO
import PDFKit
import Vision

struct Word {
    let text: String
    let box: CGRect  // in points or pixels, origin at the bottom left
}

/// Lines from top to bottom; a gap wider than about one letter height between two words starts a new column.
func layout(_ words: [Word]) -> String {
    let sorted = words.sorted { $0.box.midY > $1.box.midY }
    var lines: [[Word]] = []
    for word in sorted {
        if let line = lines.last, let first = line.first,
           abs(first.box.midY - word.box.midY) <= max(2, min(first.box.height, word.box.height) * 0.55) {
            lines[lines.count - 1].append(word)
        } else {
            lines.append([word])
        }
    }
    return lines.map { line -> String in
        var text = ""
        var end: CGFloat? = nil
        let height = line.map { $0.box.height }.max() ?? 0
        for word in line.sorted(by: { $0.box.minX < $1.box.minX }) {
            if let end = end {
                text += word.box.minX - end > height * 0.9 ? "    " : " "
            }
            text += word.text
            end = word.box.maxX
        }
        return text
    }.joined(separator: "\n")
}

/// The words of a PDF page's text layer, from the position of every character. Glyph boxes can be flat (an «x» may
/// have no height), so a flat box borrows the word's height and an empty one adds its letter without moving the box.
func pdfWords(_ page: PDFPage) -> [Word] {
    var words: [Word] = []
    var current = ""
    var box = CGRect.null
    func flush() {
        if !current.isEmpty && !box.isNull { words.append(Word(text: current, box: box)) }
        current = ""
        box = .null
    }
    var previous = CGRect.null
    // The letter and its box come from one selection: page.string and characterBounds(at:) can disagree on the index.
    for index in 0..<page.numberOfCharacters {
        guard let one = page.selection(for: NSRange(location: index, length: 1)), let character = one.string else { continue }
        if character.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            flush()
            continue
        }
        var bounds = one.bounds(for: page)
        // At a line's end PDFKit's own line break selects the last letter again, with the same box: skip it.
        if bounds == previous { continue }
        previous = bounds
        if bounds.width <= 0 && bounds.height <= 0 {
            if !current.isEmpty { current += character }
            continue
        }
        if bounds.height < 1 {
            bounds = CGRect(x: bounds.minX, y: box.isNull ? bounds.minY : box.minY, width: bounds.width, height: box.isNull ? 6 : box.height)
        }
        if !box.isNull {
            let sameLine = abs(bounds.midY - box.midY) <= max(bounds.height, box.height, 4) * 0.6
            let close = bounds.minX - box.maxX <= max(bounds.height, box.height) * 0.3 && bounds.minX >= box.minX
            if !(sameLine && close) { flush() }
        }
        current += character
        box = box.union(bounds)
    }
    flush()
    return words
}

/// The accurate recognizer first; on some Macs its model cannot run (an error from the neural engine), and then the
/// fast one, which is still local, reads the page.
func recognize(_ image: CGImage, languages: [String]) throws -> [Word] {
    let request = VNRecognizeTextRequest()
    request.usesLanguageCorrection = false
    if let supported = try? request.supportedRecognitionLanguages() {
        request.recognitionLanguages = languages.filter { supported.contains($0) }
    }
    do {
        request.recognitionLevel = .accurate
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
    } catch {
        request.recognitionLevel = .fast
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
    }
    let width = CGFloat(image.width), height = CGFloat(image.height)
    return (request.results ?? []).flatMap { observation -> [Word] in
        guard let best = observation.topCandidates(1).first, best.confidence >= 0.3 else { return [] }
        let string = best.string
        var found: [Word] = []
        var start: String.Index? = nil
        func add(_ range: Range<String.Index>) {
            guard let box = try? best.boundingBox(for: range)?.boundingBox else { return }
            found.append(Word(text: String(string[range]),
                              box: CGRect(x: box.minX * width, y: box.minY * height, width: box.width * width, height: box.height * height)))
        }
        for index in string.indices {
            if string[index].isWhitespace {
                if let begin = start { add(begin..<index) }
                start = nil
            } else if start == nil {
                start = index
            }
        }
        if let begin = start { add(begin..<string.endIndex) }
        return found
    }
}

/// A PDF page drawn as an image at 200 dpi, white behind, for text recognition.
func render(_ page: PDFPage) -> CGImage? {
    let bounds = page.bounds(for: .mediaBox)
    let scale: CGFloat = 200.0 / 72.0
    let width = Int(bounds.width * scale), height = Int(bounds.height * scale)
    guard width > 0, height > 0, width * height < 120_000_000,
          let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
    else { return nil }
    context.setFillColor(CGColor(gray: 1, alpha: 1))
    context.fill(CGRect(x: 0, y: 0, width: width, height: height))
    context.scaleBy(x: scale, y: scale)
    page.draw(with: .mediaBox, to: context)
    return context.makeImage()
}

/// A photo with its camera orientation applied (HEIC, JPEG, PNG, TIFF…).
func photo(_ url: URL) -> CGImage? {
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else { return nil }
    let options: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true,
                                    kCGImageSourceCreateThumbnailWithTransform: true,
                                    kCGImageSourceThumbnailMaxPixelSize: 4096]
    guard let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else { return nil }
    return flat(image)
}

/// A transparent background reads as black to the recognizer: the picture goes onto white first.
func flat(_ image: CGImage) -> CGImage? {
    guard let context = CGContext(data: nil, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
    else { return nil }
    let rect = CGRect(x: 0, y: 0, width: image.width, height: image.height)
    context.setFillColor(CGColor(gray: 1, alpha: 1))
    context.fill(rect)
    context.draw(image, in: rect)
    return context.makeImage()
}

func read(_ path: String, languages: [String]) -> [String: Any] {
    let url = URL(fileURLWithPath: path)
    var pages: [[String: Any]] = []
    do {
        if url.pathExtension.lowercased() == "pdf" {
            guard let document = PDFDocument(url: url) else { return ["file": path, "pages": [], "error": "unreadable"] }
            if document.isLocked { return ["file": path, "pages": [], "error": "locked"] }
            for index in 0..<min(document.pageCount, 40) {
                guard let page = document.page(at: index) else { continue }
                let text = layout(pdfWords(page))
                if text.trimmingCharacters(in: .whitespacesAndNewlines).count >= 40 {
                    pages.append(["text": text, "how": "text"])
                } else if let image = render(page) {
                    pages.append(["text": layout(try recognize(image, languages: languages)), "how": "ocr"])
                }
            }
        } else {
            guard let image = photo(url) else { return ["file": path, "pages": [], "error": "unreadable"] }
            pages.append(["text": layout(try recognize(image, languages: languages)), "how": "ocr"])
        }
    } catch {
        return ["file": path, "pages": pages, "error": "ocr"]
    }
    return ["file": path, "pages": pages, "error": NSNull()]
}

var arguments = Array(CommandLine.arguments.dropFirst())
var languages = ["en-US", "ru-RU", "es-ES"]
if arguments.count >= 2 && arguments[0] == "--lang" {
    let first = ["en": "en-US", "ru": "ru-RU", "es": "es-ES"][arguments[1]] ?? "en-US"
    languages = [first] + languages.filter { $0 != first }
    arguments.removeFirst(2)
}
let output = arguments.map { read($0, languages: languages) }
let data = try JSONSerialization.data(withJSONObject: output, options: [])
FileHandle.standardOutput.write(data)
