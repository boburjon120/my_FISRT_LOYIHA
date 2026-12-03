import { memo } from "react";

const LIGHTS = [
  [100, 62, "#ffd166"], [84, 88, "#ff5d73"], [118, 96, "#7dffcf"], [70, 122, "#ffffff"], [102, 128, "#ffd166"],
  [132, 134, "#ff5d73"], [60, 160, "#7dffcf"], [92, 166, "#ffffff"], [124, 172, "#ffd166"], [148, 178, "#7dffcf"],
  [52, 200, "#ff5d73"], [80, 206, "#ffd166"], [112, 212, "#ffffff"], [142, 216, "#ff5d73"],
] as const;

/** Inline SVG tree with twinkling lights (pure CSS animation, cheap on old phones). */
function AnimatedTreeImpl({ size = 200 }: { size?: number }) {
  return (
    <svg className="hero-tree" width={size} height={size * 1.2} viewBox="0 0 200 240" role="img" aria-label="Christmas tree">
      <defs>
        <linearGradient id="tg1" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#1fae74" />
          <stop offset="1" stopColor="#0b5e45" />
        </linearGradient>
        <radialGradient id="glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#ffe9a8" stopOpacity="0.9" />
          <stop offset="1" stopColor="#ffe9a8" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="100" cy="30" r="30" fill="url(#glow)" className="star-glow" />
      <polygon points="100,38 40,120 160,120" fill="url(#tg1)" />
      <polygon points="100,70 30,170 170,170" fill="url(#tg1)" />
      <polygon points="100,110 20,222 180,222" fill="url(#tg1)" />
      <rect x="88" y="220" width="24" height="18" rx="3" fill="#6b4226" />
      <path d="M62 112 Q100 132 138 108 M50 160 Q100 186 150 156 M38 208 Q100 234 162 204" stroke="#e8c15c" strokeWidth="2.5" fill="none" opacity="0.75" />
      {LIGHTS.map(([x, y, c], i) => (
        <circle key={i} cx={x} cy={y} r="4.2" fill={c} className="twinkle" style={{ animationDelay: `${(i % 7) * 0.35}s` }} />
      ))}
      <polygon
        points="100,10 106,26 123,26 109,36 114,52 100,42 86,52 91,36 77,26 94,26"
        fill="#ffd166"
        stroke="#fff6d5"
        strokeWidth="1"
      />
    </svg>
  );
}

export const AnimatedTree = memo(AnimatedTreeImpl);
