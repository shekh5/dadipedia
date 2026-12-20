export function fmt(sec = 0) {
  const s = Math.max(0, Math.round(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const LABELS = { said: "Said", estimated: "Estimated", missing: "Missing" };

// Andaaz flag badge. Tapping plays the clip where the phrase is said.
export function Badge({ flag, onPlay, scaled = false }) {
  // said flags are named "ghee 4-5 chammach": don't show the amount twice
  const words = flag.phrase.split(" ");
  const base = /\d/.test(flag.phrase) && flag.value ? words.filter((w) => !/\d/.test(w) && !/^(g|kg|ml|cup|chammach|katori|litre|tbsp|tsp)$/i.test(w)).join(" ") || flag.phrase : flag.phrase;
  const value = flag.value ? ` · ${flag.value}` : "";
  if (flag.later) {
    return <span className="badge said" title={flag.reason}><strong>Dadi ka jawab</strong><span>{base}{value}</span></span>;
  }
  return (
    <button className={`badge ${flag.label}`} onClick={onPlay} title={flag.reason || ""}>
      <strong>{LABELS[flag.label] || flag.label}</strong><span>{base}{value}{scaled && flag.value ? " ×" : ""} ▶</span>
    </button>
  );
}
