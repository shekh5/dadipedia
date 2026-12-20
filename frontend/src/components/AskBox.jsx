import { useRef, useState } from "react";
import { ask, askByVoice } from "../api.js";
import { CAN_LISTEN, listenOnce, stripWake } from "../speech.js";

const SUGGESTIONS = ["Kaise pata chalega gajar ready hai?", "Doodh kab daalna hai?", "Cheeni kitni daalni hai?"];

const MIC_ERRORS = {
  "not-allowed": "Mic ki permission dijiye (address bar mein 🔒 dabaiye).",
  "no-speech": "Kuch suna nahi. Mic ke paas aakar dobara boliye.",
  "audio-capture": "Mic nahi mila. Headphone/mic check kijiye.",
};

// Browser speech service unavailable (Edge with Windows "Online speech recognition" off, Brave, VPN…):
// these codes mean "the service failed", not "you said nothing", so we switch to Amazon Transcribe.
const SERVICE_DOWN = new Set(["network", "service-not-allowed", "language-not-supported", "start-failed"]);
let liveVoiceBroken = false; // remembered for this visit: go straight to Transcribe next time

// onAnswer(answer, { voice }) : voice=true means the question was spoken, so the answer is spoken too.
// onVoiceStart() : the page pauses the video, so the mic hears you and not Dadi's video.
export default function AskBox({ recipeId, onAnswer, onVoiceStart, micBusy = false }) {
  const [question, setQuestion] = useState("");
  const [state, setState] = useState("idle"); // idle | asking | hearing | recording | listening
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const stopRef = useRef(null);

  async function run(fn, opts = {}) {
    setError("");
    try {
      onAnswer(await fn(), opts); // speaking + clip continue in the page; the box is free again
    } catch (err) {
      setError(/not wired|501/i.test(err.message) ? "Voice abhi ready nahi hai, type karke poochiye." : err.message);
    } finally {
      setState("idle");
    }
  }

  function submit(e, text = question) {
    e?.preventDefault();
    if (!text.trim() || state !== "idle") return;
    setState("asking");
    run(() => ask(recipeId, text.trim()));
  }

  // Chrome / Edge: live recognition in the browser, words appear as you speak.
  function listenLive() {
    onVoiceStart?.();
    setError("");
    setQuestion("");
    setState("hearing");
    stopRef.current = listenOnce({
      onInterim: (t) => setQuestion(t),
      onFinal: (t) => {
        const q = stripWake(t);
        setQuestion(q);
        setState("asking");
        run(() => ask(recipeId, q), { voice: true });
      },
      onError: (code) => {
        if (SERVICE_DOWN.has(code)) { liveVoiceBroken = true; return; }
        setError(MIC_ERRORS[code] || "Mic se sun nahi paaye, dobara try kijiye.");
      },
      onEnd: (gotText) => {
        stopRef.current = null;
        if (gotText) return;
        if (liveVoiceBroken) {
          setNote("Browser ki voice service nahi chali, AWS Transcribe se sun rahe hain. Ab boliye…");
          recordAndUpload(false);
        } else setState("idle");
      },
    });
    if (!stopRef.current) {
      liveVoiceBroken = true;
      recordAndUpload(false);
    }
  }

  // Other browsers: record a clip, upload to S3, Amazon Transcribe turns it into text (10–30 s).
  async function recordAndUpload(pauseVideo = true) {
    try {
      if (pauseVideo) onVoiceStart?.();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const type = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "audio/mp4";
      const rec = new MediaRecorder(stream, { mimeType: type });
      const parts = [];
      rec.ondataavailable = (e) => e.data.size && parts.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setState("listening");
        run(() => askByVoice(recipeId, new Blob(parts, { type })), { voice: true });
      };
      stopRef.current = () => rec.stop();
      rec.start();
      setState("recording");
      setTimeout(() => rec.state === "recording" && rec.stop(), 8000); // max 8 s
    } catch {
      setState("idle");
      setError("Mic nahi mila. Browser mein mic ki permission dijiye, ya type kijiye.");
    }
  }

  function toggleMic() {
    if (state === "hearing" || state === "recording") {
      stopRef.current?.(); // stop now; what was heard so far is sent
      return;
    }
    if (state !== "idle") return;
    setNote("");
    if (CAN_LISTEN && !liveVoiceBroken) listenLive();
    else recordAndUpload();
  }

  const status = {
    asking: "Dadi ka video dekh rahe hain…",
    hearing: "🎙️ Sun rahe hain… boliye. Rukte hi sawaal chala jaayega.",
    recording: "🎙️ Recording… boliye, phir ⏹ dabaiye (8 s mein khud ruk jaayega)",
    listening: "Amazon Transcribe sun raha hai… (10–30 s)",
  }[state];
  const micOn = state === "hearing" || state === "recording";

  return (
    <div className={`card askbox ${micOn ? "hearing" : ""}`}>
      <form onSubmit={submit} className="row">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={micOn ? "Boliye…" : "Ab kya karun? Poochiye ya 🎤 dabaiye"}
          aria-label="question"
          disabled={state !== "idle"}
        />
        <button
          className={`mic ${micOn ? "on" : ""}`}
          type="button"
          onClick={toggleMic}
          aria-label={micOn ? "stop listening" : "ask by voice"}
          title={micBusy ? "Hands-free chalu hai: bas 'Dadi, …' boliye" : "Bolkar poochiye"}
          disabled={micBusy || state === "asking" || state === "listening"}
        >
          {micOn ? "⏹" : "🎤"}
        </button>
        <button className="primary" disabled={state !== "idle" || !question.trim()}>Poocho</button>
      </form>
      {micBusy && <p className="muted small">Hands-free chalu hai: mic button ki zaroorat nahi, bas “Dadi, …” boliye.</p>}
      {note && state === "recording" && <p className="small">{note}</p>}
      {status && <p className="muted small">{status}</p>}
      {error && <p className="error">{error}</p>}
      <div className="suggestions">
        {SUGGESTIONS.map((s) => (
          <button key={s} className="chip" onClick={(e) => { setQuestion(s); submit(e, s); }} disabled={state !== "idle"}>{s}</button>
        ))}
      </div>
    </div>
  );
}
