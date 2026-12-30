package com.tasmee3.whisper;

/** Declarations for whisper_jni.cpp. Package-private: nothing outside the plugin touches these. */
final class WhisperNative {

    static {
        System.loadLibrary("capacitor_whisper");
    }

    private WhisperNative() {}

    /** @return the whisper context pointer, or 0 when the model could not be loaded. */
    static native long nativeInit(String modelPath);

    static native void nativeFree(long ptr);

    /**
     * @return the binary token stream, or null when whisper.cpp failed.
     * Format: repeated [float32 prob LE][uint32 len LE][raw token bytes].
     */
    static native byte[] nativeDecodeTokens(long ptr, float[] audio, int threads);
}
