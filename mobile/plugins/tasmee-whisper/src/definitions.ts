export interface LoadOptions {
  /** Model filename without `.bin`, bundled under public/models. */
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
  isReady(): Promise<{ ready: boolean }>;
  load(options?: LoadOptions): Promise<LoadResult>;
  decodePcm(options: DecodePcmOptions): Promise<DecodePcmResult>;
}
