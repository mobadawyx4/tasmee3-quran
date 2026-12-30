export interface LoadOptions {
    /** Model filename without `.bin`, bundled under public/models. Omit when only one is bundled. */
    model?: string;
}

export interface LoadResult {
    ready: boolean;
    model: string;
}

export interface DecodePcmOptions {
    /** Base64-encoded 16 kHz mono PCM16 little-endian audio. */
    pcm: string;
    model?: string;
}

export interface DecodePcmResult {
    /**
     * Base64-encoded binary token stream:
     * repeated [float32 probability LE][uint32 byte-length LE][raw token bytes].
     */
    tokens: string;
}

export interface TasmeeWhisperPlugin {
    /** True once the bundled model has been loaded into memory. */
    isReady(): Promise<{ ready: boolean }>;
    /** Load the bundled GGML model. Repeated calls are no-ops. */
    load(options?: LoadOptions): Promise<LoadResult>;
    /** Decode 16 kHz mono PCM16 audio and return the raw token stream. */
    decodePcm(options: DecodePcmOptions): Promise<DecodePcmResult>;
}
