package com.tasmee3.golden;

/** JNI declarations backed by libtasmee_golden.so (pure C11 Golden Quran Tasmee Engine v0.8.1). */
final class GoldenNative {

    static {
        System.loadLibrary("tasmee_golden");
    }

    private GoldenNative() {}

    static native String nativeVersion();
    static native String nativeKernels();

    static native long nativeLoad(String modelPath, byte[] spansJson);
    static native void nativeFree(long ctxHandle);

    static native String nativeCheckPassage(
            long ctxHandle,
            float[] pcm,
            int surah,
            int startAyah,
            int endAyah,
            int startWordOffset
    );

    static native long nativeLiveStart(
            long ctxHandle,
            int surah,
            int startAyah,
            int endAyah,
            int startWordOffset
    );

    static native String nativeLiveSnapshot(long liveHandle);
    static native String nativeLiveFeed(long liveHandle, float[] pcm);
    static native String nativeLiveSkip(long liveHandle, int ayahIdx, int wordIdx);
    static native String nativeLiveResync(long liveHandle, int fromAyahIdx, int toAyahIdx, String phonemes);
    static native String nativeLiveEnd(long liveHandle);
    static native void nativeLiveCancel(long liveHandle);

    static native String nativeMatcherGrade(long ctxHandle, int surah, int ayah, String phonemes);
    static native String nativeLocate(long ctxHandle, String phonemes);
}
