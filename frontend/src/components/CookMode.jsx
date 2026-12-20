import { useCallback, useEffect, useRef, useState } from "react";
import AskBox from "./AskBox.jsx";
import { Badge, fmt } from "./ui.jsx";
import { ask, LANGS, translateRecipe, USE_MOCK } from "../api.js";
import { useThumbnails, useTimers } from "../hooks.js";
import { createPlayer, hasVideoEvidence, isLaterReply } from "../playback.js";
import { scaleValue, SERVINGS } from "../scale.js";
import { CAN_LISTEN, CAN_SPEAK, chime, parseUtterance, speak, startListening, stopSpeaking } from "../speech.js";

const READY_CLIP = 10; // "what ready looks like" = the last seconds of the step

export default function CookMode({ recipe, onChange }) {
  const videoRef = useRef(null);
  const clipGeneration = useRef(0);
  const [activeStep, setActiveStep] = useState(null);
  const [playError, setPlayError] = useState("");
  const [player] = useState(() => createPlayer(setActiveStep, setPlayError));
  const [answer, setAnswer] = useState(null);
  const [factor, setFactor] = useState(1);
  const [lang, setLang] = useState("");
  const [translated, setTranslated] = useState(null);
  const [langState, setLangState] = useState("");
  const [handsFree, setHandsFree] = useState(false);
  const [voiceOn, setVoiceOn] = useState(false); // read answers aloud (always on in hands-free)
  const [listenState, setListenState] = useState("off");
  const [heard, setHeard] = useState("");
  const [alerts, setAlerts] = useState([]); // timer "check karo" banners
  // CORS mode lets us draw frames (thumbnails). Both <video>s must use the same mode, or the browser
  // reuses a non-CORS cached copy and blocks the thumbnails. Origin not in S3 CORS -> plain playback.
  const [cors, setCors] = useState(true);

  const view = (lang && translated) || recipe; // text in the chosen language; times are the same
  const stepByN = (n) => recipe.steps.find((s) => s.n === n);

  // ---------- video clips ----------
  const playClip = useCallback((start, end, stepN) => {
    clipGeneration.current += 1;
    const v = videoRef.current;
    player.play(v, start, end, stepN);
    v?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [player]);

  const talk = (text) => (handsFree || voiceOn ? speak(text) : Promise.resolve());

  // ---------- answers ----------
  // Asked by voice -> answered by voice: speak first, then play Dadi's clip (never both at once).
  async function showAnswer(a, { voice = false } = {}) {
    const generation = ++clipGeneration.current;
    setAnswer(a);
    if (a.step_n && hasVideoEvidence(a)) setActiveStep(a.step_n);
    if (a.grounded === false) onChange?.(); // the question was added to Ask Dadi: refresh the list
    if (voice || handsFree || voiceOn) player.cancel(videoRef.current);
    await (voice ? speak(a.answer) : talk(a.answer));
    if (generation === clipGeneration.current && hasVideoEvidence(a)) playClip(a.start, a.end, a.step_n);
  }

  // Mic is about to listen: silence the video and our own voice so only the cook is heard.
  function quietForMic() {
    clipGeneration.current += 1;
    player.cancel(videoRef.current);
    stopSpeaking();
  }

  async function askText(text) {
    setAnswer({ question: text, answer: "Dadi ka video dekh rahe hain…", pending: true });
    try {
      await showAnswer(await ask(recipe.recipe_id, text));
    } catch (err) {
      setAnswer({ question: text, answer: err.message, error: true });
      talk("Maaf kijiye, abhi jawab nahi mila.");
    }
  }

  // ---------- steps ----------
  async function goToStep(n) {
    const s = stepByN(n);
    if (!s) return talk(n > recipe.steps.length ? "Ye aakhri step tha. Halwa taiyaar!" : "Ye pehla step hai.");
    setActiveStep(n);
    const vs = view.steps.find((x) => x.n === n) || s;
    await talk(`Step ${n}. ${vs.title}`);
    playClip(s.start, Math.min(s.end, s.start + 15), n);
  }

  // ---------- timers ----------
  const timers = useTimers((n) => {
    const s = stepByN(n);
    const vs = view.steps.find((x) => x.n === n) || s;
    chime();
    setAlerts((a) => [...a.filter((x) => x !== n), n]);
    speak(`Step ${n} ka time ho gaya. Check karo: ${(vs?.look_for || []).slice(0, 2).join(", ") || vs?.title}`);
  });

  function readyClip(n) {
    const s = stepByN(n);
    if (s) playClip(Math.max(s.start, s.end - READY_CLIP), s.end, n);
  }

  function startTimer(n) {
    const s = stepByN(n);
    if (!s?.timer) return talk("Is step ka timer nahi hai.");
    timers.start(n, s.timer.low);
    setAlerts((a) => a.filter((x) => x !== n));
    talk(`Step ${n} ka timer ${s.timer.low} minute ka laga diya.`);
  }

  // ---------- hands-free ----------
  const handlers = useRef({});
  handlers.current = { askText, goToStep, startTimer, playClip, activeStep, quietForMic };

  useEffect(() => {
    if (!handsFree) return undefined;
    const stop = startListening({
      onState: setListenState,
      onText: (text) => {
        const cmd = parseUtterance(text);
        setHeard(text);
        if (!cmd) return; // no "Dadi" in front: probably the video talking
        const h = handlers.current;
        const cur = h.activeStep || 0;
        const v = videoRef.current;
        if (cmd.kind === "wake" || cmd.kind === "question") h.quietForMic(); // hear the cook, not the video
        if (cmd.kind === "wake") speak("Haan beta, poochho.");
        else if (cmd.kind === "next") h.goToStep(cur + 1);
        else if (cmd.kind === "prev") h.goToStep(Math.max(1, cur - 1));
        else if (cmd.kind === "repeat") h.goToStep(cur || 1);
        else if (cmd.kind === "stop") h.quietForMic();
        else if (cmd.kind === "play") v?.play().catch(() => setPlayError("Video play nahi hua. Dobara koshish karein."));
        else if (cmd.kind === "timer") h.startTimer(cur || 1);
        else if (cmd.kind === "question") h.askText(cmd.text);
      },
    });
    speak("Hands-free shuru. Dadi bolkar poochiye, jaise: Dadi, agla step.");
    return () => { stop(); setListenState("off"); };
  }, [handsFree]);

  // ---------- language ----------
  useEffect(() => {
    if (!lang) { setTranslated(null); return undefined; }
    let stale = false;
    setLangState("loading");
    translateRecipe(recipe.recipe_id, lang)
      .then((t) => { if (!stale) { setTranslated(t); setLangState(""); } })
      .catch((e) => { if (!stale) { setLangState(`Translation abhi nahi ho paya: ${e.message}`); setLang(""); } });
    return () => { stale = true; };
  }, [lang, recipe]);

  // ---------- thumbnails ----------
  const thumbs = useThumbnails(cors ? recipe.video_url : "", recipe.steps.map((s) => ({ n: s.n, t: Math.min(s.start + 3, s.end - 0.5) })));

  // Translations keep the original flag order but translate the reason.
  const flags = (view.flags || []).map((f, i) => ({ ...f, later: isLaterReply(recipe.flags[i]) }));
  const flagsFor = (n) => flags.filter((f) => f.step_n === n);
  const scaled = (f) => ({ ...f, value: f.label === "missing" ? f.value : scaleValue(f.value, factor) });

  return (
    <div className="cook">
      {USE_MOCK && <p className="muted small demo-note">Demo recipe and answers · Selected video stays on this device.</p>}
      <div className={recipe.video_url ? "player" : "player player-empty"}>
        {recipe.video_url ? (
          <video
            key={cors ? "cors" : "plain"}
            ref={videoRef}
            src={recipe.video_url}
            crossOrigin={cors ? "anonymous" : undefined}
            onLoadedMetadata={(e) => player.loaded(e.currentTarget)}
            onTimeUpdate={(e) => player.tick(e.currentTarget)}
            onSeeking={(e) => player.seeking(e.currentTarget)}
            onSeeked={(e) => player.seeked(e.currentTarget, recipe.steps)}
            onError={() => { player.mediaError(cors); if (cors) setCors(false); }}
            controls
            playsInline
            preload="auto"
          />
        ) : (
          <div className="novideo">
            <strong>Video available nahi hai</strong>
            <p>{USE_MOCK ? "Select a local MP4 to play with the predefined demo steps." : "Video load nahi hua. Recipe dobara kholiye ya naya video chuniye."}</p>
            <a className="button" href="#/new">Select Video</a>
          </div>
        )}
      </div>

      {playError && (
        <div className="card error" role="alert">
          {playError}{" "}
          {recipe.video_url && <button onClick={() => player.replay(videoRef.current)}>▶ Phir se chalao</button>}
        </div>
      )}

      <HandsFreeBar
        on={handsFree}
        setOn={setHandsFree}
        state={listenState}
        heard={heard}
        voiceOn={voiceOn}
        setVoiceOn={setVoiceOn}
      />

      {alerts.map((n) => {
        const vs = view.steps.find((x) => x.n === n);
        return (
          <div key={n} className="card alert" role="alert">
            <strong>⏰ Step {n} ka time ho gaya. Check karo!</strong>
            <span className="muted">{(vs?.look_for || []).join(" · ")}</span>
            <div className="row">
              <button className="primary" onClick={() => readyClip(n)}>▶ Ready kaisa dikhta hai</button>
              <button onClick={() => { timers.start(n, 2); setAlerts((a) => a.filter((x) => x !== n)); }}>+2 min</button>
              <button className="ghost" onClick={() => { timers.stop(n); setAlerts((a) => a.filter((x) => x !== n)); }}>Ho gaya ✓</button>
            </div>
          </div>
        );
      })}

      <AskBox recipeId={recipe.recipe_id} onAnswer={showAnswer} onVoiceStart={quietForMic} micBusy={handsFree} />

      {answer && <AnswerCard answer={answer} onPlay={playClip} onSpeak={() => speak(answer.answer)} />}

      <div className="toolbar">
        <h2 className="section-title">{view.title}</h2>
        <div className="row">
          <label className="inline">
            Kitna banana hai?
            <select value={factor} onChange={(e) => setFactor(Number(e.target.value))}>
              {SERVINGS.map(([f, label]) => <option key={f} value={f}>{label}</option>)}
            </select>
          </label>
          <label className="inline">
            Bhasha
            <select value={lang} onChange={(e) => { setLangState(""); setLang(e.target.value); }} disabled={langState === "loading"}>
              {LANGS.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
            </select>
          </label>
        </div>
      </div>
      {langState === "loading" && <p className="muted small">Translate ho raha hai (Bedrock)…</p>}
      {langState && langState !== "loading" && <p className="error small">{langState}</p>}
      {USE_MOCK && lang && <p className="muted small">Demo mode mein recipe text unchanged hai.</p>}
      {factor !== 1 && (
        <p className="muted small">
          Amounts ×{factor} kar diye. Said/estimated label wahi hai; "missing" missing hi rahega. Time thoda zyada lag sakta hai.
        </p>
      )}

      <ol className="steps">
        {view.steps.map((s) => {
          const t = timers.timers[s.n];
          const left = t && !t.fired ? Math.max(0, t.endAt - timers.now) : null;
          return (
            <li key={s.n} className={`step ${activeStep === s.n ? "active" : ""}`}>
              <button className="step-main" onClick={() => playClip(s.start, s.end, s.n)}>
                {thumbs[s.n] ? <img className="thumb" src={thumbs[s.n]} alt="" /> : <span className="step-n">{s.n}</span>}
                <span className="step-body">
                  <span className="step-title">{thumbs[s.n] && <span className="step-n small-n">{s.n}</span>}{s.title}</span>
                  <span className="quote">“{s.dadi_quote}”</span>
                  <span className="muted small">▶ {fmt(s.start)}–{fmt(s.end)}</span>
                </span>
              </button>
              <div className="step-extra">
                {s.timer && (
                  left !== null ? (
                    <button className="chip timer running" onClick={() => timers.stop(s.n)} title="Timer roko">
                      ⏱ {fmt(left / 1000)} ✕
                    </button>
                  ) : (
                    <button className={`chip timer ${s.timer.label}`} onClick={() => startTimer(s.n)} title={s.timer.reason || ""}>
                      ⏱ {s.timer.low === s.timer.high ? s.timer.low : `${s.timer.low}–${s.timer.high}`} min
                      {" "}<em>{s.timer.label === "said" ? "Dadi ne bola" : "andaaz"}</em> · Start
                    </button>
                  )
                )}
                {s.look_for?.map((c) => <span key={c} className="chip">👀 {c}</span>)}
                {flagsFor(s.n).map((f, i) => (
                  <Badge key={i} flag={scaled(f)} scaled={factor !== 1} onPlay={() => playClip(f.time, f.time + 6, f.step_n)} />
                ))}
              </div>
            </li>
          );
        })}
      </ol>

      <AndaazSummary flags={flags.map(scaled)} onPlay={playClip} />
      <AskDadi recipe={recipe} view={view} />
    </div>
  );
}

function HandsFreeBar({ on, setOn, state, heard, voiceOn, setVoiceOn }) {
  return (
    <div className={`card handsfree ${on ? "on" : ""}`}>
      <div className="row">
        <button className={on ? "primary" : ""} onClick={() => setOn(!on)} disabled={!CAN_LISTEN} aria-pressed={on}>
          🙌 Hands-free {on ? "ON" : "OFF"}
        </button>
        {CAN_SPEAK && !on && (
          <label className="voice-toggle">
            <input type="checkbox" role="switch" checked={voiceOn} onChange={(e) => setVoiceOn(e.target.checked)} />
            <span>Jawab bolke sunao</span>
          </label>
        )}
        {on && <span className={`listen-dot ${state === "on" ? "live" : ""}`} aria-hidden />}
      </div>
      {!CAN_LISTEN && <p className="muted small">Hands-free ke liye Chrome ya Edge kholiye. Tab tak 🎤 button chalega.</p>}
      {on && state === "denied" && <p className="error small">Mic ki permission dijiye (address bar mein 🔒).</p>}
      {on && state !== "denied" && (
        <p className="muted small">
          Haath gande hain? Boliye: <b>“Dadi, agla step”</b> · <b>“Dadi, pichla step”</b> · <b>“Dadi, dobara”</b> ·{" "}
          <b>“Dadi, ruko”</b> · <b>“Dadi, timer”</b> · ya <b>“Dadi, doodh kab daalun?”</b>
        </p>
      )}
      {on && heard && <p className="small heard">Suna: “{heard}”</p>}
    </div>
  );
}

function AnswerCard({ answer, onPlay, onSpeak }) {
  const cls = answer.error ? "error-card" : answer.grounded === false ? "refused" : "";
  return (
    <div className={`card answer ${cls}`} aria-live="polite">
      {answer.question && <p className="muted">“{answer.question}”</p>}
      <p className="answer-text">{answer.answer}</p>
      {answer.evidence && (hasVideoEvidence(answer) ? (
        <button className="evidence" onClick={() => onPlay(answer.evidence_time, answer.evidence_time + 8, answer.step_n)}>
          📍 {answer.evidence}
        </button>
      ) : <p className="muted small">{answer.evidence}</p>)}
      {answer.grounded === false && (
        <p className="small">🙏 Video mein jawab nahi mila. Dadi se pooch sakte hain.</p>
      )}
      <div className="row">
        {hasVideoEvidence(answer) && (
          <button className="ghost" onClick={() => onPlay(answer.start, answer.end, answer.step_n)}>
            ▶ Step {answer.step_n} · {fmt(answer.start)}–{fmt(answer.end)} phir se dekho
          </button>
        )}
        {CAN_SPEAK && !answer.pending && <button className="ghost" onClick={onSpeak} aria-label="read aloud">🔊</button>}
      </div>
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

function AskDadi({ recipe, view }) {
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState("");
  const questions = recipe.ask_dadi || [];
  const answers = recipe.dadi_answers || [];
  if (!questions.length && !answers.length) return null;
  const link = `${window.location.origin}${window.location.pathname}#/r/${recipe.recipe_id}/dadi`;
  const text = `Dadi, ${recipe.title} ke liye kuch sawaal 🙏\n`
    + questions.map((q, i) => `${i + 1}. ${q}`).join("\n")
    + `\n\nYahan bolke jawab do: ${link}`;
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopyError("");
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopyError("Copy nahi hua. WhatsApp link ya browser ka address copy karein.");
    }
  }
  return (
    <section className="card askdadi-card">
      <h3>Dadi se poochiye</h3>
      {questions.length > 0 ? (
        <>
          <ol className="askdadi">{(view.ask_dadi?.length === questions.length ? view.ask_dadi : questions).map((q) => <li key={q}>{q}</li>)}</ol>
          <div className="row">
            <a className="button whatsapp" href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">
              WhatsApp pe Dadi ko bhejo
            </a>
            <button onClick={copy}>{copied ? "Copied ✓" : "Copy"}</button>
            <a className="button ghost" href={`#/r/${recipe.recipe_id}/dadi`}>Dadi ka page kholo ↗</a>
          </div>
          {copyError && <p className="error" role="alert">{copyError}</p>}
        </>
      ) : (
        <p className="muted">Saare sawaalon ke jawab mil gaye. 🙏</p>
      )}
      {answers.length > 0 && (
        <>
          <h4>Dadi ke jawab</h4>
          <ul className="dadi-answers">
            {answers.map((a) => (
              <li key={a.question}>
                <span className="muted small">{a.question}</span>
                <span>🗣️ “{a.answer}” {a.value && <b className="badge said">Said · {a.value}</b>}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
