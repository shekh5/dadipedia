import { useEffect, useRef, useState } from "react";
import { dadiAnswer, getRecipe } from "../api.js";
import { recordAudio } from "../hooks.js";

// The page Dadi opens from WhatsApp: big text, one question at a time, answer by voice or typing.
export default function DadiPage({ id }) {
  const [recipe, setRecipe] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getRecipe(id).then(setRecipe).catch((e) => setError(e.message));
  }, [id]);

  if (!recipe) return <div className="card">{error ? <p className="error">{error}</p> : <p>Load ho raha hai…</p>}</div>;

  const open = recipe.ask_dadi || [];
  const done = recipe.dadi_answers || [];
  return (
    <div className="dadi-page">
      <div className="card dadi-hero">
        <h1>Namaste Dadi 🙏</h1>
        <p>
          Aapki <b>{recipe.title}</b> ki video sabne dekhi! Kuch cheezein samajh nahi aayi. Mic dabakar bol dijiye, ya likh dijiye.
        </p>
      </div>
      {open.map((q) => (
        <Question key={q} id={id} question={q} onDone={setRecipe} />
      ))}
      {!open.length && <div className="card"><h2>Bas, sab ho gaya! Shukriya Dadi ❤️</h2></div>}
      {done.length > 0 && (
        <div className="card">
          <h3>Aapke jawab</h3>
          <ul className="dadi-answers">
            {done.map((a) => (
              <li key={a.question}>
                <span className="muted">{a.question}</span>
                <span>✓ “{a.answer}”{a.value && <> → <b>{a.value}</b></>}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <a className="button ghost" href={`#/r/${id}`}>← Recipe pe wapas</a>
    </div>
  );
}

function Question({ id, question, onDone }) {
  const [text, setText] = useState("");
  const [state, setState] = useState("idle"); // idle | recording | sending
  const [rec, setRec] = useState(null);
  const [error, setError] = useState("");
  const recording = useRef(null);
  useEffect(() => () => recording.current?.abort(), []);

  async function send(payload) {
    setState("sending");
    setError("");
    try {
      onDone(await dadiAnswer(id, question, payload));
    } catch (e) {
      setError(/501|not wired/i.test(e.message) ? "Awaaz abhi nahi chal rahi, likh dijiye." : e.message);
      setState("idle");
    }
  }

  async function toggleMic() {
    if (state === "recording") return rec?.stop();
    if (state !== "idle") return;
    setState("requesting");
    setError("");
    const controller = new AbortController();
    recording.current = controller;
    try {
      const r = await recordAudio(20000, controller.signal);
      setRec(r);
      setState("recording");
      const blob = await r.done;
      controller.signal.throwIfAborted();
      await send({ blob });
    } catch (error) {
      if (!controller.signal.aborted) setError(error.message.includes("WebM") ? error.message : "Mic nahi mila. Likh dijiye.");
      setState("idle");
    } finally {
      recording.current = null;
    }
  }

  return (
    <div className="card dadi-q">
      <p className="dadi-question">{question}</p>
      <button className={`dadi-mic ${state === "recording" ? "on" : ""}`} onClick={toggleMic} disabled={state === "sending" || state === "requesting"}>
        {state === "recording" ? "⏹ Bas, ho gaya" : state === "sending" ? "Sun rahe hain…" : state === "requesting" ? "Mic permission…" : "🎤 Bolkar batao"}
      </button>
      <form className="row" onSubmit={(e) => { e.preventDefault(); if (text.trim()) send({ text: text.trim() }); }}>
        <input aria-label={`Answer: ${question}`} value={text} onChange={(e) => setText(e.target.value)} placeholder="ya yahan likho, jaise: ek katori" disabled={state !== "idle"} />
        <button className="primary" disabled={state !== "idle" || !text.trim()}>Bhejo</button>
      </form>
      {error && <p className="error">{error}</p>}
    </div>
  );
}
