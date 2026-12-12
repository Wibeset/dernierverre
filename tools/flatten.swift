// flatten <in.png> <out.png> <size>: resizes and writes an opaque PNG (no alpha), as the App Store wants.
import AppKit
import UniformTypeIdentifiers
let a = CommandLine.arguments, n = Int(a[3])!
let src = NSImage(contentsOf: URL(fileURLWithPath: a[1]))!.cgImage(forProposedRect: nil, context: nil, hints: nil)!
let ctx = CGContext(data: nil, width: n, height: n, bitsPerComponent: 8, bytesPerRow: 0,
                    space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
ctx.interpolationQuality = .high
ctx.draw(src, in: CGRect(x: 0, y: 0, width: n, height: n))
let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: a[2]) as CFURL, UTType.png.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(dest, ctx.makeImage()!, nil)
guard CGImageDestinationFinalize(dest) else { exit(1) }
