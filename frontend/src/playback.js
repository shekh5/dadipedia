// API clip starts already include any lead-in. A direct step starts at its boundary.
export function clipWindow(start, end, duration) {
  if (![start, end, duration].every(Number.isFinite)) return null;
  const from = Math.max(0, start);
  const to = Math.min(duration, end);
  return from < to ? { start: from, end: to } : null;
}

export function hasVideoEvidence(answer) {
  // Replies supplied after recording have text evidence but no video timestamp.
  return answer.grounded !== false && !answer.error && !answer.pending &&
    (!answer.evidence || Number.isFinite(answer.evidence_time));
}

export function isLaterReply(flag) {
  return Boolean(flag?.reason?.startsWith("Dadi ne baad mein bataya"));
}

export function createPlayer(setActive, setError) {
  let last = null;
  let playing = null;
  let pending = false;
  let ownSeek = null;
  let playFailed = false;

  function play(video, start, end, step) {
    last = { start, end, step };
    playing = null;
    ownSeek = null;
    pending = false;
    playFailed = false;
    setError("");
    if (!video) return setError("Video nahi mila. Pehle video chuniye.");
    if (video.error) {
      pending = true;
      video.load();
      return;
    }
    if (video.readyState === 0) {
      pending = true;
      return;
    }
    const clip = clipWindow(start, end, video.duration);
    if (!clip) {
      video.pause();
      return setError("Ye clip video ki duration ke bahar hai.");
    }
    playing = clip;
    setActive(step);
    function failed() {
      if (playing !== clip) return; // a newer click superseded this request
      playing = null;
      playFailed = true;
      // A rejected play() can arrive before the asynchronous programmatic seek.
      // Keep the recovery action available even if multiple seek events arrive.
      setError("Video play nahi hua. Dobara koshish karein.");
    }
    try {
      ownSeek = clip.start;
      video.currentTime = clip.start;
      video.play().catch(failed);
    } catch {
      failed();
    }
  }

  function replay(video) {
    if (last) play(video, last.start, last.end, last.step);
    else video?.load();
  }

  return {
    play, replay,
    cancel(video) {
      playing = null;
      pending = false;
      ownSeek = null;
      video?.pause();
    },
    loaded(video) {
      if (pending) replay(video);
      else if (!playFailed) setError("");
    },
    mediaError(fallback) {
      pending = fallback && Boolean(playing || pending);
      playing = null;
      ownSeek = null;
      if (!fallback) setError("Video load nahi hua. Dobara koshish karein.");
    },
    seeking(video) {
      // Browsers can fire timeupdate for the new position before seeked.
      if (ownSeek === null || Math.abs(video.currentTime - ownSeek) >= 0.25) {
        playing = null;
        ownSeek = null;
      }
    },
    seeked(video, steps) {
      const t = video.currentTime;
      const requested = ownSeek !== null && Math.abs(t - ownSeek) < 0.25;
      ownSeek = null;
      if (requested) return;
      playing = null; // a manual seek cancels the previous clip's stop point
      if (!playFailed) setError("");
      setActive(steps.find(s => s.start <= t && t < s.end)?.n ?? null);
    },
    tick(video) {
      if (playing && !video.seeking && video.currentTime >= playing.end) {
        const end = playing.end;
        playing = null;
        video.pause();
        // timeupdate can arrive late, especially at high playback rates.
        if (video.currentTime > end && end < video.duration) {
          ownSeek = end;
          video.currentTime = end;
        }
      }
    },
  };
}
