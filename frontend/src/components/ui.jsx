export function fmt(sec = 0) {
  const s = Math.max(0, Math.round(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const LABELS = { said: "Said", estimated: "Estimated", missing: "Missing" };

// Andaaz flag badge. Tapping plays the clip where the phrase is said.
export function Badge({ flag, onPlay }) {
  const value = flag.value ? ` · ${flag.value}` : "";
  return (
    <button className={`badge ${flag.label}`} onClick={onPlay} title={flag.reason || ""}>
      <strong>{LABELS[flag.label] || flag.label}</strong> {flag.phrase}{value} ▶
    </button>
  );
}
