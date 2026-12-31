/*
 * JNI bridge for Tasmee3 Android Capacitor plugin (com.tasmee3.golden.GoldenNative).
 *
 * Wraps Golden Quran Tasmee Engine v0.8.1 (Unlicense C11 library) with ZERO C++
 * runtime dependency (no libc++_shared.so). Feeds 1.0 s internal leading silence
 * automatically and keeps acoustic decoding strictly blind (never calls tsm_engine_expect).
 */
#include "tasmee.h"

#include <jni.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define RATE 16000
#define CHUNK_SAMPLES 1600
#define SETTLE_CHUNKS 4
#define LEAD_CHUNKS 10 /* 1.0 s internal leading silence */

#define JNI_FN(ret, name) JNIEXPORT ret JNICALL Java_com_tasmee3_golden_GoldenNative_##name

/* ---- Minimal growable UTF-8 JSON buffer --------------------------------------------------- */

typedef struct {
    char *p;
    size_t n;
    size_t cap;
} jbuf;

static void jb_reserve(jbuf *b, size_t extra) {
    if (b->n + extra + 1 <= b->cap) return;
    size_t cap = b->cap ? b->cap : 1024;
    while (cap < b->n + extra + 1) cap *= 2;
    b->p = (char *)tsm_xrealloc(b->p, cap);
    b->cap = cap;
}

static void jb_raw(jbuf *b, const char *s, size_t len) {
    jb_reserve(b, len);
    memcpy(b->p + b->n, s, len);
    b->n += len;
    b->p[b->n] = '\0';
}

static void jb_str(jbuf *b, const char *s) {
    jb_raw(b, s, strlen(s));
}

static void jb_char(jbuf *b, char c) {
    jb_reserve(b, 1);
    b->p[b->n++] = c;
    b->p[b->n] = '\0';
}

static void jb_int(jbuf *b, int v) {
    char tmp[32];
    int len = snprintf(tmp, sizeof(tmp), "%d", v);
    if (len > 0) jb_raw(b, tmp, (size_t)len);
}

static void jb_json_utf8(jbuf *b, const char *s, size_t len) {
    jb_char(b, '"');
    for (size_t i = 0; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        switch (c) {
            case '"':  jb_raw(b, "\\\"", 2); break;
            case '\\': jb_raw(b, "\\\\", 2); break;
            case '\b': jb_raw(b, "\\b", 2);  break;
            case '\f': jb_raw(b, "\\f", 2);  break;
            case '\n': jb_raw(b, "\\n", 2);  break;
            case '\r': jb_raw(b, "\\r", 2);  break;
            case '\t': jb_raw(b, "\\t", 2);  break;
            default:
                if (c < 0x20) {
                    char esc[8];
                    snprintf(esc, sizeof(esc), "\\u%04x", (unsigned int)c);
                    jb_raw(b, esc, 6);
                } else {
                    jb_char(b, (char)c);
                }
                break;
        }
    }
    jb_char(b, '"');
}

static void jb_json_cps(jbuf *b, const tsm_cp *s, int n) {
    if (!s || n <= 0) {
        jb_raw(b, "\"\"", 2);
        return;
    }
    size_t bytes = 0;
    char *u = tsm_utf8_encode(s, n, &bytes);
    jb_json_utf8(b, u, bytes);
    free(u);
}

static void jb_free(jbuf *b) {
    free(b->p);
    b->p = NULL;
    b->n = b->cap = 0;
}

static jstring jb_to_jstring(JNIEnv *env, const jbuf *b) {
    if (!b->p) return (*env)->NewStringUTF(env, "{}");
    return (*env)->NewStringUTF(env, b->p);
}

static void jstring_to_cps(JNIEnv *env, jstring s, tsm_buf *out) {
    if (!s) return;
    const jsize n = (*env)->GetStringLength(env, s);
    const jchar *u = (*env)->GetStringChars(env, s, NULL);
    if (!u) return;
    for (jsize i = 0; i < n; i++) {
        tsm_cp c = u[i];
        if (c >= 0xD800 && c < 0xDC00 && i + 1 < n && u[i + 1] >= 0xDC00 && u[i + 1] < 0xE000) {
            c = 0x10000 + ((c - 0xD800) << 10) + (u[++i] - 0xDC00);
        }
        tsm_buf_push(out, c);
    }
    (*env)->ReleaseStringChars(env, s, u);
}

static const char *status_name(tsm_word_status s) {
    switch (s) {
        case TSM_WORD_PENDING: return "pending";
        case TSM_WORD_CURRENT: return "current";
        case TSM_WORD_CORRECT: return "correct";
        case TSM_WORD_HARAKAT: return "harakat";
        case TSM_WORD_WRONG:   return "wrong";
        default:               return "pending";
    }
}

static const char *reason_name(tsm_reason r) {
    switch (r) {
        case TSM_REASON_VOWEL:    return "vowel";
        case TSM_REASON_MADD:     return "madd";
        case TSM_REASON_GHUNNAH:  return "ghunnah";
        case TSM_REASON_QALQALAH: return "qalqalah";
        default:                  return NULL;
    }
}

static bool is_blank_cps(const tsm_cp *s, int n) {
    for (int i = 0; i < n; i++) {
        if (!tsm_is_whitespace(s[i])) return false;
    }
    return true;
}

static void clean_phonemes_buf(const tsm_cp *s, int n, tsm_buf *out) {
    out->n = 0;
    for (int i = 0; i < n; i++) {
        if (s[i] != TSM_HEAD_HEARD && !tsm_is_whitespace(s[i])) {
            tsm_buf_push(out, s[i]);
        }
    }
}

/* ---- Context & Live Session types --------------------------------------------------------- */

typedef struct {
    tsm_model *model;
    tsm_table *table;
    tsm_locator *locator;
} golden_ctx;

typedef struct {
    tsm_buf *items;
    int n;
    int cap;
} buf_list;

static void bl_push(buf_list *l, const tsm_cp *p, int n) {
    if (l->n >= l->cap) {
        l->cap = l->cap ? l->cap * 2 : 8;
        l->items = (tsm_buf *)tsm_xrealloc(l->items, sizeof(tsm_buf) * (size_t)l->cap);
    }
    memset(&l->items[l->n], 0, sizeof(tsm_buf));
    tsm_buf_set(&l->items[l->n], p, n);
    l->n++;
}

static void bl_clear(buf_list *l) {
    for (int i = 0; i < l->n; i++) tsm_buf_free(&l->items[i]);
    l->n = 0;
}

static void bl_free(buf_list *l) {
    bl_clear(l);
    free(l->items);
    l->items = NULL;
    l->cap = 0;
}

typedef struct {
    golden_ctx *ctx;
    int surah;
    tsm_engine *engine;
    tsm_lane *lane;
    tsm_session *committed;
    tsm_session *shown;
    tsm_session *finish;
    bool done;
    bool ending;
    int last_reset;
    int settle;
    float leftover[CHUNK_SAMPLES];
    int n_left;
    tsm_buf pending;
    buf_list new_finals;
    buf_list all_finals;
} golden_live;

/* ---- Core Golden judging (strictly blind — NO tsm_engine_expect) -------------------------- */

static void live_update_expect(golden_live *g) {
    if (!g || !g->engine || !g->committed || !g->ctx || !g->ctx->table) return;
    int cur_idx = tsm_session_current_ayah_index(g->committed);
    if (cur_idx < 0 || cur_idx >= g->committed->n) return;
    int ayah_num = g->committed->ayahs[cur_idx].number;
    if (ayah_num == g->last_reset + 100000) return; /* no-op guard */
    tsm_span row;
    if (ayah_num >= 1 && tsm_table_get(g->ctx->table, g->surah, ayah_num, &row)) {
        tsm_engine_expect(g->engine, &row, 1);
    } else {
        tsm_engine_expect(g->engine, NULL, 0);
    }
}

static bool live_judge(golden_live *g, const tsm_cp *text, int n, bool is_final, bool tail) {
    if (g->done) return false;
    tsm_session *s = tsm_session_copy(g->committed);
    if (tsm_lane_judge(g->lane, s, g->surah, text, n, is_final, tail) != TSM_OUTCOME_GRADED) {
        tsm_session_free(s);
        return false;
    }
    tsm_session_free(g->shown);
    g->shown = tsm_session_copy(s);
    const int current = tsm_session_current_ayah_index(s);
    const bool complete = tsm_session_all_complete(s);
    if (complete && !is_final && g->engine && !g->ending) {
        tsm_session_free(g->finish);
        g->finish = s;
    } else if (is_final || complete) {
        tsm_session_free(g->committed);
        g->committed = s;
        g->done = complete;
        live_update_expect(g);
    } else {
        tsm_session_free(s);
    }
    if (current > g->last_reset && current < g->shown->n && g->shown->ayahs[current].n_words > 0) {
        const tsm_word_status first = g->shown->ayahs[current].words[0].status;
        if (first == TSM_WORD_PENDING || first == TSM_WORD_CURRENT) {
            g->last_reset = current;
            return true;
        }
    }
    return false;
}

static void live_drain(golden_live *g);

static void live_finish_take_from_partial(golden_live *g) {
    tsm_session *complete = g->finish;
    tsm_session *shown_copy = tsm_session_copy(g->shown);
    g->finish = NULL;
    g->ending = true;
    tsm_engine_end(g->engine);
    live_drain(g);
    if (g->done) {
        tsm_session_free(complete);
        tsm_session_free(shown_copy);
    } else {
        tsm_session_free(g->committed);
        tsm_session_free(g->shown);
        g->committed = complete;
        g->shown = shown_copy;
        g->done = true;
    }
}

static void live_drain(golden_live *g) {
    bool reset = false;
    tsm_event ev;
    while (tsm_engine_poll(g->engine, &ev)) {
        if (ev.kind == TSM_EVENT_PARTIAL) {
            tsm_buf_set(&g->pending, ev.text, ev.n);
            reset |= live_judge(g, ev.text, ev.n, false, false);
            g->settle = is_blank_cps(ev.text, ev.n) ? -1 : SETTLE_CHUNKS;
        } else if (ev.kind == TSM_EVENT_FINAL) {
            g->settle = -1;
            g->pending.n = 0;
            tsm_buf cleaned = {0};
            clean_phonemes_buf(ev.text, ev.n, &cleaned);
            if (cleaned.n > 0) {
                bl_push(&g->new_finals, cleaned.p, cleaned.n);
                bl_push(&g->all_finals, cleaned.p, cleaned.n);
            }
            tsm_buf_free(&cleaned);
            reset |= live_judge(g, ev.text, ev.n, true, true);
        }
    }
    if (g->settle == 0 && g->pending.n > 0) {
        reset |= live_judge(g, g->pending.p, g->pending.n, false, true);
    }
    if (g->settle >= 0) g->settle--;

    if (g->finish) {
        live_finish_take_from_partial(g);
    } else if (reset && !g->done && g->engine) {
        tsm_engine_reset_ayah(g->engine);
    }
}

static void live_feed_floats(golden_live *g, const float *samples, size_t n) {
    if (!g->engine) return;
    while (n > 0) {
        size_t take = n < (size_t)(CHUNK_SAMPLES - g->n_left) ? n : (size_t)(CHUNK_SAMPLES - g->n_left);
        memcpy(g->leftover + g->n_left, samples, take * sizeof(float));
        g->n_left += (int)take;
        samples += take;
        n -= take;
        if (g->n_left < CHUNK_SAMPLES) break;
        tsm_engine_feed(g->engine, g->leftover, CHUNK_SAMPLES);
        g->n_left = 0;
        live_drain(g);
    }
}

static void live_feed_lead_silence(golden_live *g) {
    float zeros[CHUNK_SAMPLES];
    memset(zeros, 0, sizeof(zeros));
    for (int i = 0; i < LEAD_CHUNKS; i++) {
        tsm_engine_feed(g->engine, zeros, CHUNK_SAMPLES);
        live_drain(g);
    }
}

static golden_live *live_create(golden_ctx *ctx, int surah, int start_ayah, int end_ayah, int start_word_offset) {
    tsm_session *sess = tsm_session_of(tsm_table_spans, ctx->table, surah, start_ayah, end_ayah);
    if (!sess) return NULL;

    /* Exclude leading words if start_word_offset > 0 (for Mistakes Drill mode) */
    int rem = start_word_offset;
    for (int a = 0; a < sess->n && rem > 0; a++) {
        for (int w = 0; w < sess->ayahs[a].n_words && rem > 0; w++) {
            tsm_word_ref ref = {a, w};
            tsm_session_exclude(sess, ref);
            rem--;
        }
    }

    golden_live *g = (golden_live *)tsm_xalloc(sizeof(golden_live));
    memset(g, 0, sizeof(*g));
    g->ctx = ctx;
    g->surah = surah;
    g->committed = sess;
    g->shown = tsm_session_copy(sess);
    g->lane = tsm_lane_new(tsm_table_spans, ctx->table);
    g->engine = tsm_engine_new(ctx->model);
    g->settle = -1;
    if (!g->engine) {
        tsm_lane_free(g->lane);
        tsm_session_free(g->committed);
        tsm_session_free(g->shown);
        free(g);
        return NULL;
    }
    tsm_lane_reset(g->lane);
    live_update_expect(g);
    /* Internal 1.0 s leading silence */
    live_feed_lead_silence(g);
    return g;
}

static void live_destroy(golden_live *g) {
    if (!g) return;
    tsm_engine_free(g->engine);
    tsm_lane_free(g->lane);
    tsm_session_free(g->committed);
    tsm_session_free(g->shown);
    tsm_session_free(g->finish);
    tsm_buf_free(&g->pending);
    bl_free(&g->new_finals);
    bl_free(&g->all_finals);
    free(g);
}

/* ---- JSON serializers --------------------------------------------------------------------- */

static void jb_append_finals_array(jbuf *b, const buf_list *list, bool readable_mode) {
    jb_char(b, '[');
    for (int i = 0; i < list->n; i++) {
        if (i > 0) jb_char(b, ',');
        if (readable_mode) {
            tsm_buf r = {0};
            tsm_text_readable(list->items[i].p, list->items[i].n, &r);
            jb_json_cps(b, r.p, r.n);
            tsm_buf_free(&r);
        } else {
            jb_json_cps(b, list->items[i].p, list->items[i].n);
        }
    }
    jb_char(b, ']');
}

static void jb_append_session_json(jbuf *b, const golden_live *g, bool include_all_finals, bool include_locator) {
    jb_str(b, "{\"done\":");
    jb_str(b, g->done ? "true" : "false");

    jb_str(b, ",\"new_finals\":");
    jb_append_finals_array(b, &g->new_finals, false);

    jb_str(b, ",\"new_readable_finals\":");
    jb_append_finals_array(b, &g->new_finals, true);

    if (include_all_finals) {
        jb_str(b, ",\"finals\":");
        jb_append_finals_array(b, &g->all_finals, false);
        jb_str(b, ",\"readable_finals\":");
        jb_append_finals_array(b, &g->all_finals, true);
    }

    jb_str(b, ",\"pending_partial\":");
    if (g->pending.n > 0) {
        tsm_buf r = {0};
        tsm_text_readable(g->pending.p, g->pending.n, &r);
        jb_json_cps(b, r.p, r.n);
        tsm_buf_free(&r);
    } else {
        jb_raw(b, "\"\"", 2);
    }

    jb_str(b, ",\"ayahs\":[");
    const tsm_session *s = g->shown;
    for (int a = 0; a < s->n; a++) {
        if (a > 0) jb_char(b, ',');
        const tsm_ayah *ay = &s->ayahs[a];
        jb_str(b, "{\"number\":");
        jb_int(b, ay->number);
        jb_str(b, ",\"complete\":");
        jb_str(b, ay->complete ? "true" : "false");
        jb_str(b, ",\"words\":[");
        for (int w = 0; w < ay->n_words; w++) {
            if (w > 0) jb_char(b, ',');
            const tsm_word *wd = &ay->words[w];
            jb_str(b, "{\"index\":");
            jb_int(b, w);
            jb_str(b, ",\"status\":");
            jb_json_utf8(b, status_name(wd->status), strlen(status_name(wd->status)));
            jb_str(b, ",\"reason\":");
            const char *rn = (wd->status == TSM_WORD_HARAKAT) ? reason_name(wd->reason) : NULL;
            if (rn) jb_json_utf8(b, rn, strlen(rn));
            else jb_str(b, "null");
            jb_str(b, ",\"heard\":");
            jb_json_cps(b, wd->spoken, wd->spoken_len);
            jb_str(b, ",\"excluded\":");
            jb_str(b, wd->excluded ? "true" : "false");
            jb_char(b, '}');
        }
        jb_str(b, "]}");
    }
    jb_char(b, ']');

    if (include_locator) {
        jb_str(b, ",\"locator\":");
        tsm_buf joined = {0};
        for (int i = 0; i < g->all_finals.n; i++) {
            tsm_buf_append(&joined, g->all_finals.items[i].p, g->all_finals.items[i].n);
        }
        if (joined.n >= 4) {
            if (!g->ctx->locator) {
                g->ctx->locator = tsm_locator_from_table(g->ctx->table);
            }
            tsm_locate_result lr = tsm_locator_locate(g->ctx->locator, joined.p, joined.n);
            if (lr.kind == TSM_LOCATE_FOUND && lr.sura >= 1 && lr.ayah >= 1) {
                jb_str(b, "{\"found\":true,\"surah\":");
                jb_int(b, lr.sura);
                jb_str(b, ",\"ayah\":");
                jb_int(b, lr.ayah);
                jb_str(b, ",\"word\":");
                jb_int(b, lr.word);
                jb_char(b, '}');
            } else {
                jb_str(b, "null");
            }
        } else {
            jb_str(b, "null");
        }
        tsm_buf_free(&joined);
    }

    jb_char(b, '}');
}

/* ---- JNI Entrypoints ---------------------------------------------------------------------- */

JNI_FN(jstring, nativeVersion)(JNIEnv *env, jclass cls) {
    (void)cls;
    return (*env)->NewStringUTF(env, tsm_version());
}

JNI_FN(jstring, nativeKernels)(JNIEnv *env, jclass cls) {
    (void)cls;
    return (*env)->NewStringUTF(env, tsm_kernels());
}

JNI_FN(jlong, nativeLoad)(JNIEnv *env, jclass cls, jstring modelPath, jbyteArray spansJson) {
    (void)cls;
    if (!modelPath || !spansJson) return 0;
    const char *path = (*env)->GetStringUTFChars(env, modelPath, NULL);
    if (!path) return 0;
    const char *err = NULL;
    tsm_model *model = tsm_model_load(path, &err);
    (*env)->ReleaseStringUTFChars(env, modelPath, path);
    if (!model) return 0;

    jsize n_bytes = (*env)->GetArrayLength(env, spansJson);
    jbyte *bytes = (*env)->GetByteArrayElements(env, spansJson, NULL);
    if (!bytes) {
        tsm_model_free(model);
        return 0;
    }
    tsm_table *table = tsm_table_parse((const char *)bytes, (size_t)n_bytes);
    (*env)->ReleaseByteArrayElements(env, spansJson, bytes, JNI_ABORT);
    if (!table) {
        tsm_model_free(model);
        return 0;
    }

    golden_ctx *ctx = (golden_ctx *)tsm_xalloc(sizeof(golden_ctx));
    ctx->model = model;
    ctx->table = table;
    ctx->locator = NULL;
    return (jlong)(intptr_t)ctx;
}

JNI_FN(void, nativeFree)(JNIEnv *env, jclass cls, jlong ctxHandle) {
    (void)env; (void)cls;
    golden_ctx *ctx = (golden_ctx *)(intptr_t)ctxHandle;
    if (!ctx) return;
    if (ctx->locator) tsm_locator_free(ctx->locator);
    if (ctx->table) tsm_table_free(ctx->table);
    if (ctx->model) tsm_model_free(ctx->model);
    free(ctx);
}

JNI_FN(jstring, nativeCheckPassage)(JNIEnv *env, jclass cls, jlong ctxHandle, jfloatArray pcm,
                                    jint surah, jint startAyah, jint endAyah, jint startWordOffset) {
    (void)cls;
    golden_ctx *ctx = (golden_ctx *)(intptr_t)ctxHandle;
    if (!ctx) return NULL;
    golden_live *g = live_create(ctx, (int)surah, (int)startAyah, (int)endAyah, (int)startWordOffset);
    if (!g) return NULL;

    if (pcm) {
        jsize n = (*env)->GetArrayLength(env, pcm);
        jfloat *samples = (*env)->GetFloatArrayElements(env, pcm, NULL);
        if (samples && n > 0) {
            live_feed_floats(g, samples, (size_t)n);
        }
        if (samples) (*env)->ReleaseFloatArrayElements(env, pcm, samples, JNI_ABORT);
    }
    if (g->n_left > 0 && !g->done) {
        tsm_engine_feed(g->engine, g->leftover, (size_t)g->n_left);
        g->n_left = 0;
        live_drain(g);
    }
    if (!g->done) {
        g->ending = true;
        tsm_engine_end(g->engine);
        live_drain(g);
    }

    jbuf out = {0};
    jb_append_session_json(&out, g, true, true);
    jstring res = jb_to_jstring(env, &out);
    jb_free(&out);
    live_destroy(g);
    return res;
}

JNI_FN(jlong, nativeLiveStart)(JNIEnv *env, jclass cls, jlong ctxHandle, jint surah, jint startAyah,
                               jint endAyah, jint startWordOffset) {
    (void)env; (void)cls;
    golden_ctx *ctx = (golden_ctx *)(intptr_t)ctxHandle;
    if (!ctx) return 0;
    golden_live *g = live_create(ctx, (int)surah, (int)startAyah, (int)endAyah, (int)startWordOffset);
    return (jlong)(intptr_t)g;
}

JNI_FN(jstring, nativeLiveSnapshot)(JNIEnv *env, jclass cls, jlong liveHandle) {
    (void)cls;
    golden_live *g = (golden_live *)(intptr_t)liveHandle;
    if (!g) return NULL;
    jbuf out = {0};
    jb_append_session_json(&out, g, false, false);
    jstring res = jb_to_jstring(env, &out);
    jb_free(&out);
    return res;
}

JNI_FN(jstring, nativeLiveFeed)(JNIEnv *env, jclass cls, jlong liveHandle, jfloatArray pcm) {
    (void)cls;
    golden_live *g = (golden_live *)(intptr_t)liveHandle;
    if (!g) return NULL;
    bl_clear(&g->new_finals);
    if (pcm) {
        jsize n = (*env)->GetArrayLength(env, pcm);
        jfloat *samples = (*env)->GetFloatArrayElements(env, pcm, NULL);
        if (samples && n > 0) {
            live_feed_floats(g, samples, (size_t)n);
        }
        if (samples) (*env)->ReleaseFloatArrayElements(env, pcm, samples, JNI_ABORT);
    }
    jbuf out = {0};
    jb_append_session_json(&out, g, false, false);
    jstring res = jb_to_jstring(env, &out);
    jb_free(&out);
    return res;
}

JNI_FN(jstring, nativeLiveSkip)(JNIEnv *env, jclass cls, jlong liveHandle, jint ayahIdx, jint wordIdx) {
    (void)cls;
    golden_live *g = (golden_live *)(intptr_t)liveHandle;
    if (!g) return NULL;
    bl_clear(&g->new_finals);
    if (!g->done && ayahIdx >= 0 && ayahIdx < g->committed->n) {
        tsm_ayah *ay = &g->committed->ayahs[ayahIdx];
        if (wordIdx >= 0 && wordIdx < ay->n_words) {
            tsm_word_ref ref = {(int)ayahIdx, (int)wordIdx};
            if (ay->words[wordIdx].status == TSM_WORD_PENDING || ay->words[wordIdx].status == TSM_WORD_CURRENT) {
                tsm_session_mark(g->committed, ref, NULL, 0, TSM_WORD_WRONG);
            }
            tsm_session_advance_cursor_after(g->committed, ref);
            tsm_session_free(g->shown);
            g->shown = tsm_session_copy(g->committed);
            g->done = tsm_session_all_complete(g->committed);
        }
    }
    jbuf out = {0};
    jb_append_session_json(&out, g, false, false);
    jstring res = jb_to_jstring(env, &out);
    jb_free(&out);
    return res;
}

JNI_FN(jstring, nativeLiveResync)(JNIEnv *env, jclass cls, jlong liveHandle, jint fromAyahIdx,
                                  jint toAyahIdx, jstring phonemes) {
    (void)cls;
    golden_live *g = (golden_live *)(intptr_t)liveHandle;
    if (!g) return NULL;
    bl_clear(&g->new_finals);
    if (fromAyahIdx >= 0 && toAyahIdx > fromAyahIdx && toAyahIdx < g->committed->n) {
        for (int a = fromAyahIdx; a < toAyahIdx; a++) {
            tsm_ayah *ay = &g->committed->ayahs[a];
            for (int w = 0; w < ay->n_words; w++) {
                if (ay->words[w].status == TSM_WORD_PENDING || ay->words[w].status == TSM_WORD_CURRENT) {
                    tsm_word_ref ref = {a, w};
                    tsm_session_mark(g->committed, ref, NULL, 0, TSM_WORD_WRONG);
                }
            }
        }
        tsm_session_complete_crossed_ayahs(g->committed, (int)fromAyahIdx, (int)toAyahIdx);
        tsm_session_seed_cursor(g->committed, (int)toAyahIdx);
        tsm_lane_reset(g->lane);
        if (phonemes) {
            tsm_buf p = {0};
            jstring_to_cps(env, phonemes, &p);
            if (p.n > 0) live_judge(g, p.p, p.n, true, true);
            tsm_buf_free(&p);
        }
        tsm_session_free(g->shown);
        g->shown = tsm_session_copy(g->committed);
        g->done = tsm_session_all_complete(g->committed);
    }
    jbuf out = {0};
    jb_append_session_json(&out, g, false, false);
    jstring res = jb_to_jstring(env, &out);
    jb_free(&out);
    return res;
}

JNI_FN(jstring, nativeLiveEnd)(JNIEnv *env, jclass cls, jlong liveHandle) {
    (void)cls;
    golden_live *g = (golden_live *)(intptr_t)liveHandle;
    if (!g) return NULL;
    bl_clear(&g->new_finals);
    if (g->n_left > 0 && !g->done) {
        tsm_engine_feed(g->engine, g->leftover, (size_t)g->n_left);
        g->n_left = 0;
        live_drain(g);
    }
    if (!g->done) {
        g->ending = true;
        tsm_engine_end(g->engine);
        live_drain(g);
    }
    jbuf out = {0};
    jb_append_session_json(&out, g, true, true);
    jstring res = jb_to_jstring(env, &out);
    jb_free(&out);
    live_destroy(g);
    return res;
}

JNI_FN(void, nativeLiveCancel)(JNIEnv *env, jclass cls, jlong liveHandle) {
    (void)env; (void)cls;
    live_destroy((golden_live *)(intptr_t)liveHandle);
}

JNI_FN(jstring, nativeMatcherGrade)(JNIEnv *env, jclass cls, jlong ctxHandle, jint surah, jint ayah, jstring phonemes) {
    (void)cls;
    golden_ctx *ctx = (golden_ctx *)(intptr_t)ctxHandle;
    if (!ctx || !phonemes) return NULL;
    tsm_span sp;
    if (!tsm_table_get(ctx->table, (int)surah, (int)ayah, &sp)) return NULL;

    tsm_buf heard = {0};
    jstring_to_cps(env, phonemes, &heard);
    tsm_ayah_result *r = tsm_matcher_grade(sp.phonemes, sp.n, sp.cuts, sp.n_cuts, heard.p, heard.n, true, NULL, 0);
    tsm_skel exp_full_sk = tsm_skeleton(sp.phonemes, sp.n);
    tsm_skel heard_full_sk = tsm_skeleton(heard.p, heard.n);

    jbuf out = {0};
    jb_str(&out, "{\"matched\":");
    jb_int(&out, r->matched);
    jb_str(&out, ",\"span_length\":");
    jb_int(&out, r->span_length);
    jb_str(&out, ",\"full_exp_skel_len\":");
    jb_int(&out, exp_full_sk.n);
    jb_str(&out, ",\"full_heard_skel_len\":");
    jb_int(&out, heard_full_sk.n);
    jb_str(&out, ",\"prefix_length\":");
    jb_int(&out, r->prefix_length);
    jb_str(&out, ",\"words\":[");
    for (int i = 0; i < r->n_words; i++) {
        if (i > 0) jb_char(&out, ',');
        const tsm_word_result *w = &r->words[i];
        tsm_skel e_sk = tsm_skeleton(r->expected + w->exp_from, w->exp_to - w->exp_from);
        tsm_skel h_sk = tsm_skeleton(r->heard + w->heard_from, w->heard_to - w->heard_from);
        tsm_buf h_read = {0};
        if (w->heard_to > w->heard_from) {
            tsm_text_readable(r->heard + w->heard_from, w->heard_to - w->heard_from, &h_read);
        }
        jb_str(&out, "{\"word_index\":");
        jb_int(&out, w->word_index);
        jb_str(&out, ",\"grade\":");
        jb_int(&out, (int)w->grade);
        jb_str(&out, ",\"reason\":");
        const char *rn = reason_name(w->reason);
        if (rn) jb_json_utf8(&out, rn, strlen(rn));
        else jb_str(&out, "null");
        jb_str(&out, ",\"exp_skel\":");
        jb_json_cps(&out, e_sk.s, e_sk.n);
        jb_str(&out, ",\"heard_skel\":");
        jb_json_cps(&out, h_sk.s, h_sk.n);
        jb_str(&out, ",\"heard_readable\":");
        jb_json_cps(&out, h_read.p, h_read.n);
        jb_char(&out, '}');
        tsm_skel_free(&e_sk);
        tsm_skel_free(&h_sk);
        tsm_buf_free(&h_read);
    }
    jb_str(&out, "]}");

    tsm_skel_free(&exp_full_sk);
    tsm_skel_free(&heard_full_sk);
    tsm_ayah_result_free(r);
    tsm_buf_free(&heard);
    jstring res = jb_to_jstring(env, &out);
    jb_free(&out);
    return res;
}

JNI_FN(jstring, nativeLocate)(JNIEnv *env, jclass cls, jlong ctxHandle, jstring phonemes) {
    (void)cls;
    golden_ctx *ctx = (golden_ctx *)(intptr_t)ctxHandle;
    if (!ctx || !phonemes) return (*env)->NewStringUTF(env, "null");
    tsm_buf raw = {0}, cleaned = {0};
    jstring_to_cps(env, phonemes, &raw);
    clean_phonemes_buf(raw.p, raw.n, &cleaned);
    tsm_buf_free(&raw);
    if (cleaned.n < 4) {
        tsm_buf_free(&cleaned);
        return (*env)->NewStringUTF(env, "null");
    }
    if (!ctx->locator) {
        ctx->locator = tsm_locator_from_table(ctx->table);
    }
    tsm_locate_result lr = tsm_locator_locate(ctx->locator, cleaned.p, cleaned.n);
    tsm_buf_free(&cleaned);
    if (lr.kind == TSM_LOCATE_FOUND && lr.sura >= 1 && lr.ayah >= 1) {
        jbuf out = {0};
        jb_str(&out, "{\"found\":true,\"surah\":");
        jb_int(&out, lr.sura);
        jb_str(&out, ",\"ayah\":");
        jb_int(&out, lr.ayah);
        jb_str(&out, ",\"word\":");
        jb_int(&out, lr.word);
        jb_char(&out, '}');
        jstring res = jb_to_jstring(env, &out);
        jb_free(&out);
        return res;
    }
    return (*env)->NewStringUTF(env, "null");
}
