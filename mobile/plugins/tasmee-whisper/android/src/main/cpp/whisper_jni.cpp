// JNI wrapper over whisper.cpp for Same3 (سمع) / Tasmee3.

#include <jni.h>
#include <android/log.h>

#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

#include "whisper.h"

#define LOG_TAG "tasmee-whisper"
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

extern "C" {

JNIEXPORT jlong JNICALL
Java_com_tasmee3_whisper_WhisperNative_nativeInit(JNIEnv *env, jclass, jstring modelPath) {
    const char *path = env->GetStringUTFChars(modelPath, nullptr);
    if (path == nullptr) {
        return 0;
    }

    whisper_context_params params = whisper_context_default_params();
    params.use_gpu = true;
    params.flash_attn = true;

    whisper_context *ctx = whisper_init_from_file_with_params(path, params);
    if (ctx == nullptr) {
        LOGE("whisper_init_from_file_with_params failed for %s", path);
    }
    env->ReleaseStringUTFChars(modelPath, path);
    return reinterpret_cast<jlong>(ctx);
}

JNIEXPORT void JNICALL
Java_com_tasmee3_whisper_WhisperNative_nativeFree(JNIEnv *, jclass, jlong ptr) {
    if (ptr != 0) {
        whisper_free(reinterpret_cast<whisper_context *>(ptr));
    }
}

/**
 * Decodes 16 kHz mono float samples with the exact blind greedy parameters used
 * on the desktop/server path and returns the token stream expected by the web
 * app's word extractor:
 *
 *   repeated [float32 probability LE][uint32 byte-length LE][raw token bytes]
 *
 * Tokens >= eot and empty tokens are skipped. Raw token bytes are returned as
 * stored in whisper's vocabulary (byte-level BPE), NOT re-encoded to UTF-8.
 */
JNIEXPORT jbyteArray JNICALL
Java_com_tasmee3_whisper_WhisperNative_nativeDecodeTokens(JNIEnv *env, jclass, jlong ptr,
                                                          jfloatArray audio, jint threads) {
    auto *ctx = reinterpret_cast<whisper_context *>(ptr);
    if (ctx == nullptr || audio == nullptr) {
        return nullptr;
    }

    const jsize count = env->GetArrayLength(audio);
    if (count <= 0) {
        return env->NewByteArray(0);
    }
    std::vector<float> samples(static_cast<size_t>(count));
    env->GetFloatArrayRegion(audio, 0, count, samples.data());

    whisper_full_params params = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    params.n_threads = threads > 0 ? threads : 4;
    params.language = "ar";
    params.initial_prompt = "";
    params.translate = false;
    params.no_context = true;
    params.no_timestamps = true;
    params.single_segment = false;
    params.print_special = false;
    params.print_progress = false;
    params.print_realtime = false;
    params.print_timestamps = false;
    params.suppress_blank = true;
    params.suppress_nst = true;
    params.temperature = 0.0f;
    params.audio_ctx = 1024;

    if (whisper_full(ctx, params, samples.data(), count) != 0) {
        LOGE("whisper_full failed on %d samples", count);
        return nullptr;
    }

    const whisper_token eot = whisper_token_eot(ctx);
    const int segments = whisper_full_n_segments(ctx);
    std::vector<uint8_t> out;

    for (int seg = 0; seg < segments; ++seg) {
        const int n_tokens = whisper_full_n_tokens(ctx, seg);
        for (int t = 0; t < n_tokens; ++t) {
            const whisper_token id = whisper_full_get_token_id(ctx, seg, t);
            if (id >= eot) {
                continue;
            }
            const char *token_str = whisper_token_to_str(ctx, id);
            if (token_str == nullptr) {
                continue;
            }
            const std::string bytes(token_str);
            if (bytes.empty()) {
                continue;
            }
            const float prob = whisper_full_get_token_p(ctx, seg, t);
            const uint32_t len = static_cast<uint32_t>(bytes.size());

            const uint8_t *prob_bytes = reinterpret_cast<const uint8_t *>(&prob);
            out.insert(out.end(), prob_bytes, prob_bytes + sizeof(float));
            out.push_back(static_cast<uint8_t>(len & 0xff));
            out.push_back(static_cast<uint8_t>((len >> 8) & 0xff));
            out.push_back(static_cast<uint8_t>((len >> 16) & 0xff));
            out.push_back(static_cast<uint8_t>((len >> 24) & 0xff));
            out.insert(out.end(), bytes.begin(), bytes.end());
        }
    }

    jbyteArray result = env->NewByteArray(static_cast<jsize>(out.size()));
    if (result == nullptr) {
        return nullptr;
    }
    if (!out.empty()) {
        env->SetByteArrayRegion(result, 0, static_cast<jsize>(out.size()),
                                reinterpret_cast<const jbyte *>(out.data()));
    }
    return result;
}

}  // extern "C"
