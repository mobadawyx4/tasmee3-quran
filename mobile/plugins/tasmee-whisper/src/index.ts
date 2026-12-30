import { registerPlugin } from "@capacitor/core";
import type { TasmeeWhisperPlugin } from "./definitions";

export * from "./definitions";

export const TasmeeWhisper = registerPlugin<TasmeeWhisperPlugin>("TasmeeWhisper");
