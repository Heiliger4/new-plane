import * as React from "react";

import type { ISvgIcons } from "../type";
import { EaglelionMark } from "./eaglelion-mark";

/** Kept under its old name so every place that showed Eaglelion's logo now shows Eaglelion's mark. */
export function PlaneWordmark({ height = "44", className, style }: ISvgIcons) {
  return <EaglelionMark height={height} className={className} style={style} />;
}
