// Light snowfall for the winter theme. Pure CSS, ignores clicks, off for "reduce motion" users.
const FLAKES = Array.from({ length: 28 }, (_, i) => ({
  left: (i * 37) % 100,
  delay: (i * 1.7) % 12,
  duration: 9 + ((i * 3) % 9),
  size: 0.6 + ((i * 7) % 5) / 6,
}));

export default function Snow() {
  return (
    <div className="snow" aria-hidden>
      {FLAKES.map((f, i) => (
        <span
          key={i}
          style={{ left: `${f.left}%`, animationDelay: `-${f.delay}s`, animationDuration: `${f.duration}s`, fontSize: `${f.size}rem` }}
        >
          ❄
        </span>
      ))}
    </div>
  );
}
