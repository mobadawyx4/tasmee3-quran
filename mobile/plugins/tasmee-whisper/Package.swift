// swift-tools-version: 5.9
import PackageDescription

// whisper.cpp ships a prebuilt xcframework with each release, so this package
// stays small and SPM fetches the binary on resolve.
let whisperVersion = "v1.9.1"

let package = Package(
    name: "TasmeeWhisper",
    platforms: [.iOS(.v16)],
    products: [
        .library(name: "TasmeeWhisper", targets: ["TasmeeWhisper"])
    ],
    dependencies: [
        .package(name: "capacitor-ios", path: "../../ios/App/CapApp-SPM/symlinks/capacitor-ios")
    ],
    targets: [
        .binaryTarget(
            name: "whisper",
            url: "https://github.com/ggml-org/whisper.cpp/releases/download/\(whisperVersion)/whisper-\(whisperVersion)-xcframework.zip",
            checksum: "8c3ecbe73f48b0cb9318fc3058264f951ab336fd530e82c4ccdd2298d1311a4c"
        ),
        .target(
            name: "TasmeeWhisper",
            dependencies: [
                .product(name: "Capacitor", package: "capacitor-ios"),
                .product(name: "Cordova", package: "capacitor-ios"),
                "whisper",
            ],
            path: "ios/Sources/TasmeeWhisper"
        )
    ]
)
