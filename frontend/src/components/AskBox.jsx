import { useEffect, useRef, useState } from "react";
import { ask, askByVoice } from "../api.js";
import { recordAudio } from "../hooks.js";

const SUGGESTIONS = ["Kaise pata chalega gajar ready hai?", "Doodh kab daalna hai?", "Cheeni kitni daalni hai?"];

export default function AskBox({ recipeId, onAnswer }) {
  const [question, setQuestion] = useState("");
  const [state, setState] = useState("idle"); // idle | asking | recording | listening
  const [error, setError] = useState("");
  const recorder = useRef(null);
  const recording = useRef(null);
  useEffect(() => () => recording.current?.abort(), []);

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
    setState("requesting");
    setError("");
    const controller = new AbortController();
    recording.current = controller;
    try {
      const rec = await recordAudio(10000, controller.signal);
      recorder.current = rec;
      setState("recording");
      const blob = await rec.done;
      controller.signal.throwIfAborted();
      setState("listening");
      await run(() => askByVoice(recipeId, blob));
    } catch (error) {
      if (!controller.signal.aborted) setError(error.message.includes("WebM") ? error.message : "Mic nahi mila. Browser mein mic ki permission dijiye, ya type kijiye.");
      setState("idle");
    } finally {
      recorder.current = null;
      recording.current = null;
    }
  }

  const status = { asking: "Dadi ka video dekh rahe hain…", requesting: "Mic permission…", recording: "Bolo… (dobara dabao to rukega)", listening: "Sun rahe hain… (10–30 s)" }[state];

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
        <button className={`mic ${state === "recording" ? "on" : ""}`} type="button" onClick={toggleMic} aria-label={state === "recording" ? "stop voice recording" : "ask by voice"} disabled={state !== "idle" && state !== "recording"}>
          🎤
        </button>
        <button className="primary" disabled={state !== "idle" || !question.trim()}>Poocho</button>
      </form>
      {status && <p className="muted small" role="status">{status}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="suggestions">
        {SUGGESTIONS.map((s) => (
          <button key={s} className="chip" onClick={(e) => { setQuestion(s); submit(e, s); }} disabled={state !== "idle"}>{s}</button>
        ))}
      </div>
    </div>
  );
}
