import Darwin
import Foundation
import whisper

/// Thin wrapper over whisper.cpp: owns the context and decodes one PCM chunk at a time.
final class WhisperEngine {
    enum Failure: Error, LocalizedError {
        case modelMissing(String)
        case modelLoadFailed(String)
        case decodeFailed

        var errorDescription: String? {
            switch self {
            case .modelMissing(let name):
                return "\(name) is not in the app bundle. Re-run `npx cap sync` and rebuild."
            case .modelLoadFailed(let name):
                return "whisper.cpp could not load \(name)."
            case .decodeFailed:
                return "Transcription failed."
            }
        }
    }

    /// Models live in the web assets, so `npx cap sync` carries them into the bundle.
    private static let searchPaths = ["public/models", "models", ""]

    private var context: OpaquePointer?
    private let lock = NSLock()
    private(set) var loadedModel = ""

    var isLoaded: Bool {
        lock.lock()
        defer { lock.unlock() }
        return context != nil
    }

    /// Named model if given, otherwise the only .bin that was bundled.
    static func modelURL(named name: String?) throws -> URL {
        for directory in searchPaths {
            let subdirectory = directory.isEmpty ? nil : directory
            if let name,
               let url = Bundle.main.url(forResource: name, withExtension: "bin",
                                         subdirectory: subdirectory) {
                return url
            }
            if name == nil,
               let found = Bundle.main.urls(forResourcesWithExtension: "bin",
                                            subdirectory: subdirectory)?.first {
                return found
            }
        }
        throw Failure.modelMissing(name.map { "\($0).bin" } ?? "a ggml model")
    }

    func load(named name: String? = nil) throws -> String {
        lock.lock()
        defer { lock.unlock() }
        if context != nil { return loadedModel }
        let url = try Self.modelURL(named: name)

        var params = whisper_context_default_params()
        #if targetEnvironment(simulator)
        // Metal is emulated on the simulator and can crash in ggml's residency setup.
        params.use_gpu = false
        #else
        params.use_gpu = true
        #endif
        params.flash_attn = true

        guard let ctx = whisper_init_from_file_with_params(url.path, params) else {
            throw Failure.modelLoadFailed(url.lastPathComponent)
        }
        context = ctx
        loadedModel = url.deletingPathExtension().lastPathComponent
        return loadedModel
    }

    /// Decode float samples with the exact blind greedy parameters used by the
    /// desktop/server path, returning the raw token stream:
    /// repeated [float32 prob LE][uint32 byte-length LE][raw token bytes].
    private func decodeSamples(_ samples: [Float]) throws -> Data {
        guard let context else { throw Failure.decodeFailed }

        var params = whisper_full_default_params(WHISPER_SAMPLING_GREEDY)
        params.n_threads = Int32(max(1, min(4, ProcessInfo.processInfo.activeProcessorCount)))
        params.translate = false
        params.no_context = true
        params.no_timestamps = true
        params.single_segment = false
        params.print_special = false
        params.print_progress = false
        params.print_realtime = false
        params.print_timestamps = false
        params.suppress_blank = true
        params.suppress_nst = true
        params.temperature = 0.0
        params.audio_ctx = 1024

        let language = "ar"
        let initialPrompt = ""
        return try language.withCString { langPtr in
            try initialPrompt.withCString { promptPtr in
                params.language = langPtr
                params.initial_prompt = promptPtr
                guard whisper_full(context, params, samples, Int32(samples.count)) == 0 else {
                    throw Failure.decodeFailed
                }

                let eot = whisper_token_eot(context)
                let segments = whisper_full_n_segments(context)
                var out = Data()
                if segments > 0 {
                    for seg in 0..<segments {
                        let nTokens = whisper_full_n_tokens(context, seg)
                        if nTokens <= 0 { continue }
                        for t in 0..<nTokens {
                            let id = whisper_full_get_token_id(context, seg, t)
                            if id >= eot { continue }
                            guard let cstr = whisper_token_to_str(context, id) else { continue }
                            // Raw bytes: token pieces are byte-level BPE and may not be valid UTF-8.
                            let length = strlen(cstr)
                            if length == 0 { continue }
                            let prob = whisper_full_get_token_p(context, seg, t)
                            var probLE = prob.bitPattern.littleEndian
                            withUnsafeBytes(of: &probLE) { out.append(contentsOf: $0) }
                            var lenLE = UInt32(length).littleEndian
                            withUnsafeBytes(of: &lenLE) { out.append(contentsOf: $0) }
                            out.append(Data(bytes: cstr, count: length))
                        }
                    }
                }
                return out
            }
        }
    }

    /// Decodes base64 16 kHz mono PCM16 little-endian audio and returns the
    /// token stream as base64.
    func decodePcm(_ pcmBase64: String, modelName: String? = nil) throws -> String {
        _ = try load(named: modelName)
        guard let raw = Data(base64Encoded: pcmBase64, options: [.ignoreUnknownCharacters]) else {
            throw Failure.decodeFailed
        }
        let count = raw.count / 2
        if count == 0 { return "" }

        var samples = [Float](repeating: 0, count: count)
        raw.withUnsafeBytes { (buffer: UnsafeRawBufferPointer) in
            let bytes = buffer.bindMemory(to: UInt8.self)
            for i in 0..<count {
                let lo = UInt16(bytes[2 * i])
                let hi = UInt16(bytes[2 * i + 1])
                let value = Int16(bitPattern: (hi << 8) | lo)
                samples[i] = Float(value) / 32768.0
            }
        }

        lock.lock()
        defer { lock.unlock() }
        guard context != nil else { throw Failure.decodeFailed }
        let blob = try decodeSamples(samples)
        return blob.base64EncodedString()
    }

    deinit {
        if let context {
            whisper_free(context)
        }
    }
}
