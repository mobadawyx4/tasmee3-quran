package com.tasmee3.whisper;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Capacitor bridge, mirroring ios/Sources/TasmeeWhisper/WhisperPlugin.swift. */
@CapacitorPlugin(name = "TasmeeWhisper")
public class WhisperPlugin extends Plugin {

    private final WhisperEngine engine = new WhisperEngine();
    /** Single thread: decoding is serial, as it is on iOS. */
    private final ExecutorService worker = Executors.newSingleThreadExecutor();

    @PluginMethod
    public void isReady(PluginCall call) {
        JSObject result = new JSObject();
        result.put("ready", engine.isLoaded());
        call.resolve(result);
    }

    @PluginMethod
    public void load(PluginCall call) {
        String name = call.getString("model");
        worker.execute(() -> {
            try {
                String model = engine.load(getContext(), name);
                JSObject result = new JSObject();
                result.put("ready", true);
                result.put("model", model);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @PluginMethod
    public void decodePcm(PluginCall call) {
        String pcm = call.getString("pcm");
        if (pcm == null) {
            call.reject("decodePcm needs a base64 PCM payload");
            return;
        }
        String model = call.getString("model");
        worker.execute(() -> {
            try {
                String tokens = engine.decodePcm(getContext(), pcm, model);
                JSObject result = new JSObject();
                result.put("tokens", tokens);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @Override
    protected void handleOnDestroy() {
        worker.shutdownNow();
        engine.release();
    }
}
