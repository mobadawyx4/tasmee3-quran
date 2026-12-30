import { registerPlugin } from "@capacitor/core";
import type { TasmeeGoldenPlugin } from "./definitions";

export * from "./definitions";

export const TasmeeGolden = registerPlugin<TasmeeGoldenPlugin>("TasmeeGolden");
