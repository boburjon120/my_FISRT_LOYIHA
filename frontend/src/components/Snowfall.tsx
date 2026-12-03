import { memo, useMemo } from "react";

/** Lightweight CSS snowfall: a fixed small number of flakes, GPU-friendly transforms, off when reduced motion is requested. */
function SnowfallImpl({ count = 28 }: { count?: number }) {
  const flakes = useMemo(
    () =>
      Array.from({ length: count }, (_, i) => ({
        left: (i * 37) % 100,
        size: 3 + ((i * 7) % 5),
        duration: 9 + ((i * 13) % 10),
        delay: -((i * 17) % 18),
        drift: ((i % 5) - 2) * 12,
        opacity: 0.35 + ((i * 11) % 6) / 10,
      })),
    [count],
  );
  return (
    <div className="snow" aria-hidden="true">
      {flakes.map((f, i) => (
        <span
          key={i}
          style={{
            left: `${f.left}%`,
            width: f.size,
            height: f.size,
            opacity: f.opacity,
            animationDuration: `${f.duration}s`,
            animationDelay: `${f.delay}s`,
            ["--drift" as string]: `${f.drift}px`,
          }}
        />
      ))}
    </div>
  );
}

export const Snowfall = memo(SnowfallImpl);
