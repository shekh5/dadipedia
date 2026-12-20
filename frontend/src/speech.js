// Hands-free kitchen voice, all in the browser (no AWS, no cost):
//   speak()          answers read aloud with speechSynthesis
//   startListening() always-on mic with SpeechRecognition (Chrome / Edge; needs https or localhost)
//   parseUtterance() "Dadi, agla step" -> command, "Dadi, doodh kab daalun?" -> question
//
// Wake word: everything must start with "Dadi". The video itself has Dadi's voice in it, and
// without a wake word the mic would treat her clip as a new question.

const SR = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);
export const CAN_LISTEN = !!SR;
export const CAN_SPEAK = typeof window !== "undefined" && "speechSynthesis" in window;

let mutedUntil = 0; // ignore what the mic hears while (and just after) we speak: it is our own voice
let speakId = 0;
let voices = [];

if (CAN_SPEAK) {
  voices = window.speechSynthesis.getVoices();
  window.speechSynthesis.addEventListener?.("voiceschanged", () => { voices = window.speechSynthesis.getVoices(); });
}

// Hinglish in Roman script sounds most natural in an Indian-English voice.
function pickVoice() {
  return voices.find((v) => v.lang === "en-IN") || voices.find((v) => v.lang === "hi-IN")
    || voices.find((v) => v.lang?.startsWith("en")) || null;
}

export function speak(text) {
  return new Promise((resolve) => {
    if (!CAN_SPEAK || !text) return resolve();
    const id = ++speakId;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const v = pickVoice();
    if (v) { u.voice = v; u.lang = v.lang; } else u.lang = "en-IN";
    u.rate = 0.95;
    mutedUntil = Infinity;
    let finished = false;
    const done = () => {
      if (finished) return;
      finished = true;
      if (id === speakId) mutedUntil = Date.now() + 800;
      resolve();
    };
    u.onend = done;
    u.onerror = done;
    window.speechSynthesis.speak(u);
    setTimeout(done, 4000 + text.length * 120); // some browsers never fire onend
  });
}

export function stopSpeaking() {
  if (CAN_SPEAK) window.speechSynthesis.cancel();
  mutedUntil = Date.now() + 300;
}

// Continuous recognition that restarts itself (Chrome ends a session after silence).
export function startListening({ onText, onState, lang = "en-IN" }) {
  if (!SR) { onState?.("unsupported"); return () => {}; }
  const rec = new SR();
  rec.lang = lang;
  rec.continuous = true;
  rec.interimResults = false;
  let stopped = false;
  let denied = false;
  rec.onresult = (e) => {
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal && Date.now() >= mutedUntil) onText(r[0].transcript.trim());
    }
  };
  rec.onerror = (e) => {
    if (e.error === "not-allowed" || e.error === "service-not-allowed") {
      stopped = true;
      denied = true;
      onState?.("denied");
    }
  };
  rec.onend = () => {
    if (stopped) return onState?.(denied ? "denied" : "off");
    setTimeout(() => { if (!stopped) try { rec.start(); } catch { /* already started */ } }, 250);
  };
  try { rec.start(); onState?.("on"); } catch { onState?.("off"); }
  return () => { stopped = true; try { rec.stop(); } catch { /* not running */ } };
}

// "Dadi" is often heard as "daddy" by English recognisers.
const WAKE = /^\s*(?:(?:hey|hi|ok|o|oh)\s+)?(?:dadi|daddy|dady|dadee|daadi|dadiji|दादी|दादि)(?:\s*(?:ji|जी))?[\s,.!?]*/i;

const COMMANDS = [
  ["timer", ["timer", "टाइमर"]],
  ["stop", ["ruko", "ruk", "stop", "pause", "रुको", "रुक", "रोको"]],
  ["next", ["agla", "agle", "next", "aage", "aagey", "अगला", "अगले", "आगे"]],
  ["prev", ["pichla", "pichhla", "peeche", "piche", "previous", "back", "पिछला", "पीछे"]],
  ["repeat", ["dobara", "phir", "again", "repeat", "दोबारा", "फिर"]],
  ["play", ["chalao", "play", "start", "चलाओ", "शुरू"]],
];

export function parseUtterance(text) {
  const m = text.match(WAKE);
  if (!m) return null;
  const rest = text.slice(m[0].length).trim();
  if (!rest) return { kind: "wake" };
  const words = rest.toLowerCase().replace(/[.,!?।]/g, " ").split(/\s+/).filter(Boolean);
  if (words.length <= 4) {
    for (const [kind, list] of COMMANDS) if (words.some((w) => list.includes(w))) return { kind };
  }
  return { kind: "question", text: rest };
}

// Short kitchen-timer chime (no audio file needed).
export function chime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [0, 0.35, 0.7].forEach((t) => {
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.frequency.value = 880;
      g.gain.setValueAtTime(0.25, ctx.currentTime + t);
      g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + t + 0.3);
      o.connect(g).connect(ctx.destination);
      o.start(ctx.currentTime + t);
      o.stop(ctx.currentTime + t + 0.3);
    });
  } catch { /* no audio */ }
}

// One question by voice (the 🎤 button): live words while you speak, sends when you stop.
// Uses the browser's recogniser (Chrome / Edge), so there is no upload and no Transcribe wait.
// en-IN writes Hinglish in Roman script ("doodh kab daalna hai"), which matches the recipe text.
export function listenOnce({ lang = "en-IN", onInterim, onFinal, onError, onEnd }) {
  if (!SR) return null;
  stopSpeaking();
  let rec;
  try { rec = new SR(); } catch { onError?.("start-failed"); return null; }
  rec.lang = lang;
  rec.continuous = false;
  rec.interimResults = true;
  rec.maxAlternatives = 1;
  let finalText = "";
  let ended = false;
  rec.onresult = (e) => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) finalText += ` ${r[0].transcript}`;
      else interim += ` ${r[0].transcript}`;
    }
    onInterim?.(`${finalText} ${interim}`.replace(/\s+/g, " ").trim());
  };
  rec.onerror = (e) => { if (e.error !== "aborted") onError?.(e.error); };
  rec.onend = () => {
    if (ended) return;
    ended = true;
    const text = finalText.replace(/\s+/g, " ").trim();
    if (text) onFinal?.(text);
    onEnd?.(Boolean(text));
  };
  try { rec.start(); } catch { onError?.("start-failed"); return null; }
  return () => { try { rec.stop(); } catch { /* already stopped */ } };
}

// "Dadi, doodh kab daalun?" typed by the mic button: drop the wake word, keep the question.
export function stripWake(text) {
  const m = text.match(WAKE);
  return (m ? text.slice(m[0].length) : text).trim() || text.trim();
}
