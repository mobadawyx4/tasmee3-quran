import Capacitor
import Foundation

@objc(TasmeeWhisperPlugin)
public class TasmeeWhisperPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "TasmeeWhisperPlugin"
    public let jsName = "TasmeeWhisper"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "isReady", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "load", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "decodePcm", returnType: CAPPluginReturnPromise),
    ]

    private let engine = WhisperEngine()

    @objc func isReady(_ call: CAPPluginCall) {
        call.resolve(["ready": engine.isLoaded])
    }

    @objc func load(_ call: CAPPluginCall) {
        let name = call.getString("model")
        DispatchQueue.global(qos: .userInitiated).async { [engine] in
            do {
                let model = try engine.load(named: name)
                call.resolve(["ready": true, "model": model])
            } catch {
                call.reject(error.localizedDescription)
            }
        }
    }

    @objc func decodePcm(_ call: CAPPluginCall) {
        guard let pcm = call.getString("pcm") else {
            call.reject("decodePcm needs a base64 PCM payload")
            return
        }
        let model = call.getString("model")
        DispatchQueue.global(qos: .userInitiated).async { [engine] in
            do {
                let tokens = try engine.decodePcm(pcm, modelName: model)
                call.resolve(["tokens": tokens])
            } catch {
                call.reject(error.localizedDescription)
            }
        }
    }
}
