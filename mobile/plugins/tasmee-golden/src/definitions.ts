export interface GoldenLoadResult {
  ready: boolean;
  version: string;
  kernels: string;
}

export interface GoldenCheckPassageOptions {
  pcm: string;
  surah: number;
  startAyah: number;
  endAyah: number;
  startWordOffset?: number;
}

export interface GoldenJsonResult {
  json: string;
}

export interface GoldenLiveStartOptions {
  sessionId: string;
  surah: number;
  startAyah: number;
  endAyah: number;
  startWordOffset?: number;
}

export interface GoldenLiveFeedOptions {
  sessionId: string;
  pcm: string;
}

export interface GoldenLiveSkipOptions {
  sessionId: string;
  ayahIndex: number;
  wordIndex: number;
}

export interface GoldenLiveResyncOptions {
  sessionId: string;
  fromAyahIndex: number;
  toAyahIndex: number;
  phonemes: string;
}

export interface GoldenMatcherGradeOptions {
  surah: number;
  ayah: number;
  phonemes: string;
}

export interface GoldenLocateOptions {
  phonemes: string;
}

export interface TasmeeGoldenPlugin {
  isReady(): Promise<{ ready: boolean }>;
  load(): Promise<GoldenLoadResult>;
  checkPassage(options: GoldenCheckPassageOptions): Promise<GoldenJsonResult>;
  liveStart(options: GoldenLiveStartOptions): Promise<GoldenJsonResult>;
  liveFeed(options: GoldenLiveFeedOptions): Promise<GoldenJsonResult>;
  liveSkip(options: GoldenLiveSkipOptions): Promise<GoldenJsonResult>;
  liveResync(options: GoldenLiveResyncOptions): Promise<GoldenJsonResult>;
  liveEnd(options: { sessionId: string }): Promise<GoldenJsonResult>;
  liveCancel(options: { sessionId: string }): Promise<{ cancelled: boolean }>;
  matcherGrade(options: GoldenMatcherGradeOptions): Promise<GoldenJsonResult>;
  locate(options: GoldenLocateOptions): Promise<GoldenJsonResult>;
}
