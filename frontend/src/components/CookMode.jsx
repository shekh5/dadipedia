import { useEffect, useRef, useState } from "react";
import AskBox from "./AskBox.jsx";
import { Badge, fmt } from "./ui.jsx";

const LEAD_IN = 1; // seconds before the clip, so the key words aren't cut

export default function CookMode({ recipe }) {
  const videoRef = useRef(null);
  const stopAt = useRef(null);
  const [activeStep, setActiveStep] = useState(null);
  const [answer, setAnswer] = useState(null);

  // Pause when the clip's end is reached.
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    const onTime = () => {
      if (stopAt.current !== null && v.currentTime >= stopAt.current) {
        v.pause();
        stopAt.current = null;
      }
    };
    v.addEventListener("timeupdate", onTime);
    return () => v.removeEventListener("timeupdate", onTime);
  }, []);

  function playClip(start, end, stepN) {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = Math.max(0, start - LEAD_IN);
    stopAt.current = end;
    if (stepN) setActiveStep(stepN);
    v.play().catch(() => {}); // autoplay can be blocked until the user taps; the tap itself counts
    v.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function onAnswer(a) {
    setAnswer(a);
    playClip(a.start, a.end, a.step_n);
  }

  const flagsFor = (n) => (recipe.flags || []).filter((f) => f.step_n === n);

  return (
    <div className="cook">
      <div className="player">
        {recipe.video_url ? (
          <video ref={videoRef} src={recipe.video_url} controls playsInline preload="auto" />
        ) : (
          <div className="novideo">Mock mode: upload page se video chuniye ya VITE_MOCK_VIDEO_URL set kijiye</div>
        )}
      </div>

      <AskBox recipeId={recipe.recipe_id} onAnswer={onAnswer} />

      {answer && (
        <div className="card answer" aria-live="polite">
          {answer.question && <p className="muted">“{answer.question}”</p>}
          <p className="answer-text">{answer.answer}</p>
          <button className="ghost" onClick={() => playClip(answer.start, answer.end, answer.step_n)}>
            ▶ Step {answer.step_n} · {fmt(answer.start)}–{fmt(answer.end)} phir se dekho
          </button>
        </div>
      )}

      <h2 className="section-title">{recipe.title}</h2>
      {recipe.agent_source === "fallback" && (
        <p className="muted small">Bedrock abhi available nahi; ye steps rule-based fallback se bane hain.</p>
      )}

      <ol className="steps">
        {recipe.steps.map((s) => (
          <li key={s.n} className={`step ${activeStep === s.n ? "active" : ""}`}>
            <button className="step-main" onClick={() => playClip(s.start, s.end, s.n)}>
              <span className="step-n">{s.n}</span>
              <span className="step-body">
                <span className="step-title">{s.title}</span>
                <span className="quote">“{s.dadi_quote}”</span>
                <span className="muted small">▶ {fmt(s.start)}–{fmt(s.end)}</span>
              </span>
            </button>
            {(s.look_for?.length > 0 || flagsFor(s.n).length > 0) && (
              <div className="step-extra">
                {s.look_for?.map((c) => <span key={c} className="chip">👀 {c}</span>)}
                {flagsFor(s.n).map((f, i) => (
                  <Badge key={i} flag={f} onPlay={() => playClip(f.time, f.time + 6, f.step_n)} />
                ))}
              </div>
            )}
          </li>
        ))}
      </ol>

      <AndaazSummary flags={recipe.flags || []} onPlay={playClip} />
      <AskDadi questions={recipe.ask_dadi || []} title={recipe.title} />
    </div>
  );
}

function AndaazSummary({ flags, onPlay }) {
  if (!flags.length) return null;
  return (
    <section className="card">
      <h3>Andaaz flags</h3>
      <p className="muted small">Said = Dadi ne bataya · Estimated = hamara andaaz, wajah ke saath · Missing = Dadi se poochna hai</p>
      <ul className="flags">
        {flags.map((f, i) => (
          <li key={i}>
            <Badge flag={f} onPlay={() => onPlay(f.time, f.time + 6, f.step_n)} />
            {f.reason && <span className="muted small"> {f.reason}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function AskDadi({ questions, title }) {
  const [copied, setCopied] = useState(false);
  if (!questions.length) return null;
  const text = `Dadi, ${title} ke liye kuch sawaal:\n` + questions.map((q, i) => `${i + 1}. ${q}`).join("\n");
  async function copy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }
  return (
    <section className="card">
      <h3>Dadi se poochiye</h3>
      <ol className="askdadi">{questions.map((q) => <li key={q}>{q}</li>)}</ol>
      <div className="row">
        <button className="primary" onClick={copy}>{copied ? "Copied ✓" : "Copy"}</button>
        <a className="button whatsapp" href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">
          WhatsApp pe bhejo
        </a>
      </div>
    </section>
  );
}
