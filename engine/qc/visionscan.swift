// visionscan (engine/qc): Apple Vision on many image files in ONE process, in parallel.
// It finds the text lines (OCR), the faces and the upper bodies on each image.
// It gives the boxes in pixels, the faces and the bodies, and runs the images in parallel.
// Licence: Apple Vision is part of macOS (system framework, no extra licence; commercial use allowed on a Mac).
//
// Build:  swiftc -O -o visionscan visionscan.swift      (engine/ocr/visionscan.py builds it on a Mac when the binary is missing)
// Usage:  visionscan [--fast] [--no-text] [--no-faces] [--jobs N] (--list PATHS.txt | IMAGE ...)
// Output: one JSON line per image, in the input order:
//   {"file": ..., "w": W, "h": H,
//    "text":  [{"s": "words", "conf": 0.98, "box": [x0, y0, x1, y1]}, ...],     pixels, origin top-left
//    "faces": [{"box": [x0, y0, x1, y1], "conf": 0.9, "yaw": 0.0, "roll": 0.0}, ...],
//    "bodies": [{"box": [x0, y0, x1, y1], "conf": 0.8}, ...]}
import AppKit
import Foundation
import Vision

var args = Array(CommandLine.arguments.dropFirst())
var fast = false, doText = true, doFaces = true, jobs = max(1, ProcessInfo.processInfo.activeProcessorCount - 2)
var files: [String] = []
var i = 0
while i < args.count {
    let a = args[i]
    switch a {
    case "--fast": fast = true
    case "--no-text": doText = false
    case "--no-faces": doFaces = false
    case "--jobs": i += 1; jobs = Int(args[i]) ?? jobs
    case "--list":
        i += 1
        let s = (try? String(contentsOfFile: args[i], encoding: .utf8)) ?? ""
        files += s.split(separator: "\n").map { String($0) }.filter { !$0.isEmpty }
    default: files.append(a)
    }
    i += 1
}

func px(_ r: CGRect, _ w: Int, _ h: Int) -> [Int] {
    // Vision boxes are normalised with the origin at the bottom-left
    let x0 = r.minX * CGFloat(w), x1 = r.maxX * CGFloat(w)
    let y0 = (1 - r.maxY) * CGFloat(h), y1 = (1 - r.minY) * CGFloat(h)
    return [Int(x0.rounded()), Int(y0.rounded()), Int(x1.rounded()), Int(y1.rounded())]
}

func scan(_ path: String) -> String {
    var out: [String: Any] = ["file": path]
    guard let img = NSImage(contentsOfFile: path),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        out["error"] = "cannot read image"
        return String(data: try! JSONSerialization.data(withJSONObject: out), encoding: .utf8)!
    }
    let w = cg.width, h = cg.height
    out["w"] = w; out["h"] = h
    var reqs: [VNRequest] = []
    let tr = VNRecognizeTextRequest()
    tr.recognitionLevel = fast ? .fast : .accurate
    tr.usesLanguageCorrection = true
    tr.minimumTextHeight = 0.008
    let fr = VNDetectFaceRectanglesRequest()
    let hr = VNDetectHumanRectanglesRequest()
    hr.upperBodyOnly = true
    if doText { reqs.append(tr) }
    if doFaces { reqs.append(fr); reqs.append(hr) }
    try? VNImageRequestHandler(cgImage: cg, options: [:]).perform(reqs)
    var text: [[String: Any]] = []
    for o in (tr.results ?? []) {
        if let c = o.topCandidates(1).first {
            text.append(["s": c.string, "conf": Double(c.confidence), "box": px(o.boundingBox, w, h)])
        }
    }
    var faces: [[String: Any]] = []
    for f in (fr.results ?? []) {
        faces.append(["box": px(f.boundingBox, w, h), "conf": Double(f.confidence),
                      "yaw": f.yaw?.doubleValue ?? 0, "roll": f.roll?.doubleValue ?? 0])
    }
    var bodies: [[String: Any]] = []
    for b in (hr.results ?? []) {
        bodies.append(["box": px(b.boundingBox, w, h), "conf": Double(b.confidence)])
    }
    out["text"] = text; out["faces"] = faces; out["bodies"] = bodies
    return String(data: try! JSONSerialization.data(withJSONObject: out), encoding: .utf8)!
}

var results = [String](repeating: "", count: files.count)
let lock = NSLock()
let q = OperationQueue()
q.maxConcurrentOperationCount = jobs
for (k, f) in files.enumerated() {
    q.addOperation {
        let r = autoreleasepool { scan(f) }
        lock.lock(); results[k] = r; lock.unlock()
    }
}
q.waitUntilAllOperationsAreFinished()
for r in results { print(r) }
