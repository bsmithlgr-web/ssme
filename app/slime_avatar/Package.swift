// swift-tools-version: 5.10
import Foundation
import PackageDescription

let packageDir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
let infoPlistPath = packageDir.appendingPathComponent("Sources/SSMESlime/Info.plist").path

let package = Package(
    name: "SSMESlime",
    platforms: [
        .macOS(.v14)
    ],
    products: [
        .executable(name: "SSMESlime", targets: ["SSMESlime"])
    ],
    targets: [
        .target(
            name: "MirrorDisplay",
            path: "Sources/MirrorDisplay",
            linkerSettings: [.linkedFramework("ApplicationServices")]
        ),
        .executableTarget(
            name: "SSMESlime",
            dependencies: ["MirrorDisplay"],
            path: "Sources/SSMESlime",
            exclude: ["Info.plist"],
            linkerSettings: [
                .linkedFramework("AppKit"),
                .linkedFramework("SwiftUI"),
                .linkedFramework("Speech"),
                .linkedFramework("IOBluetooth"),
                .linkedFramework("ScreenCaptureKit"),
                .linkedFramework("AVFoundation"),
                .unsafeFlags([
                    "-Xlinker", "-sectcreate",
                    "-Xlinker", "__TEXT",
                    "-Xlinker", "__info_plist",
                    "-Xlinker", infoPlistPath
                ])
            ]
        )
    ]
)
