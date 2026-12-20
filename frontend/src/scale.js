// Servings scaler: "4-5 chammach" x2 -> "8-10 chammach". Only the numbers change; the label
// (said / estimated) stays, and "missing" amounts stay missing: scaling never invents an amount.

const FRACTIONS = { 0.25: "¼", 0.5: "½", 0.75: "¾" };

export function nice(x) {
  if (x > 0 && x < 0.25) return String(Number(x.toFixed(4)));
  if (x >= 20) return String(Math.round(x / 5) * 5);
  const r = Math.round(x * 4) / 4;
  const whole = Math.floor(r);
  const frac = +(r - whole).toFixed(2);
  if (!frac) return String(whole);
  return `${whole || ""}${FRACTIONS[frac]}`;
}

export function scaleValue(value, factor) {
  if (!value || factor === 1) return value;
  let out = value.replace(/\d+(?:\.\d+)?(?:\s*\/\s*\d+)?/g, (n) => {
    const [numerator, denominator = "1"] = n.split("/");
    const amount = Number(numerator) / Number(denominator);
    return Number.isFinite(amount) ? nice(amount * factor) : n;
  });
  // 1000 g -> 1 kg, 1000 ml -> 1 litre
  out = out.replace(/^(~?)(\d+)\s*g\b/, (m, t, n) => (+n >= 1000 ? `${t}${nice(n / 1000)} kg` : m));
  out = out.replace(/^(~?)(\d+)\s*ml\b/, (m, t, n) => (+n >= 1000 ? `${t}${nice(n / 1000)} litre` : m));
  return out;
}

export const SERVINGS = [
  [0.5, "½ (aadha)"],
  [1, "1× Dadi jitna"],
  [2, "2× double"],
  [3, "3×"],
];
