package com.tasmee3.golden;

import android.content.Context;
import android.content.res.AssetManager;
import android.util.Base64;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.HashMap;
import java.util.Map;

/**
 * Owns the native Golden Tasmee Engine context (model.tsm + word_spans.json) and active live sessions.
 */
final class GoldenEngine {

    private static final String TAG = "tasmee-golden";
    private static final String[] SEARCH_PATHS = {"public/models", "models", ""};
    private static final String MODEL_FILE = "model.tsm";
    private static final String SPANS_FILE = "word_spans.json";

    private long ctxHandle = 0;
    private final Map<String, Long> liveSessions = new HashMap<>();

    synchronized boolean isLoaded() {
        return ctxHandle != 0;
    }

    synchronized String[] load(Context androidContext) throws IOException {
        if (ctxHandle != 0) {
            return new String[]{GoldenNative.nativeVersion(), GoldenNative.nativeKernels()};
        }
        String modelAsset = findAsset(androidContext.getAssets(), MODEL_FILE);
        String spansAsset = findAsset(androidContext.getAssets(), SPANS_FILE);
        File modelFile = copyToFiles(androidContext, modelAsset, MODEL_FILE);
        byte[] spansBytes = readAssetBytes(androidContext.getAssets(), spansAsset);

        long t0 = System.currentTimeMillis();
        long handle = GoldenNative.nativeLoad(modelFile.getAbsolutePath(), spansBytes);
        if (handle == 0) {
            throw new IOException("Golden Tasmee Engine failed to load " + MODEL_FILE);
        }
        ctxHandle = handle;
        String ver = GoldenNative.nativeVersion();
        String kernels = GoldenNative.nativeKernels();
        Log.i(TAG, "loaded Golden v" + ver + " (" + kernels + ") in " + (System.currentTimeMillis() - t0) + " ms");
        return new String[]{ver, kernels};
    }

    synchronized String checkPassage(
            Context androidContext,
            String pcmBase64,
            int surah,
            int startAyah,
            int endAyah,
            int startWordOffset
    ) throws IOException {
        load(androidContext);
        float[] samples = decodePcm16Base64(pcmBase64);
        long t0 = System.currentTimeMillis();
        String json = GoldenNative.nativeCheckPassage(
                ctxHandle, samples, surah, startAyah, endAyah, startWordOffset
        );
        if (json == null) {
            throw new IOException("Golden checkPassage failed for " + surah + ":" + startAyah + "-" + endAyah);
        }
        Log.i(TAG, String.format("checkPassage %d:%d-%d (%.2fs) in %d ms",
                surah, startAyah, endAyah, samples.length / 16000.0, System.currentTimeMillis() - t0));
        return json;
    }

    synchronized String liveStart(
            Context androidContext,
            String sessionId,
            int surah,
            int startAyah,
            int endAyah,
            int startWordOffset
    ) throws IOException {
        load(androidContext);
        Long existing = liveSessions.remove(sessionId);
        if (existing != null && existing != 0) {
            GoldenNative.nativeLiveCancel(existing);
        }
        long handle = GoldenNative.nativeLiveStart(ctxHandle, surah, startAyah, endAyah, startWordOffset);
        if (handle == 0) {
            throw new IOException("Golden liveStart failed for " + surah + ":" + startAyah + "-" + endAyah);
        }
        liveSessions.put(sessionId, handle);
        String json = GoldenNative.nativeLiveSnapshot(handle);
        return json != null ? json : "{}";
    }

    synchronized String liveFeed(String sessionId, String pcmBase64) throws IOException {
        Long handle = liveSessions.get(sessionId);
        if (handle == null || handle == 0) {
            throw new IOException("Live session not found: " + sessionId);
        }
        float[] samples = decodePcm16Base64(pcmBase64);
        String json = GoldenNative.nativeLiveFeed(handle, samples);
        if (json == null) {
            throw new IOException("Golden liveFeed failed.");
        }
        return json;
    }

    synchronized String liveSkip(String sessionId, int ayahIndex, int wordIndex) throws IOException {
        Long handle = liveSessions.get(sessionId);
        if (handle == null || handle == 0) {
            throw new IOException("Live session not found: " + sessionId);
        }
        String json = GoldenNative.nativeLiveSkip(handle, ayahIndex, wordIndex);
        return json != null ? json : "{}";
    }

    synchronized String liveResync(String sessionId, int fromAyahIdx, int toAyahIdx, String phonemes) throws IOException {
        Long handle = liveSessions.get(sessionId);
        if (handle == null || handle == 0) {
            throw new IOException("Live session not found: " + sessionId);
        }
        String json = GoldenNative.nativeLiveResync(handle, fromAyahIdx, toAyahIdx, phonemes == null ? "" : phonemes);
        return json != null ? json : "{}";
    }

    synchronized String liveEnd(String sessionId) throws IOException {
        Long handle = liveSessions.remove(sessionId);
        if (handle == null || handle == 0) {
            throw new IOException("Live session not found: " + sessionId);
        }
        String json = GoldenNative.nativeLiveEnd(handle);
        return json != null ? json : "{}";
    }

    synchronized void liveCancel(String sessionId) {
        Long handle = liveSessions.remove(sessionId);
        if (handle != null && handle != 0) {
            GoldenNative.nativeLiveCancel(handle);
        }
    }

    synchronized String matcherGrade(Context androidContext, int surah, int ayah, String phonemes) throws IOException {
        load(androidContext);
        String json = GoldenNative.nativeMatcherGrade(ctxHandle, surah, ayah, phonemes == null ? "" : phonemes);
        return json != null ? json : "null";
    }

    synchronized String locate(Context androidContext, String phonemes) throws IOException {
        load(androidContext);
        String json = GoldenNative.nativeLocate(ctxHandle, phonemes == null ? "" : phonemes);
        return json != null ? json : "null";
    }

    synchronized void release() {
        for (Long handle : liveSessions.values()) {
            if (handle != null && handle != 0) {
                GoldenNative.nativeLiveCancel(handle);
            }
        }
        liveSessions.clear();
        if (ctxHandle != 0) {
            GoldenNative.nativeFree(ctxHandle);
            ctxHandle = 0;
        }
    }

    private static float[] decodePcm16Base64(String pcmBase64) throws IOException {
        if (pcmBase64 == null || pcmBase64.isEmpty()) {
            return new float[0];
        }
        byte[] raw;
        try {
            raw = Base64.decode(pcmBase64, Base64.DEFAULT);
        } catch (IllegalArgumentException error) {
            throw new IOException("Invalid base64 PCM payload", error);
        }
        int count = raw.length / 2;
        float[] samples = new float[count];
        for (int i = 0; i < count; i++) {
            int lo = raw[2 * i] & 0xff;
            int hi = raw[2 * i + 1] & 0xff;
            short val = (short) ((hi << 8) | lo);
            samples[i] = val / 32768.0f;
        }
        return preprocessPcm(samples, 1.0f);
    }

    /**
     * 90 Hz high-pass filter + per-device mic gain + gentle RMS boost + tanh soft-clip.
     */
    public static float[] preprocessPcm(float[] samples, float micGain) {
        if (samples == null || samples.length == 0) return samples;
        int n = samples.length;
        // 1. First-order 90 Hz high-pass filter at 16 kHz (alpha = rc / (rc + dt) ~= 0.9659)
        float alpha = 0.9659f;
        float prevX = samples[0];
        float prevY = 0.0f;
        samples[0] = 0.0f;
        for (int i = 1; i < n; i++) {
            float curX = samples[i];
            float curY = alpha * (prevY + curX - prevX);
            samples[i] = curY;
            prevX = curX;
            prevY = curY;
        }

        // 2. Apply calibrated micGain + gentle RMS lift for quiet mics
        float gain = Math.max(0.25f, Math.min(6.0f, micGain));
        double sumSq = 0.0;
        for (int i = 0; i < n; i++) {
            samples[i] *= gain;
            sumSq += samples[i] * samples[i];
        }
        double rms = Math.sqrt(sumSq / n);
        if (rms > 0.003 && rms < 0.05) {
            float extra = (float) Math.min(2.5, 0.10 / rms);
            for (int i = 0; i < n; i++) {
                samples[i] *= extra;
            }
        }

        // 3. Safe tanh soft-clipping
        float peak = 0.0f;
        for (int i = 0; i < n; i++) {
            float a = Math.abs(samples[i]);
            if (a > peak) peak = a;
        }
        if (peak > 0.85f) {
            for (int i = 0; i < n; i++) {
                samples[i] = (float) (0.95 * Math.tanh(samples[i] / 0.95));
            }
        }
        return samples;
    }

    private static String findAsset(AssetManager assets, String fileName) throws IOException {
        for (String dir : SEARCH_PATHS) {
            String[] entries;
            try {
                entries = assets.list(dir);
            } catch (IOException ignored) {
                continue;
            }
            if (entries == null) continue;
            for (String entry : entries) {
                if (entry.equals(fileName)) {
                    return dir.isEmpty() ? entry : dir + "/" + entry;
                }
            }
        }
        throw new IOException(fileName + " not found in APK assets under public/models.");
    }

    private static byte[] readAssetBytes(AssetManager assets, String assetPath) throws IOException {
        try (InputStream in = assets.open(assetPath);
             ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buf = new byte[1 << 16];
            int r;
            while ((r = in.read(buf)) > 0) {
                out.write(buf, 0, r);
            }
            return out.toByteArray();
        }
    }

    private static File copyToFiles(Context androidContext, String assetPath, String fileName) throws IOException {
        File target = new File(androidContext.getFilesDir(), fileName);
        AssetManager assets = androidContext.getAssets();
        long assetSize;
        try (InputStream probe = assets.open(assetPath)) {
            assetSize = probe.available();
        }
        if (target.exists() && target.length() == assetSize && assetSize > 0) {
            return target;
        }
        File temp = new File(androidContext.getFilesDir(), fileName + ".part");
        try (InputStream in = assets.open(assetPath);
             OutputStream out = new FileOutputStream(temp)) {
            byte[] buf = new byte[1 << 16];
            int r;
            while ((r = in.read(buf)) > 0) {
                out.write(buf, 0, r);
            }
        }
        if (target.exists() && !target.delete()) {
            throw new IOException("Could not replace " + target.getAbsolutePath());
        }
        if (!temp.renameTo(target)) {
            throw new IOException("Could not move " + fileName + " into place");
        }
        return target;
    }
}
