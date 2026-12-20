import { useEffect, useRef, useState } from "react";
import { ask, askByVoice } from "../api.js";
import { recordAudio } from "../hooks.js";
import { CAN_LISTEN, listenOnce, stripWake } from "../speech.js";

const SUGGESTIONS = ["Kaise pata chalega gajar ready hai?", "Doodh kab daalna hai?", "Cheeni kitni daalni hai?"];

const MIC_ERRORS = {
  "not-allowed": "Mic ki permission dijiye (address bar mein 🔒 dabaiye).",
  "no-speech": "Kuch suna nahi. Mic ke paas aakar dobara boliye.",
  "audio-capture": "Mic nahi mila. Headphone/mic check kijiye.",
};
const SERVICE_DOWN = new Set(["network", "service-not-allowed", "language-not-supported", "start-failed"]);
let liveVoiceBroken = false; // use the Transcribe fallback for the rest of this visit

export default function AskBox({ recipeId, onAnswer, onVoiceStart, micBusy = false }) {
  const [question, setQuestion] = useState("");
  const [state, setState] = useState("idle");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const stopRef = useRef(null);
  const operation = useRef(null);
  const mounted = useRef(false);

  function cancelVoice() {
    const controller = operation.current;
    operation.current = null;
    controller?.abort();
    stopRef.current?.();
    stopRef.current = null;
  }

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      cancelVoice();
    };
  }, []);

  useEffect(() => {
    if (micBusy && operation.current) {
      cancelVoice();
      setState("idle");
    }
  }, [micBusy]);

  const active = (controller) => mounted.current && (!controller ||
    (operation.current === controller && !controller.signal.aborted));

  function finishVoice(controller) {
    if (operation.current === controller) {
      operation.current = null;
      stopRef.current = null;
    }
  }

  async function run(fn, opts = {}, controller = null) {
    setError("");
    try {
      const result = await fn();
      if (active(controller)) onAnswer(result, opts);
    } catch (err) {
      if (active(controller)) setError(/not wired|501/i.test(err.message)
        ? "Voice abhi ready nahi hai, type karke poochiye." : err.message);
    } finally {
      if (active(controller)) {
        if (controller) finishVoice(controller);
        setState("idle");
      }
    }
  }

  function submit(e, text = question) {
    e?.preventDefault();
    if (!text.trim() || state !== "idle") return;
    setState("asking");
    run(() => ask(recipeId, text.trim()));
  }

  // On service failure, use the existing WebM recorder so media type and
  // microphone cleanup match the signed upload API.
  async function recordAndUpload(controller) {
    if (!active(controller)) return;
    setState("requesting");
    setError("");
    try {
      const rec = await recordAudio(8000, controller.signal);
      if (active(controller)) {
        stopRef.current = rec.stop;
        setState("recording");
      }
      const blob = await rec.done;
      if (!active(controller)) return;
      setState("listening");
      await run(() => askByVoice(recipeId, blob), { voice: true }, controller);
    } catch (err) {
      if (active(controller)) {
        setError(err.message.includes("WebM") ? err.message : "Mic nahi mila. Browser mein mic ki permission dijiye, ya type kijiye.");
        finishVoice(controller);
        setState("idle");
      }
    }
  }

  function listenLive(controller) {
    setQuestion("");
    setState("hearing");
    let fallbackStarted = false;
    const fallback = () => {
      if (fallbackStarted || !active(controller)) return;
      fallbackStarted = true;
      liveVoiceBroken = true;
      stopRef.current = null;
      setNote("Browser ki voice service nahi chali, AWS Transcribe se sun rahe hain. Ab boliye…");
      recordAndUpload(controller);
    };
    const stop = listenOnce({
      onInterim: (text) => { if (active(controller)) setQuestion(text); },
      onFinal: (text) => {
        if (!active(controller) || fallbackStarted) return;
        const q = stripWake(text).trim();
        if (!q) {
          finishVoice(controller);
          setState("idle");
          return;
        }
        setQuestion(q);
        setState("asking");
        run(() => ask(recipeId, q), { voice: true }, controller);
      },
      onError: (code) => {
        if (!active(controller)) return;
        if (SERVICE_DOWN.has(code)) liveVoiceBroken = true;
        else setError(MIC_ERRORS[code] || "Mic se sun nahi paaye, dobara try kijiye.");
      },
      onEnd: (gotText) => {
        if (!active(controller) || fallbackStarted) return;
        stopRef.current = null;
        if (gotText) return;
        if (liveVoiceBroken) fallback();
        else {
          finishVoice(controller);
          setState("idle");
        }
      },
    });
    if (!stop) fallback();
    else if (active(controller) && !fallbackStarted) stopRef.current = stop;
  }

  function toggleMic() {
    if (micBusy) return;
    if (state === "hearing" || state === "recording") {
      stopRef.current?.();
      return;
    }
    if (state !== "idle" || operation.current) return;
    setNote("");
    setError("");
    const controller = new AbortController();
    operation.current = controller;
    onVoiceStart?.();
    if (CAN_LISTEN && !liveVoiceBroken) listenLive(controller);
    else recordAndUpload(controller);
  }

  const status = {
    asking: "Dadi ka video dekh rahe hain…",
    requesting: "Mic permission…",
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
          disabled={micBusy || (state !== "idle" && !micOn)}
        >
          {micOn ? "⏹" : "🎤"}
        </button>
        <button className="primary" disabled={state !== "idle" || !question.trim()}>Poocho</button>
      </form>
      {micBusy && <p className="muted small">Hands-free chalu hai: mic button ki zaroorat nahi, bas “Dadi, …” boliye.</p>}
      {note && (state === "requesting" || state === "recording") && <p className="small" role="status">{note}</p>}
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
