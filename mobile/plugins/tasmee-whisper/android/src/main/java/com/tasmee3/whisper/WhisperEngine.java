package com.tasmee3.whisper;

import android.content.Context;
import android.content.res.AssetManager;
import android.util.Base64;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

/**
 * Owns the whisper.cpp context and decodes one PCM chunk at a time.
 */
final class WhisperEngine {

    private static final String TAG = "tasmee-whisper";

    /** Models live in the web assets, so `npx cap sync` carries them into the APK. */
    private static final String[] SEARCH_PATHS = {"public/models", "models", ""};

    private long context;
    private String loadedModel = "";

    boolean isLoaded() {
        return context != 0;
    }

    /**
     * Loads the named model (without `.bin`), or the only bundled .bin when no name is given.
     */
    synchronized String load(Context androidContext, String name) throws IOException {
        if (context != 0) {
            return loadedModel;
        }
        String assetPath = findAsset(androidContext.getAssets(), name);
        File model = copyToFiles(androidContext, assetPath);

        long ptr = WhisperNative.nativeInit(model.getAbsolutePath());
        if (ptr == 0) {
            throw new IOException("whisper.cpp could not load " + model.getName());
        }
        context = ptr;
        loadedModel = stripExtension(model.getName());
        Log.i(TAG, "loaded model " + loadedModel);
        return loadedModel;
    }

    /**
     * Decodes base64 16 kHz mono PCM16 little-endian audio into the binary token
     * stream expected by the web app, returned as base64.
     */
    synchronized String decodePcm(Context androidContext, String pcmBase64, String modelName)
            throws IOException {
        load(androidContext, modelName);

        byte[] raw;
        try {
            raw = Base64.decode(pcmBase64 == null ? "" : pcmBase64, Base64.DEFAULT);
        } catch (IllegalArgumentException error) {
            throw new IOException("Invalid PCM payload", error);
        }
        final int count = raw.length / 2;
        if (count <= 0) {
            return "";
        }
        float[] samples = new float[count];
        for (int i = 0; i < count; i++) {
            int lo = raw[2 * i] & 0xff;
            int hi = raw[2 * i + 1] & 0xff;
            short value = (short) ((hi << 8) | lo);
            samples[i] = value / 32768.0f;
        }

        int threads = CpuConfig.decodeThreads();
        long began = System.currentTimeMillis();
        byte[] blob = WhisperNative.nativeDecodeTokens(context, samples, threads);
        if (blob == null) {
            throw new IOException("Transcription failed.");
        }
        double duration = count / 16000.0;
        long elapsed = System.currentTimeMillis() - began;
        Log.i(TAG, String.format("decoded %.2f s in %d ms (rtf %.2f) on %d threads",
                duration, elapsed, elapsed / 1000.0 / Math.max(0.001, duration), threads));
        return Base64.encodeToString(blob, Base64.NO_WRAP);
    }

    synchronized void release() {
        if (context != 0) {
            WhisperNative.nativeFree(context);
            context = 0;
            loadedModel = "";
        }
    }

    private static String findAsset(AssetManager assets, String name) throws IOException {
        for (String directory : SEARCH_PATHS) {
            String[] entries;
            try {
                entries = assets.list(directory);
            } catch (IOException ignored) {
                continue;
            }
            if (entries == null) {
                continue;
            }
            for (String entry : entries) {
                if (!entry.endsWith(".bin")) {
                    continue;
                }
                if (name == null || entry.equals(name + ".bin")) {
                    return directory.isEmpty() ? entry : directory + "/" + entry;
                }
            }
        }
        throw new IOException((name == null ? "a ggml model" : name + ".bin")
                + " is not in the app assets. Put it under public/models and re-run `npx cap sync`.");
    }

    /**
     * whisper.cpp opens the model by path, and assets have none, so the
     * checkpoint is copied to the app's files directory once.
     */
    private static File copyToFiles(Context androidContext, String assetPath) throws IOException {
        String fileName = assetPath.substring(assetPath.lastIndexOf('/') + 1);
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
            byte[] buffer = new byte[1 << 16];
            int read;
            while ((read = in.read(buffer)) > 0) {
                out.write(buffer, 0, read);
            }
        }
        if (target.exists() && !target.delete()) {
            throw new IOException("Could not replace " + target.getAbsolutePath());
        }
        if (!temp.renameTo(target)) {
            throw new IOException("Could not move model into place: " + target.getAbsolutePath());
        }
        return target;
    }

    private static String stripExtension(String fileName) {
        int dot = fileName.lastIndexOf('.');
        return dot < 0 ? fileName : fileName.substring(0, dot);
    }
}
