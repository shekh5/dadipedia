import { useRef, useState } from "react";
import { ask, askByVoice } from "../api.js";

const SUGGESTIONS = ["Kaise pata chalega gajar ready hai?", "Doodh kab daalna hai?", "Cheeni kitni daalni hai?"];

export default function AskBox({ recipeId, onAnswer }) {
  const [question, setQuestion] = useState("");
  const [state, setState] = useState("idle"); // idle | asking | recording | listening
  const [error, setError] = useState("");
  const recorder = useRef(null);

  async function run(fn) {
    setError("");
    try {
      onAnswer(await fn());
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

  async function toggleMic() {
    if (state === "recording") {
      recorder.current?.stop();
      return;
    }
    if (state !== "idle") return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const type = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "audio/mp4";
      const rec = new MediaRecorder(stream, { mimeType: type });
      const parts = [];
      rec.ondataavailable = (e) => e.data.size && parts.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setState("listening");
        run(() => askByVoice(recipeId, new Blob(parts, { type })));
      };
      recorder.current = rec;
      rec.start();
      setState("recording");
      setTimeout(() => rec.state === "recording" && rec.stop(), 10000); // max 10 s
    } catch {
      setError("Mic nahi mila. Browser mein mic ki permission dijiye, ya type kijiye.");
    }
  }

  const status = { asking: "Dadi ka video dekh rahe hain…", recording: "Bolo… (dobara dabao to rukega)", listening: "Sun rahe hain… (10–30 s)" }[state];

  return (
    <div className="card askbox">
      <form onSubmit={submit} className="row">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ab kya karun? Poochiye…"
          aria-label="question"
          disabled={state !== "idle"}
        />
        <button className={`mic ${state === "recording" ? "on" : ""}`} type="button" onClick={toggleMic} aria-label="ask by voice" disabled={state === "asking" || state === "listening"}>
          🎤
        </button>
        <button className="primary" disabled={state !== "idle" || !question.trim()}>Poocho</button>
      </form>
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
