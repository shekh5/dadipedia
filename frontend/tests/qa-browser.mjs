import { spawn } from "node:child_process";
import { mkdir, mkdtemp, writeFile, readFile, rm } from "node:fs/promises";
import { existsSync } from "node:fs";
import { createServer } from "node:http";
import path from "node:path";
import { encodeFrames, makeMp4 } from "./media-fixture.mjs";

const root = path.resolve(".");
const artifacts = path.resolve(process.env.QA_OUT || "docs/qa-artifacts");
const mock = JSON.parse(await readFile("frontend/src/mock/recipe_demo.json", "utf8"));
const chromePath = process.env.QA_CHROME || ["C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(existsSync);
if (!chromePath) throw new Error("Set QA_CHROME to your Chromium executable");
await mkdir(artifacts, { recursive: true });
const profile = await mkdtemp(path.join(root, ".venv/qa-profile-"));
const results = [];
const consoleEvents = [];
const network = [];
let media, longMedia, shortMedia;
const recipe = structuredClone(mock);
recipe.steps[1].timer = { low: 1, high: 1, label: "said", reason: "Synthetic timer" };
let apiState = "ready";
let uploadFail = true;
let uploaded = false;
let uploadedTitle = "";
let audioUploaded = false;
let processingPolls = 0;
let origin;

function json(res, data, status = 200) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(data));
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const server = createServer(async (req, res) => {
  const pathname = new URL(req.url, "http://localhost").pathname;
  try {
    if (["/media.mp4", "/long.mp4", "/short.mp4"].includes(pathname) && media) {
      const content = pathname === "/long.mp4" ? longMedia : pathname === "/short.mp4" ? shortMedia : media;
      const range = req.headers.range?.match(/^bytes=(\d+)-(\d*)/);
      const start = range ? Number(range[1]) : 0;
      const end = range && range[2] ? Math.min(Number(range[2]), content.length - 1) : content.length - 1;
      const headers = { "Content-Type": "video/mp4", "Accept-Ranges": "bytes", "Content-Length": end-start+1 };
      if (range) headers["Content-Range"] = `bytes ${start}-${end}/${content.length}`;
      res.writeHead(range ? 206 : 200, headers);
      return res.end(content.subarray(start, end + 1));
    }
    if (pathname.startsWith("/qa-api/")) {
      const route = pathname.slice(7);
      const body = [];
      for await (const chunk of req) body.push(chunk);
      const data = body.length && req.headers["content-type"]?.includes("application/json")
        ? JSON.parse(Buffer.concat(body).toString()) : null;
      if (route === "/recipes" && req.method === "GET") {
        await sleep(apiState === "loading" ? 1300 : 350);
        if (apiState === "error") return json(res, { detail: "Simulated library failure" }, 503);
        return json(res, apiState === "empty" ? [] : Array.from({length: 4}, (_,i) => ({
          recipe_id: i ? "r_other" + i : recipe.recipe_id, title: i ? "Recipe " + i : recipe.title,
          status: "ready", step_count: 5, video_url: origin + "/media.mp4", cover_time: 10, open_questions: 3,
        })));
      }
      if (route === "/recipes" && req.method === "POST") {
        uploaded = false;
        uploadedTitle = data.title;
        return json(res, { recipe_id: "r_uploaded", upload_url: origin + "/qa-api/put" });
      }
      if (route === "/put") {
        await sleep(300);
        if (uploadFail) { uploadFail = false; return json(res, {}, 500); }
        uploaded = req.headers["content-type"] === "video/mp4" && Buffer.concat(body).equals(media);
        return json(res, {});
      }
      if (route === "/audio-url") return json(res, { audio_key: "questions/local.webm", upload_url: origin + "/qa-api/audio-put" });
      if (route === "/audio-put") {
        audioUploaded = req.headers["content-type"] === "audio/webm" && Buffer.concat(body).length > 0;
        return json(res, {}, audioUploaded ? 200 : 400);
      }
      if (route.endsWith("/process")) {
        if (!uploaded) return json(res, { detail: "Missing uploaded bytes" }, 400);
        processingPolls = 0;
        return json(res, { status: "transcribing" });
      }
      if (route.endsWith("/translate")) {
        await sleep(250);
        if (apiState === "translation-error") return json(res, { detail: "Simulated translation error" }, 503);
        return json(res, { ...recipe, title: "Translated recipe", video_url: origin + "/media.mp4" });
      }
      if (route.endsWith("/ask")) {
        await sleep(350);
        if (data.question === "error") return json(res, { detail: "Simulated QA error" }, 503);
        if (data.question === "later") return json(res, { grounded: true, answer: "Later answer", evidence: "Dadi ne baad mein bataya", evidence_time: null, step_n: 2, start: 28.5, end: 40 });
        if (data.question === "unsupported") return json(res, { grounded: false, answer: "Ask Dadi", step_n: 1, start: 0, end: 0 });
        return json(res, { grounded: true, answer: "Controlled answer", evidence: "Synthetic evidence", evidence_time: 55, step_n: 3, start: 54, end: 60 });
      }
      if (route.endsWith("/dadi-answer")) return json(res, { ...recipe, ask_dadi: [], dadi_answers: [{question: data.question, answer: data.text || "voice", value: "1 cup"}] });
      if (route.startsWith("/recipes/")) {
        const id = route.split("/")[2];
        if (id === "missing") return json(res, { detail: "Recipe not found" }, 404);
        if (id === "empty-steps") return json(res, { ...recipe, steps: [] });
        if (id === "failed") return json(res, { ...recipe, status: "failed" });
        if (id === "r_uploaded" && processingPolls++ < 2) return json(res, { ...recipe, status: "transcribing" });
        return json(res, { ...recipe, recipe_id: id, title:id==="r_uploaded" ? uploadedTitle : recipe.title,
          video_url: origin + (id==="missing-media" ? "/broken.mp4" : "/media.mp4") });
      }
      return json(res, {detail: "Unexpected test route"}, 404);
    }
    const [, mode, ...rest] = pathname.split("/");
    if (pathname === "/favicon.ico") { res.writeHead(204); return res.end(); }
    if (!["mock", "api"].includes(mode)) { res.writeHead(404); return res.end(); }
    const relative = rest.join("/") || "index.html";
    if (!/^(index\.html|assets\/[\w.-]+)$/.test(relative)) { res.writeHead(404); return res.end(); }
    const file = await readFile(path.join(".venv", "qa-" + mode, relative));
    res.writeHead(200, {"Content-Type": relative.endsWith(".js") ? "text/javascript" : relative.endsWith(".css") ? "text/css" : "text/html"});
    res.end(relative === "index.html" ? file.toString().replaceAll('"/assets/', '"/' + mode + '/assets/') : file);
  } catch (error) {
    json(res, { detail: String(error) }, 500);
  }
});
await new Promise(r => server.listen(0, "127.0.0.1", r));
origin = "http://127.0.0.1:" + server.address().port;
const chrome = spawn(chromePath, ["--headless", "--no-first-run", "--disable-background-networking",
  "--no-default-browser-check", "--mute-audio", "--remote-debugging-pipe", "--disable-sync",
  "--user-data-dir=" + profile, "--disable-features=Translate", "--use-fake-device-for-media-stream",
  "--use-fake-ui-for-media-stream"], { stdio: ["ignore","ignore","ignore","pipe","pipe"], windowsHide: true });
let buffer = "", id = 0, sessionId;
const pending = new Map();
chrome.stdio[4].setEncoding("utf8").on("data", chunk => {
  buffer += chunk;
  let boundary;
  while ((boundary = buffer.indexOf("\0")) >= 0) {
    const event = JSON.parse(buffer.slice(0, boundary));
    buffer = buffer.slice(boundary + 1);
    if (event.id) {
      const resolve = pending.get(event.id);
      pending.delete(event.id);
      resolve?.(event);
    } else if (event.method === "Runtime.exceptionThrown") consoleEvents.push({ type: "exception", text: event.params.exceptionDetails.text });
    else if (event.method === "Runtime.consoleAPICalled" && ["error","warning"].includes(event.params.type)) {
      consoleEvents.push({ type: event.params.type, text: event.params.args.map(a => a.value ?? a.description).join(" ") });
    } else if (event.method === "Network.responseReceived" && event.params.response.status >= 400) {
      network.push({ status: event.params.response.status, path: new URL(event.params.response.url).pathname });
    } else if (event.method === "Network.loadingFailed") network.push({ error: event.params.errorText, canceled: event.params.canceled });
  }
});

async function cmd(method, params = {}) {
  const message = { id: ++id, method, params, sessionId };
  const response = await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => { pending.delete(message.id); reject(new Error("CDP timeout " + method)); }, 30000);
    pending.set(message.id, result => { clearTimeout(timeout); resolve(result); });
    chrome.stdio[3].write(JSON.stringify(message) + "\0");
  });
  if (response.error) throw new Error(response.error.message);
  return response.result;
}
async function evaluate(fn, args = []) {
  const r = await cmd("Runtime.evaluate", { expression: `(${fn.toString()})(...${JSON.stringify(args)})`,
    awaitPromise: true, returnByValue: true, userGesture: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
async function test(name, fn, args = []) {
  try {
    const detail = await evaluate(fn, args);
    results.push({ name, status: "PASS", detail });
    console.log("PASS", name);
  } catch (error) {
    results.push({ name, status: "FAIL", detail: error.message });
    console.log("FAIL", name, error.message.split("\n")[0]);
  }
}
let navigation = 0;
async function navigate(mode, hash = "#/") {
  // Changing the query forces a fresh document even across hash routes.
  await cmd("Page.navigate", { url: origin + "/" + mode + "/?qa=" + ++navigation + hash });
  await sleep(650);
}
async function screenshot(name, width, height) {
  await cmd("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await evaluate(() => window.scrollTo(0, 0));
  await sleep(300);
  const {data} = await cmd("Page.captureScreenshot", {format: "png", captureBeyondViewport: false});
  await writeFile(path.join(artifacts, name + ".png"), Buffer.from(data, "base64"));
}

// Install controllable speech and clipboard doubles before React imports speech.js.
function browserHelpers() {
  window.$ = s => document.querySelector(s);
  window.all = s => [...document.querySelectorAll(s)];
  window.wait = ms => new Promise(r => setTimeout(r, ms));
  window.check = (condition, message) => { if (!condition) throw new Error(message); };
  window.until = async (predicate, message, timeout = 6000) => {
    const end = Date.now() + timeout;
    while (Date.now() < end) { if (predicate()) return; await wait(50); }
    throw new Error(message);
  };
  window.fill = (selector, value) => {
    const element = $(selector);
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(element, value);
    element.dispatchEvent(new Event("input", {bubbles: true}));
  };
  window.select = (selector, value) => { $(selector).value = value; $(selector).dispatchEvent(new Event("change",{bubbles:true})); };
  window.click = selector => { check($(selector), "Missing control: " + selector); $(selector).click(); };
  window.pick = async (kind = "valid") => {
    const mediaPath = { valid: "/media.mp4", long: "/long.mp4", short: "/short.mp4" }[kind];
    let blob = mediaPath ? await (await fetch(mediaPath)).blob() : new Blob(["not video"], {type: kind === "bad" ? "text/plain" : "video/mp4"});
    const file = new File([blob], kind === "bad" ? "bad.txt" : "synthetic.mp4",{type:blob.type});
    if (kind === "large") Object.defineProperty(file,"size",{value:301*1024*1024});
    const dt = new DataTransfer();
    dt.items.add(file);
    const input = $('input[type=file]');
    input.files = dt.files;
    if (kind === "large") Object.defineProperty(input.files[0],"size",{value:301*1024*1024});
    input.dispatchEvent(new Event("change",{bubbles:true}));
  };
  window.say = [];
  Object.defineProperty(window, "speechSynthesis", { configurable:true, value:{
    getVoices:()=>[], addEventListener(){}, cancel(){}, speak(u){say.push(u.text); setTimeout(()=>u.onend?.(),20);}
  }});
  window.webkitSpeechRecognition = window.SpeechRecognition = class {
    start(){window.recognition=this;}
    stop(){this.stopped=true;this.onend?.();}
  };
  window.emitSpeech = text => recognition.onresult({resultIndex:0,results:[Object.assign([{transcript:text}],{isFinal:true})]});
  window.recordViaFallback = async () => {
    const previous = window.recognition;
    click(".askbox .mic");
    await wait(80);
    await until(()=>$(".askbox .mic.on") || $(".askbox .error"),"Mic did not start");
    if(window.recognition!==previous && window.recognition?.continuous===false){
      recognition.onerror({error:"network"});recognition.onend();
    }
  };
  Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:async text=>{window.copied=text;}}});
}
try {
  const {targetId} = await cmd("Target.createTarget",{url:"about:blank"});
  sessionId = (await cmd("Target.attachToTarget",{targetId,flatten:true})).sessionId;
  for (const method of ["Page.enable","Runtime.enable","Network.enable"]) await cmd(method);
  await cmd("Network.setBlockedURLs", {urls:["https://*","http://localhost:*"]});
  await cmd("Page.addScriptToEvaluateOnNewDocument", {source:"("+browserHelpers.toString()+")()"});
  await navigate("mock");
  const longFrames = await evaluate(encodeFrames, [185]);
  media = makeMp4(longFrames);
  longMedia = makeMp4({config:longFrames.config, frames:[...longFrames.frames,...longFrames.frames.slice(0,116)]});
  shortMedia = makeMp4({config:longFrames.config, frames:longFrames.frames.slice(0,60)});
  await writeFile(path.join(artifacts,"synthetic.mp4"),media);
  await test("synthetic MP4 duration and decoded frame", async () => {
    const video = document.createElement("video");
    video.src="/media.mp4";
    await until(()=>video.readyState>=2,"Media did not decode");
    check(Math.abs(video.duration-185)<.1,"Wrong duration: "+video.duration);
    video.currentTime=55;
    await until(()=>!video.seeking && video.readyState>=2,"Frame seek failed");
    return {duration:video.duration,width:video.videoWidth,time:video.currentTime};
  });
  if (process.env.QA_MERGE === "1") {
    await navigate("api","#/r/r_mock_01");
    await test("festive recipe renders with video, steps, and accessible switch",async()=>{
      await until(()=>$(".player video")?.readyState>=2,"Media not ready");
      check($(".brand-text") && all(".step").length===5,"New theme or recipe missing");
      const box=$(".voice-toggle input").getBoundingClientRect();
      check(box.width<=30&&box.height<=30,"Oversized switch");
      check(parseFloat(getComputedStyle($(".badge")).columnGap)>0,"Badge gap missing");
    });
    await test("browser speech permission denial is explicit",async()=>{
      click(".askbox .mic");await until(()=>recognition?.continuous===false,"Live recognition absent");
      recognition.onerror({error:"not-allowed"});recognition.onend();
      await until(()=>$(".askbox .error")&&!$(".askbox input").disabled,"Denied mic did not recover");
      check($(".askbox .error").textContent.includes("permission"),"Wrong denial message");
    });
    await test("live interim text, wake-word stripping, voice answer before clip",async()=>{
      const v=$(".player video");
      const speakOriginal=speechSynthesis.speak;
      speechSynthesis.speak=u=>{window.pendingUtterance=u;say.push(u.text);};
      await v.play();click(".askbox .mic");
      await until(()=>v.paused&&$(".askbox.hearing"),"Mic failed to pause playback");
      recognition.onresult({resultIndex:0,results:[Object.assign([{transcript:"Dadi, supp"}],{isFinal:false})]});
      await until(()=>$(".askbox input").value==="Dadi, supp","Interim words absent");
      emitSpeech("Dadi, supported");recognition.onend();
      await until(()=>window.pendingUtterance?.text==="Controlled answer","Voice answer not spoken");
      check(v.paused && $(".answer").innerText.includes("supported"),"Played before speech finished");
      window.pendingUtterance.onend();
      await until(()=>!v.seeking&&!v.paused&&v.currentTime>=54,"Answer clip did not play after speech");
      check(v.currentTime<55.5,"Incorrect clip start");
      v.pause();speechSynthesis.speak=speakOriginal;
    });
    await test("later Dadi reply and refusal never auto-play a video clip",async()=>{
      const v=$(".player video");v.pause();
      const submit=async q=>{fill(".askbox input",q);await wait(60);click(".askbox form .primary");await until(()=>$(".askbox input").disabled,"Request did not start");await until(()=>!$(".askbox input").disabled,"Request stuck");};
      await submit("later");await until(()=>$(".answer-text")?.textContent==="Later answer","Later reply missing");
      check(v.paused&&!$(".answer .evidence"),"Later reply linked to a video");
      await submit("unsupported");await until(()=>$(".answer.refused"),"Refusal missing");
      check(v.paused&&!$(".answer .evidence"),"Refusal played a video");
    });
    await test("live service failure falls back to WebM and the API voice path",async()=>{
      await recordViaFallback();
      await until(()=>$(".askbox .mic.on")&&$(".askbox").textContent.includes("Recording"),"Recording fallback missing");
      await wait(300);click(".askbox .mic");
      await until(()=>!$(".askbox input").disabled&&$(".answer-text")?.textContent==="Controlled answer","Voice request stuck");
    });
    await test("fallback microphone cleanup on recipe navigation",async()=>{
      const original=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      navigator.mediaDevices.getUserMedia=async(...args)=>{window.mergeStream=await original(...args);return mergeStream;};
      click(".askbox .mic");await until(()=>window.mergeStream&&$(".askbox .mic.on"),"Recording did not start");
      click(".back");await until(()=>$(".recipe-card"),"Leaving recipe failed");
      await until(()=>mergeStream.getTracks().every(t=>t.readyState==="ended"),"Microphone leaked");
      navigator.mediaDevices.getUserMedia=original;
      click(".recipe-card");await until(()=>$(".step-main"),"Recipe did not reopen");
    });
    await test("hands-free mode prevents overlapping mic and plays commands",async()=>{
      const v=$(".player video");
      click(".handsfree button");await until(()=>$(".askbox .mic").disabled&&recognition?.continuous,"Mic busy state unavailable");
      await wait(950);emitSpeech("Dadi, agla step");await until(()=>$(".step.active")&&!v.paused,"Next command stuck");
      await wait(950);emitSpeech("Dadi, ruko");await until(()=>v.paused,"Stop command failed");
      click(".handsfree button");await until(()=>!$(".askbox .mic").disabled,"Mic remains disabled");
    });
    await test("step seek/pause and manual highlight survive voice cancellation",async()=>{
      const v=$(".player video");await until(()=>v.readyState>=2,"Media unavailable");
      all(".step-main")[1].click();await until(()=>!v.seeking&&!v.paused,"Step did not play");
      check(Math.abs(v.currentTime-28.5)<1,"Wrong step start");
      v.playbackRate=8;await until(()=>v.paused,"Clip didn't stop");check(Math.abs(v.currentTime-52)<.75,"Wrong stop");
      v.currentTime=35;await until(()=>!v.seeking&&$(".step.active")===all(".step")[1],"Highlight did not follow manual seek");
    });
    for(const [w,h] of [[390,844],[768,1024],[1280,800],[1920,1080]]){
      await screenshot("merged-recipe-"+w,w,h);
      await test("merged recipe responsive "+w,()=>check(document.documentElement.scrollWidth<=innerWidth+1,"Recipe overflow"));
      await evaluate(()=>$(".step:nth-child(2) .step-main").scrollIntoView({block:"start"}));
      await sleep(300);
      await test("merged sticky player "+w,()=>{
        const player=$(".player").getBoundingClientRect(),step=$(".step:nth-child(2)").getBoundingClientRect();
        check(getComputedStyle($(".player")).position!=="sticky"||step.top>=player.bottom-2,"Player obscured step");
      });
      await evaluate(()=>{location.hash="#/";});await sleep(600);
      await screenshot("merged-library-"+w,w,h);
      await test("merged library responsive "+w,()=>check(document.documentElement.scrollWidth<=innerWidth+1,"Library overflow"));
      await evaluate(()=>click(".recipe-card"));await sleep(600);
    }
    if (!audioUploaded) throw new Error("Fallback audio upload bytes not verified");
  } else if (process.env.QA_EXTENDED === "1") {
    await navigate("mock","#/r/r_mock_01");
    await test("empty video Select Video action",async()=>{
      click(".novideo a");await until(()=>$(".upload"),"Select Video did not navigate");
      fill(".upload input:not([type=file])","");
      await wait(100);
      check(!$(".upload input[required]").checkValidity(),"Empty title passes validity");
    });
    await evaluate(()=>{$(".upload input[required]").focus();});
    for(let i=0;i<2;i++){
      await cmd("Input.dispatchKeyEvent",{type:"keyDown",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
      await cmd("Input.dispatchKeyEvent",{type:"keyUp",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
    }
    await test("file picker keyboard access",()=>check(document.activeElement===$(".upload input[type=file]"),"File not keyboard reachable"));
    await navigate("mock","#/r/r_mock_01/dadi");
    await test("Dadi voice reply with fake microphone",async()=>{
      click(".dadi-q .dadi-mic");
      await until(()=>$(".dadi-q .dadi-mic.on"),"Dadi recorder did not start");await wait(250);
      click(".dadi-q .dadi-mic");await until(()=>$(".dadi-answers"),"Voice answer did not save");
      check(all(".dadi-q").length===2,"Question not removed");
    });
    await test("Dadi microphone denied",async()=>{
      const original=navigator.mediaDevices.getUserMedia;
      navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException("denied","NotAllowedError");};
      click(".dadi-q .dadi-mic");await until(()=>$(".dadi-q .error"),"No Dadi mic denial");
      navigator.mediaDevices.getUserMedia=original;
    });
    await test("Dadi recording stops when leaving page",async()=>{
      const original=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      navigator.mediaDevices.getUserMedia=async(...args)=>{window.qaStream=await original(...args);return qaStream;};
      click(".dadi-q .dadi-mic");await until(()=>$(".dadi-q .dadi-mic.on"),"Recording did not start");
      click(".dadi-page > a");await until(()=>$(".step"),"Back failed");
      await until(()=>qaStream.getTracks().every(t=>t.readyState==="ended"),"Microphone leaked");
      navigator.mediaDevices.getUserMedia=original;
    });
    await test("QA recording stops when leaving recipe",async()=>{
      const original=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      navigator.mediaDevices.getUserMedia=async(...args)=>{window.qaStream=await original(...args);return qaStream;};
      await recordViaFallback();await until(()=>window.qaStream&&$(".askbox .mic.on"),"QA recorder did not start");
      click(".back");await until(()=>$(".recipe-card"),"Back failed");
      await until(()=>qaStream.getTracks().every(t=>t.readyState==="ended"),"QA mic leaked");
      navigator.mediaDevices.getUserMedia=original;
      click(".recipe-card");await until(()=>$(".step"),"Recipe missing");
    });
    await test("hands-free permission denial persists",async()=>{
      click(".handsfree button");await until(()=>window.recognition,"Speech recognition missing");
      recognition.onerror({error:"not-allowed"});recognition.onend();
      await until(()=>$(".handsfree .error"),"Denial disappeared");
      click(".handsfree button");
    });
    await test("clipboard failure is visible",async()=>{
      navigator.clipboard.writeText=async()=>{throw new Error("simulated clipboard denied");};
      click(".askdadi-card button");await until(()=>$(".askdadi-card .error"),"Clipboard failure hidden");
    });
    await navigate("mock","#/r/r_mock_01/dadi");
    await test("mock refresh resets in-memory answers",()=>check(all(".dadi-q").length===3,"Mock unexpectedly persistent"));
    await navigate("api","#/r/r_mock_01/dadi");
    await test("API Dadi voice upload and reply (fake microphone)",async()=>{
      click(".dadi-q .dadi-mic");await until(()=>$(".dadi-q .dadi-mic.on"),"Voice recorder unavailable");
      await wait(250);click(".dadi-q .dadi-mic");await until(()=>$(".dadi-answers"),"API voice reply not shown");
      check($(".dadi-answers").textContent.includes("voice"),"API reply mismatch");
    });
    await navigate("api","#/r/r_mock_01?fast");
    await test("timer cancel and readiness clip",async()=>{
      click(".timer");await until(()=>$(".timer.running"),"Start failed");click(".timer.running");
      await wait(100);check(!$(".timer.running"),"Timer cancel failed");click(".timer");
      await until(()=>$(".alert"),"Timer didn't finish");click(".alert .primary");
      const v=$(".player video");await until(()=>!v.seeking && !v.paused && v.currentTime>=42,"Readiness clip did not start");
      check(v.currentTime<44,"Readiness clip starts late");v.pause();
      all(".alert button")[2].click();await until(()=>!$(".alert"),"Done button failed");
    });
    await navigate("api","#/r/empty-steps");
    await test("ready recipe with missing steps",()=>check($("main h2")?.textContent.includes("steps nahi mile") && !$(".step"),"Empty steps shown as usable"));
    await navigate("api");
    await test("library search with no matches",async()=>{
      fill(".search","nonexistent123");await until(()=>all(".recipe-card").length===0,"Search lists unrelated items");
      check($(".library").innerText.includes("Koi matching recipe"),"No search feedback");
    });
    if (!audioUploaded) throw new Error("Dadi audio bytes not verified");
  } else {
  await test("library, back/forward, new recipe",async()=>{
    check(all(".recipe-card").length===1,"Mock card missing");
    click(".recipe-card"); await until(()=>$(".step"),"Recipe missing");
    click(".back"); await until(()=>$(".recipe-card"),"Back failed");
    history.back(); await until(()=>$(".step"),"History back failed");
    history.forward(); await until(()=>$(".recipe-card"),"History forward failed");
    click(".big-cta"); await until(()=>$(".upload"),"New recipe missing");
  });
  await test("empty upload validation",async()=>{
    click(".upload .big"); await until(()=>$(".upload .error"),"Missing file error absent");
  });
  await test("invalid file format rejected",async()=>{
    await pick("bad"); click(".upload .big"); await wait(1050);
    check($(".upload .error") && $(".upload"),"Invalid format accepted");
  });
  await navigate("mock","#/new");
  await test("oversized upload rejected",async()=>{
    await pick("large"); click(".upload .big"); await wait(200);
    check($(".upload .error"),"Oversized file accepted");
  });
  await test("corrupt MP4 rejected",async()=>{
    await pick("corrupt"); click(".upload .big"); await wait(1100);
    check($(".upload .error") && $(".upload"),"Corrupt MP4 accepted");
  });
  await navigate("mock","#/new");
  await test("video duration restriction",async()=>{
    await pick("long"); click(".upload .big"); await until(()=>$(".upload .error"),"301-second video accepted");
    check($(".error").innerText.includes("5 minute"),"Wrong duration error");
  });
  await navigate("mock","#/new");
  await test("whitespace recipe title rejected",async()=>{
    await pick(); fill(".upload input:not([type=file])","   "); await wait(50);
    click(".upload .big"); await wait(1000);
    check($(".upload .error"),"Whitespace title accepted");
  });
  await navigate("mock","#/new");
  await test("upload cancel and retry", async()=>{
    await pick(); click(".upload .big");
    await until(()=>all(".upload button").some(b=>b.textContent.includes("Cancel upload")),"Cancel not offered");
    all(".upload button").find(b=>b.textContent.includes("Cancel upload")).click();
    await until(()=>$(".upload .error")&&!$(".upload .big").disabled,"Cancel did not restore form");
    await wait(900); check($(".upload"),"Cancelled operation navigated away");
  });
  await test("valid local video and progress",async()=>{
    await pick(); click(".upload .big");
    await until(()=>$(".progress"),"No progress state");
    await until(()=>$(".player video")?.readyState>=2,"Video unavailable");
    check($(".player video").duration===185,"Unexpected video duration");
    check(all(".step").length===5,"Mock recipe missing");
  });
  await test("play pause mute seek and active step",async()=>{
    const v=$(".player video");
    await v.play(); await wait(100); v.pause(); v.muted=true;
    v.currentTime=35; await until(()=>!v.seeking && $(".step.active")===all(".step")[1],"Manual seek did not highlight step 2");
    check(v.paused && v.muted,"Native media controls failed");
    all(".step-main")[1].click(); await until(()=>!v.seeking && !v.paused,"Step play failed");
    check(Math.abs(v.currentTime-28.5)<1,"Incorrect start");
    v.playbackRate=8; await until(()=>v.paused,"Clip did not stop",5000);
    check(Math.abs(v.currentTime-52)<.75,"Incorrect stop: "+v.currentTime);
    return {end:v.currentTime,active:all(".step").indexOf($(".step.active"))+1};
  });
  await test("rapid step changes and replay",async()=>{
    const v=$(".player video"); all(".step-main")[0].click(); all(".step-main")[2].click();
    await until(()=>!v.seeking && v.currentTime>=52 && v.currentTime<55,"Latest step lost");
    v.pause(); all(".step-main")[2].click(); await until(()=>!v.paused,"Replay failed"); v.pause();
  });
  await test("blocked autoplay and replay recovery",async()=>{
    const v=$(".player video"), play=v.play.bind(v);
    v.play=()=>Promise.reject(new Error("simulated autoplay denial"));
    all(".step-main")[1].click();
    await until(()=>$(".cook > .error button"),"No playback recovery");
    v.play=play; click(".cook > .error button");
    await until(()=>!v.paused,"Replay did not recover"); v.pause();
  });
  await test("suggestions, typed questions, refusal and empty state",async()=>{
    for(const b of all(".suggestions button")) { b.click(); await wait(100); await until(()=>!$(".askbox input").disabled,"Suggestion stuck"); check($(".answer-text"),"No answer"); }
    for(const q of ["दूध कब डालना है?", "When should I add milk?", "Ghee kitna?", "Gajar kitni der?", "🧁 <script> & "+ "x".repeat(250)]) {
      fill(".askbox input",q); await wait(30); click(".askbox form .primary");
      await wait(100); await until(()=>!$(".askbox input").disabled,"QA stuck"); check($(".answer").innerText.includes(q),"Question missing");
    }
    fill(".askbox input","Pizza ka base?"); await wait(30); click(".askbox form .primary");
    await until(()=>$(".answer.refused"),"Unrelated question did not refuse");
    check(!$(".answer .evidence") && !$(".answer .row button:not([aria-label])"),"Refusal exposes a clip");
    fill(".askbox input","  "); await wait(30); check($(".askbox form .primary").disabled,"Whitespace QA enabled");
  });
  await test("scaling, badges and language selection",async()=>{
    check($(".badge.said") && $(".badge.estimated") && $(".badge.missing"),"Missing labels");
    select(".toolbar select","2"); await wait(150);
    check(all(".step .badge").some(b=>b.innerText.includes("4 litre")),"Double amount not shown");
    check(all(".step .badge").some(b=>b.innerText.includes("¼ tsp")),"Fraction scaling incorrect");
    select(".toolbar select","0.5"); await wait(150);
    check(all(".step .badge").some(b=>b.innerText.includes("1 litre")),"Half amount not shown");
    select(".toolbar select:nth-of-type(1)","1");
    select(".toolbar label:nth-child(2) select","hi");
    await until(()=>!$(".toolbar label:nth-child(2) select").disabled,"Language stuck");
  });
  await test("read aloud and hands-free commands (speech double)",async()=>{
    const v=$(".player video");
    click(".handsfree button");
    await until(()=>window.recognition,"Recognition unavailable");
    await wait(950); emitSpeech("Dadi, agla step"); await wait(150);
    check(say.length>=2,"Speech command did not speak");
    await wait(950); emitSpeech("Dadi, ruko"); await wait(100); check(v.paused,"Voice pause failed");
    click(".handsfree button");
    await until(()=>$(".handsfree input"),"Read-aloud switch not restored");
    click(".handsfree input"); await wait(80); click(".suggestions button"); await wait(150);
    check(say.length>=3,"Read aloud unavailable");
  });
  await test("recorded voice and microphone denial (fake device)",async()=>{
    await recordViaFallback(); await until(()=>$(".askbox").textContent.includes("Recording"),"Mic did not record"); await wait(250);
    click(".askbox .mic"); await until(()=>!$(".askbox input").disabled,"Voice QA stuck");
    const original=navigator.mediaDevices.getUserMedia;
    navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException("denied","NotAllowedError");};
    click(".askbox .mic"); await until(()=>$(".askbox .error"),"Mic denial missing");
    navigator.mediaDevices.getUserMedia=original;
    const supports=MediaRecorder.isTypeSupported;
    MediaRecorder.isTypeSupported=()=>false;
    click(".askbox .mic"); await until(()=>$(".askbox .error")?.textContent.includes("WebM"),"Unsupported format not explained");
    MediaRecorder.isTypeSupported=supports;
  });
  await test("Ask Dadi copy, share link, answer and back",async()=>{
    click(".askdadi-card button"); await until(()=>window.copied,"Copy failed");
    check(copied.includes("/dadi"),"Copied link missing");
    check(new URL($(".whatsapp").href).searchParams.get("text")===copied,"Share text mismatch");
    click(".askdadi-card a.ghost"); await until(()=>$(".dadi-q"),"Dadi route missing");
    fill(".dadi-q input","2 chammach"); await wait(40); click(".dadi-q form button");
    await until(()=>$(".dadi-answers"),"Dadi answer not shown");
    click(".dadi-page > a"); await until(()=>$(".askdadi-card"),"Recipe back failed");
    check($(".askdadi-card .dadi-answers"),"Saved answer missing in recipe");
    fill(".askbox input","Ghee kitna?"); await wait(80); click(".askbox form .primary");
    await until(()=>$(".answer")?.innerText.includes("2 chammach"),"Later quantity answer missing");
    check(!$(".answer .evidence") && !$(".answer .row button:not([aria-label])"),"Later answer linked to demo video");
  });
  await test("layout, checkbox, badge and keyboard affordances",async()=>{
    const box=$(".handsfree input").getBoundingClientRect();
    check(box.width<=30 && box.height<=30,"Checkbox oversized "+box.width+"x"+box.height);
    check(parseFloat(getComputedStyle($(".badge")).columnGap)>0,"Badge spacing missing");
    return {checkbox:[box.width,box.height]};
  });
  await evaluate(()=>{$(".handsfree button").focus();});
  await cmd("Input.dispatchKeyEvent",{type:"keyDown",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
  await cmd("Input.dispatchKeyEvent",{type:"keyUp",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
  await test("keyboard focus reaches read-aloud switch",()=>{
    check(document.activeElement===$(".handsfree input"),"Tab did not reach switch");
    check(getComputedStyle(document.activeElement).outlineStyle!=="none","Focus outline missing");
  });
  for(const [w,h] of [[390,844],[768,1024],[1280,800],[1920,1080]]) {
    await evaluate(async()=>{ const v=$(".player video"); if(v){v.currentTime=31; await until(()=>!v.seeking && v.readyState>=2,"Frame unavailable");v.pause();} });
    await screenshot("recipe-"+w,w,h);
    await test("responsive recipe "+w,()=>{
      check(document.documentElement.scrollWidth<=innerWidth+1,"Horizontal overflow");
      const p=$(".player").getBoundingClientRect();
      check(p.height<=innerHeight*.45,"Player too tall");
      return {viewport:innerWidth,scrollWidth:document.documentElement.scrollWidth,playerHeight:p.height};
    });
    await evaluate(()=>{$(".step:nth-child(2) .step-main").scrollIntoView({block:"start"});});
    await sleep(250);
    await test("step control unobscured at "+w,()=>{
      const step=$(".step:nth-child(2) .step-main").getBoundingClientRect();
      const player=$(".player").getBoundingClientRect();
      check(getComputedStyle($(".player")).position!=="sticky" || step.top>=player.bottom-2,"Sticky player overlaps step");
    });
    if(w===390||w===1280){
      const {data}=await cmd("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});
      await writeFile(path.join(artifacts,"steps-"+w+".png"),Buffer.from(data,"base64"));
    }
    await evaluate(()=>{location.hash="#/";}); await sleep(200);
    await screenshot("library-"+w,w,h);
    await test("responsive library "+w,()=>{check(document.documentElement.scrollWidth<=innerWidth+1,"Library overflow");});
    await evaluate(()=>click(".recipe-card")); await sleep(250);
  }
  await cmd("Emulation.setDeviceMetricsOverride",{width:1280,height:800,deviceScaleFactor:1,mobile:false});
  await navigate("mock","#/r/missing");
  await test("invalid recipe route",async()=>{check($(".error")&&!$(".step"),"Unknown recipe shows demo");});
  await navigate("mock","#/r/r_mock_01");
  await test("refresh and empty media select action",async()=>{
    check(!$(".player video"),"Local object URL unexpectedly persisted across refresh");
    check($(".novideo a, .novideo button"),"Select video action missing");
  });
  await screenshot("empty-video",390,844);
  await cmd("Emulation.setDeviceMetricsOverride",{width:1280,height:800,deviceScaleFactor:1,mobile:false});
  await navigate("mock","#/new");
  await test("short video duration clamping and unreachable clip",async()=>{
    await pick("short"); click(".upload .big");
    await until(()=>$(".player video")?.readyState>=2,"Short media unavailable");
    const v=$(".player video"); check(v.duration===60,"Wrong short duration");
    all(".step-main")[2].click(); await until(()=>!v.paused,"Clamped step did not play");
    v.playbackRate=8; await until(()=>v.paused,"Clamped step did not stop");
    check(Math.abs(v.currentTime-60)<.75,"Wrong clamped end");
    all(".step-main")[4].click(); await until(()=>$(".cook > .error"),"Out-of-range error missing");
  });

  apiState="empty"; await navigate("api");
  await test("API library empty",()=>check($(".empty"),"Empty state absent"));
  apiState="error"; await navigate("api");
  await test("API library error",()=>check($(".library .error"),"Error state absent"));
  apiState="loading"; await navigate("api");
  await test("API library loading state",async()=>{
    check($(".library").innerText.includes("Recipes aa rahi hain"),"Loading state not shown");
    await until(()=>all(".recipe-card").length===4,"Loading never resolved");
  });
  apiState="ready";
  for(const [w,h] of [[390,844],[768,1024],[1280,800],[1920,1080]]){
    await screenshot("api-library-"+w,w,h);
    await test("multi-card library "+w,()=>check(document.documentElement.scrollWidth<=innerWidth+1,"Grid overflows"));
  }
  await cmd("Emulation.setDeviceMetricsOverride",{width:1280,height:800,deviceScaleFactor:1,mobile:false});
  await test("API library loading, search and selection",async()=>{
    check(all(".recipe-card").length===4,"Expected four controlled cards");
    fill(".search","Recipe 2"); await until(()=>all(".recipe-card").length===1,"Search not filtered");
    click(".recipe-card"); await until(()=>$(".step"),"Recipe selection failed");
  });
  await test("API QA loading, errors, evidence and later answers",async()=>{
    const submit=async q=>{fill(".askbox input",q);await wait(30);click(".askbox form .primary");await until(()=>$(".askbox input").disabled,"Loading state missing");await until(()=>!$(".askbox input").disabled,"Request stuck");};
    await submit("error"); check($(".askbox .error"),"Error missing");
    await submit("supported"); check($(".answer .evidence"),"Evidence missing");
    click(".answer .evidence"); await until(()=>$(".player video").currentTime>=55,"Evidence navigation failed");
    await submit("unsupported"); check($(".answer.refused")&&!$(".answer .evidence"),"Refusal exposes evidence");
    await submit("later"); check(!$(".answer .evidence")&&$(".answer").innerText.includes("Later answer"),"Later reply exposes clip");
  });
  await test("API voice upload and response (fake microphone)",async()=>{
    await recordViaFallback();await until(()=>$(".askbox").textContent.includes("Recording"),"Recording didn't start");await wait(300);
    click(".askbox .mic");await until(()=>!$(".askbox input").disabled,"Voice request did not finish");
    check($(".answer-text").textContent==="Controlled answer","Voice response missing");
  });
  await test("translation success and failure",async()=>{
    select(".toolbar label:nth-child(2) select","en"); await until(()=>$(".section-title").innerText==="Translated recipe","Translation missing");
  });
  apiState="translation-error";
  await test("translation error remains visible",async()=>{
    select(".toolbar label:nth-child(2) select","hi"); await wait(700); check($(".cook > .error"),"Translation error disappeared");
  });
  apiState="ready";
  await navigate("api","#/r/r_mock_01?fast");
  await test("timer start, finish, extend and dismiss",async()=>{
    click(".timer"); await until(()=>$(".timer.running"),"Timer not running"); await until(()=>$(".alert"),"Timer did not fire");
    all(".alert button")[1].click(); await until(()=>$(".timer.running"),"Extend failed");
    await until(()=>$(".alert"),"Extended timer did not fire"); all(".alert button")[2].click(); await until(()=>!$(".alert"),"Dismiss failed");
  });
  await navigate("api","#/r/missing");
  await test("API unknown recipe",()=>check($(".error")&&!$(".step"),"Unknown recipe missing error"));
  await navigate("api","#/r/failed");
  await test("API failed processing",()=>check($(".error")&&$(".back, main a"),"Failure recovery missing"));
  await navigate("api","#/r/missing-media");
  await test("missing video source recovery",async()=>{
    await until(()=>$(".cook > .error button"),"Media error absent");
    click(".cook > .error button");await until(()=>$(".cook > .error button"),"Persistent error hidden");
  });
  await navigate("api","#/new");
  await screenshot("upload-mobile",390,844);
  await test("API upload failure, retry and processing",async()=>{
    await pick(); fill(".upload input:not([type=file])","Synthetic masala chai");await wait(80);click(".upload .big");
    await until(()=>$(".upload .error"),"Upload failure did not appear"); check(!$(".progress"),"Failed upload stuck");
    click(".upload .big"); await until(()=>$(".stages"),"Processing state absent");
    await until(()=>$(".player video")?.readyState>=2,"Processing did not finish",12000);
    check($(".section-title").textContent==="Synthetic masala chai","Custom title not preserved");
  });
  checkUploaded();
  }
} finally {
  await writeFile(path.join(artifacts,"browser-results.json"), JSON.stringify({results, consoleEvents, network, uploaded,audioUploaded},null,2));
  console.log(JSON.stringify({passed:results.filter(r=>r.status==="PASS").length,failed:results.filter(r=>r.status==="FAIL").length,uploaded}));
  await cmd("Browser.close").catch(()=>{});
  chrome.kill();
  server.close();
  if (path.dirname(profile) === path.join(root, ".venv") && path.basename(profile).startsWith("qa-profile-")) {
    await rm(profile,{recursive:true,force:true,maxRetries:3,retryDelay:200}).catch(()=>{});
  }
}
function checkUploaded() { if(!uploaded || !audioUploaded) throw new Error("API video or audio upload bytes not verified"); }
if(results.some(r=>r.status==="FAIL")) process.exitCode=1;
