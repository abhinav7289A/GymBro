// Bro: a small, round, lime kettlebell. Decorative, so it's hidden from screen readers;
// whatever Bro says is always shown as real text next to him.

import "./Bro.css";

export type BroState = "idle" | "listening" | "thinking" | "talking" | "celebrating" | "concerned";

interface Props {
  state: BroState;
  size?: 48 | 96 | 200;
  className?: string;
}

const ARMS: Record<BroState, [string, string]> = {
  idle: ["M29 78 Q18 82 21 92", "M91 78 Q102 82 99 92"],
  talking: ["M29 78 Q17 80 19 90", "M91 78 Q103 80 101 90"],
  listening: ["M29 76 Q17 76 18 86", "M91 76 Q103 76 102 86"],
  thinking: ["M29 78 Q18 82 21 92", "M92 78 Q104 92 80 90"],
  celebrating: ["M31 64 Q18 52 22 37", "M89 64 Q102 52 98 37"],
  concerned: ["M29 80 Q24 88 27 96", "M91 80 Q96 88 93 96"],
};

function Face({ state }: { state: BroState }) {
  switch (state) {
    case "listening":
      return (
        <g className="bro-face">
          <g className="bro-eyes">
            <circle cx="48" cy="67" r="6.5" />
            <circle cx="72" cy="67" r="6.5" />
            <circle cx="50" cy="65" r="2" className="bro-shine" />
            <circle cx="74" cy="65" r="2" className="bro-shine" />
          </g>
          <circle cx="60" cy="85" r="3.5" />
        </g>
      );
    case "thinking":
      return (
        <g className="bro-face">
          <g className="bro-eyes">
            <circle cx="51" cy="62" r="4.5" />
            <circle cx="73" cy="62" r="4.5" />
          </g>
          <path d="M53 84 L66 82" className="bro-line" />
        </g>
      );
    case "talking":
      return (
        <g className="bro-face">
          <g className="bro-eyes">
            <circle cx="49" cy="67" r="4.5" />
            <circle cx="71" cy="67" r="4.5" />
          </g>
          <ellipse cx="60" cy="83" rx="7" ry="5" className="bro-mouth-talk" />
        </g>
      );
    case "celebrating":
      return (
        <g className="bro-face">
          <path d="M43 69 Q49 61 55 69" className="bro-line" />
          <path d="M65 69 Q71 61 77 69" className="bro-line" />
          <path d="M47 79 Q60 97 73 79 Z" />
        </g>
      );
    case "concerned":
      return (
        <g className="bro-face">
          <path d="M42 60 L53 56" className="bro-line bro-thin" />
          <path d="M67 56 L78 60" className="bro-line bro-thin" />
          <circle cx="49" cy="68" r="3.5" />
          <circle cx="71" cy="68" r="3.5" />
          <path d="M51 87 Q60 81 69 87" className="bro-line" />
        </g>
      );
    default:
      return (
        <g className="bro-face">
          <g className="bro-eyes">
            <circle cx="49" cy="67" r="4.5" />
            <circle cx="71" cy="67" r="4.5" />
          </g>
          <path d="M50 81 Q60 89 70 81" className="bro-line" />
        </g>
      );
  }
}

export function Bro({ state, size = 96, className = "" }: Props) {
  const [left, right] = ARMS[state];
  return (
    <svg
      className={`bro bro--${state} ${className}`}
      viewBox="0 0 120 120"
      width={size}
      height={size}
      aria-hidden="true"
      focusable="false"
    >
      <g className="bro-all">
        <g className="bro-legs">
          <rect x="45" y="96" width="10" height="16" rx="5" />
          <rect x="65" y="96" width="10" height="16" rx="5" />
        </g>
        <g className="bro-handle">
          <path d="M41 52 C38 12 82 12 79 52" className="bro-handle-outline" />
          <path d="M41 52 C38 12 82 12 79 52" className="bro-handle-fill" />
        </g>
        <path d={left} className="bro-arm" />
        <path d={right} className="bro-arm" />
        <g className="bro-body">
          <circle cx="60" cy="72" r="34" className="bro-bell" />
          <Face state={state} />
        </g>
      </g>
    </svg>
  );
}
