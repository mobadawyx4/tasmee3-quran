package com.tasmee3.golden;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Capacitor bridge for the Golden Quran Tasmee Engine (v0.8.1). */
@CapacitorPlugin(name = "TasmeeGolden")
public class GoldenPlugin extends Plugin {

    private final GoldenEngine engine = new GoldenEngine();
    private final ExecutorService worker = Executors.newSingleThreadExecutor();

    @PluginMethod
    public void isReady(PluginCall call) {
        JSObject result = new JSObject();
        result.put("ready", engine.isLoaded());
        call.resolve(result);
    }

    @PluginMethod
    public void load(PluginCall call) {
        worker.execute(() -> {
            try {
                String[] info = engine.load(getContext());
                JSObject result = new JSObject();
                result.put("ready", true);
                result.put("version", info[0]);
                result.put("kernels", info[1]);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @PluginMethod
    public void checkPassage(PluginCall call) {
        String pcm = call.getString("pcm", "");
        int surah = call.getInt("surah", 1);
        int startAyah = call.getInt("startAyah", 1);
        int endAyah = call.getInt("endAyah", startAyah);
        int startWordOffset = call.getInt("startWordOffset", 0);
        worker.execute(() -> {
            try {
                String json = engine.checkPassage(getContext(), pcm, surah, startAyah, endAyah, startWordOffset);
                JSObject result = new JSObject();
                result.put("json", json);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @PluginMethod
    public void liveStart(PluginCall call) {
        String sessionId = call.getString("sessionId");
        if (sessionId == null || sessionId.isEmpty()) {
            call.reject("liveStart requires sessionId");
            return;
        }
        int surah = call.getInt("surah", 1);
        int startAyah = call.getInt("startAyah", 1);
        int endAyah = call.getInt("endAyah", startAyah);
        int startWordOffset = call.getInt("startWordOffset", 0);
        worker.execute(() -> {
            try {
                String json = engine.liveStart(getContext(), sessionId, surah, startAyah, endAyah, startWordOffset);
                JSObject result = new JSObject();
                result.put("json", json);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @PluginMethod
    public void liveFeed(PluginCall call) {
        String sessionId = call.getString("sessionId");
        String pcm = call.getString("pcm", "");
        if (sessionId == null || sessionId.isEmpty()) {
            call.reject("liveFeed requires sessionId");
            return;
        }
        worker.execute(() -> {
            try {
                String json = engine.liveFeed(sessionId, pcm);
                JSObject result = new JSObject();
                result.put("json", json);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @PluginMethod
    public void liveSkip(PluginCall call) {
        String sessionId = call.getString("sessionId");
        int ayahIndex = call.getInt("ayahIndex", 0);
        int wordIndex = call.getInt("wordIndex", 0);
        if (sessionId == null || sessionId.isEmpty()) {
            call.reject("liveSkip requires sessionId");
            return;
        }
        worker.execute(() -> {
            try {
                String json = engine.liveSkip(sessionId, ayahIndex, wordIndex);
                JSObject result = new JSObject();
                result.put("json", json);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @PluginMethod
    public void liveResync(PluginCall call) {
        String sessionId = call.getString("sessionId");
        int fromAyahIndex = call.getInt("fromAyahIndex", 0);
        int toAyahIndex = call.getInt("toAyahIndex", 0);
        String phonemes = call.getString("phonemes", "");
        if (sessionId == null || sessionId.isEmpty()) {
            call.reject("liveResync requires sessionId");
            return;
        }
        worker.execute(() -> {
            try {
                String json = engine.liveResync(sessionId, fromAyahIndex, toAyahIndex, phonemes);
                JSObject result = new JSObject();
                result.put("json", json);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @PluginMethod
    public void liveEnd(PluginCall call) {
        String sessionId = call.getString("sessionId");
        if (sessionId == null || sessionId.isEmpty()) {
            call.reject("liveEnd requires sessionId");
            return;
        }
        worker.execute(() -> {
            try {
                String json = engine.liveEnd(sessionId);
                JSObject result = new JSObject();
                result.put("json", json);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @PluginMethod
    public void liveCancel(PluginCall call) {
        String sessionId = call.getString("sessionId");
        worker.execute(() -> {
            if (sessionId != null && !sessionId.isEmpty()) {
                engine.liveCancel(sessionId);
            }
            JSObject result = new JSObject();
            result.put("cancelled", true);
            call.resolve(result);
        });
    }

    @PluginMethod
    public void matcherGrade(PluginCall call) {
        int surah = call.getInt("surah", 1);
        int ayah = call.getInt("ayah", 1);
        String phonemes = call.getString("phonemes", "");
        worker.execute(() -> {
            try {
                String json = engine.matcherGrade(getContext(), surah, ayah, phonemes);
                JSObject result = new JSObject();
                result.put("json", json);
                call.resolve(result);
            } catch (Exception error) {
                call.reject(error.getMessage(), error);
            }
        });
    }

    @PluginMethod
    public void locate(PluginCall call) {
        String phonemes = call.getString("phonemes", "");
        worker.execute(() -> {
            try {
                String json = engine.locate(getContext(), phonemes);
                JSObject result = new JSObject();
                result.put("json", json);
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
