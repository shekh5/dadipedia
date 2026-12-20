import test from "node:test";
import assert from "node:assert/strict";
import { clipWindow, createPlayer, hasVideoEvidence, isLaterReply } from "../src/playback.js";

function setup() {
  const state = {};
  const player = createPlayer(n => state.active = n, text => state.error = text);
  const video = {
    duration: 60, currentTime: 0, readyState: 1,
    play() { state.playing = true; return Promise.resolve(); },
    pause() { state.playing = false; },
    load() { state.loaded = true; },
  };
  return { video, player, state };
}

test("clamps both ends and rejects invalid or unreachable windows", () => {
  assert.deepEqual(clipWindow(-1, 70, 60), { start: 0, end: 60 });
  for (const start of [60, 80, Infinity, NaN]) assert.equal(clipWindow(start, 70, 60), null);
  const { player, video, state } = setup();
  player.play(video, 90, 100, 4);
  assert.ok(state.error);
  assert.equal(state.playing, false);
});

test("metadata, single lead-in, programmatic seek and accurate auto-stop", () => {
  const { player, video, state } = setup();
  video.readyState = 0;
  player.play(video, 54.1, 66, 3);
  assert.equal(video.currentTime, 0);
  video.readyState = 1;
  player.loaded(video);
  assert.equal(video.currentTime, 54.1);
  player.seeked(video, []);
  assert.equal(state.active, 3);
  video.currentTime = 60;
  player.tick(video);
  assert.equal(state.playing, false);
  player.play(video, 2, 8, 1);
  video.currentTime = 8.2;
  player.tick(video);
  assert.equal(video.currentTime, 8);
});

test("scrubbing to a boundary changes highlight and cancels stale auto-stop", () => {
  const { player, video, state } = setup();
  player.play(video, 1, 5, 1);
  video.currentTime = 10;
  player.seeking(video);
  player.tick(video); // Chrome fires a timeupdate before seeked
  assert.equal(video.currentTime, 10);
  player.seeked(video, [{ n: 1, start: 0, end: 10 }, { n: 2, start: 10, end: 20 }]);
  player.tick(video);
  assert.equal(state.active, 2);
  assert.equal(state.playing, true);
});

test("blocked autoplay surfaces an error and replay seeks again", async () => {
  const { player, video, state } = setup();
  const play = video.play;
  video.play = () => Promise.reject(new Error("blocked"));
  player.play(video, 3, 7, 1);
  await Promise.resolve();
  assert.ok(state.error);
  player.seeking(video);
  player.seeked(video, []);
  player.seeked(video, []); // Rapid previous seeks can deliver an extra completion.
  player.loaded(video);
  assert.ok(state.error);
  video.play = play;
  video.currentTime = 0;
  player.replay(video);
  assert.equal(state.error, "");
  assert.equal(video.currentTime, 3);
  assert.equal(state.playing, true);
});

test("retries after CORS fallback, surfaces persistent errors and reloads", () => {
  const { player, video, state } = setup();
  player.play(video, 10, 15, 1);
  player.mediaError(true);
  video.currentTime = 0;
  player.loaded(video);
  assert.equal(video.currentTime, 10);
  player.mediaError(false);
  assert.ok(state.error);
  video.error = {};
  player.replay(video);
  assert.equal(state.loaded, true);
});

test("refusals and later replies are not video citations", () => {
  assert.equal(isLaterReply({ reason: "Dadi ne baad mein bataya: ek katori" }), true);
  assert.equal(isLaterReply({ reason: "Dadi ne bola" }), false);
  assert.equal(hasVideoEvidence({ grounded: false }), false);
  assert.equal(hasVideoEvidence({ evidence: "later", evidence_time: null }), false);
  assert.equal(hasVideoEvidence({ evidence: "spoken", evidence_time: 0 }), true);
  assert.equal(hasVideoEvidence({ grounded: true }), true); // legacy backend mock
});

test("microphone start cancels queued and running clips without losing replay", () => {
  const { player, video, state } = setup();
  video.readyState = 0;
  player.play(video, 2, 8, 1);
  player.cancel(video);
  video.readyState = 1;
  player.loaded(video);
  assert.equal(state.playing, false);
  player.replay(video);
  assert.equal(state.playing, true);
  player.cancel(video);
  video.currentTime = 10;
  player.tick(video);
  assert.equal(state.playing, false);
  assert.equal(video.currentTime, 10);
});
