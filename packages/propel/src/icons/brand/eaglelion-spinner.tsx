import * as React from "react";

import { EaglelionMark } from "./eaglelion-mark";

const KEYFRAMES = `
@keyframes eaglelion-orbit { to { transform: rotate(360deg); } }
@keyframes eaglelion-breathe { 0%,100% { transform: scale(0.94); opacity: .85; } 50% { transform: scale(1); opacity: 1; } }
`;

/**
 * The loading animation: Eaglelion's mark breathing inside a maroon-and-gold ring that turns around it.
 * `size` is the outer diameter in pixels.
 */
export function EaglelionSpinner({ size = 44, className }: { size?: number; className?: string }) {
  const stroke = Math.max(2, Math.round(size / 16));
  const radius = size / 2 - stroke;
  const circumference = 2 * Math.PI * radius;
  return (
    <span
      className={className}
      // inline, not Tailwind: the first-load screen draws this before the app's stylesheet arrives
      style={{ position: "relative", display: "inline-grid", placeItems: "center", width: size, height: size }}
      role="status"
      aria-label="Loading"
    >
      <style>{KEYFRAMES}</style>
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        style={{ position: "absolute", inset: 0, animation: "eaglelion-orbit 1.2s linear infinite" }}
        aria-hidden
      >
        <defs>
          <linearGradient id="eaglelion-spinner-arc" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="rgb(160,58,67)" />
            <stop offset="100%" stopColor="rgb(201,162,39)" />
          </linearGradient>
        </defs>
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="rgba(160,58,67,0.15)" strokeWidth={stroke} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="url(#eaglelion-spinner-arc)"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${circumference * 0.32} ${circumference}`}
        />
      </svg>
      <EaglelionMark
        height={Math.round(size * 0.62)}
        style={{ animation: "eaglelion-breathe 1.6s ease-in-out infinite" }}
      />
    </span>
  );
}
