// Targeted Chromium verification of a persisted recipe using cached genuine QA responses.
// Run eval.pilot --serve-replay --port 8000 first, then build with VITE_USE_MOCK=0.
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { existsSync } from "node:fs";
import { readFile, mkdir, mkdtemp, writeFile, rm } from "node:fs/promises";
import path from "node:path";

const folder = "eval/private/tuna-salad";
const report = JSON.parse(await readFile("eval/results/tuna-salad/live/report.json", "utf8"));
const state = JSON.parse(await readFile(folder + "/state.json", "utf8"));
const recipe = JSON.parse(await readFile(folder + "/recipe.json", "utf8"));
const artifactDir = path.resolve("docs/qa-artifacts/live-pilot");
const backendUrl = process.env.QA_PILOT_API || "http://127.0.0.1:8000";
await mkdir(artifactDir, {recursive:true});
const chromePath = process.env.QA_CHROME || [
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
].find(existsSync);
if (!chromePath) throw new Error("Set QA_CHROME to a Chromium executable");
const profile = await mkdtemp(path.resolve(".venv/live-pilot-profile-"));
const server = createServer(async (req,res)=>{
  const pathname = new URL(req.url,"http://localhost").pathname;
  if (pathname === "/favicon.ico") { res.writeHead(204); return res.end(); }
  if (!/^\/(?:assets\/[\w.-]+)?$/.test(pathname)) {res.writeHead(404);return res.end();}
  try {
    const data = await readFile("frontend/dist"+(pathname==="/" ? "/index.html" : pathname));
    res.writeHead(200,{"Content-Type":pathname.endsWith(".js")?"text/javascript":pathname.endsWith(".css")?"text/css":"text/html"});
    res.end(data);
  } catch {res.writeHead(404);res.end();}
});
await new Promise((resolve,reject)=>{server.once("error",reject);server.listen(5173,"127.0.0.1",resolve);});
const chrome = spawn(chromePath,["--headless","--no-first-run","--disable-background-networking","--no-default-browser-check",
  "--disable-sync","--mute-audio","--remote-debugging-pipe","--host-resolver-rules=MAP localhost 127.0.0.1","--user-data-dir="+profile],
  {stdio:["ignore","ignore","ignore","pipe","pipe"],windowsHide:true});
let buffer="",sequence=0,sessionId;
const pending=new Map(),results=[],consoleEvents=[],networkErrors=[];
const mediaRequests=new Set();
let mediaBytes=0,mediaResponses=0,blockedOtherMedia=0;
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));

function targetMedia(url) {
  try {
    const parsed=new URL(url);
    return parsed.protocol==="https:" &&
      parsed.hostname.endsWith(".amazonaws.com") &&
      decodeURIComponent(parsed.pathname).endsWith("/"+recipe.video_key);
  } catch {return false;}
}
function command(method,params={}) {
  const id=++sequence;
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{pending.delete(id);reject(new Error("CDP timeout: "+method));},20000);
    pending.set(id,msg=>{clearTimeout(timer);msg.error?reject(new Error(msg.error.message)):resolve(msg.result);});
    chrome.stdio[3].write(JSON.stringify({id,method,params,sessionId})+"\0");
  });
}
chrome.stdio[4].setEncoding("utf8").on("data",chunk=>{
  buffer+=chunk;
  let end;
  while((end=buffer.indexOf("\0"))>=0) {
    const msg=JSON.parse(buffer.slice(0,end));buffer=buffer.slice(end+1);
    if(msg.id){pending.get(msg.id)?.(msg);pending.delete(msg.id);continue;}
    const p=msg.params||{};
    if(msg.method==="Fetch.requestPaused"){
      // Library contains other family videos. Never fetch those media objects in this pilot.
      const allowed=targetMedia(p.request.url);
      if(!allowed) blockedOtherMedia++;
      command(allowed?"Fetch.continueRequest":"Fetch.failRequest",
        allowed?{requestId:p.requestId}:{requestId:p.requestId,errorReason:"BlockedByClient"}).catch(()=>{});
    } else if(msg.method==="Network.requestWillBeSent" && targetMedia(p.request.url)) {
      mediaRequests.add(p.requestId);
    } else if(msg.method==="Network.dataReceived" && mediaRequests.has(p.requestId)) {
      mediaBytes+=p.encodedDataLength||0;
    } else if(msg.method==="Network.responseReceived"){
      if(mediaRequests.has(p.requestId)&&p.response.status<400)mediaResponses++;
      if(p.response.status>=400)networkErrors.push({status:p.response.status,target:mediaRequests.has(p.requestId)});
    } else if(msg.method==="Network.loadingFailed"&&mediaRequests.has(p.requestId)&&!p.canceled){
      networkErrors.push({target:true,error:p.errorText});
    } else if(msg.method==="Runtime.exceptionThrown"){
      consoleEvents.push({type:"exception"});
    } else if(msg.method==="Runtime.consoleAPICalled"&&["error","warning"].includes(p.type)){
      // Keep signed URLs and private recipe details out of logs.
      consoleEvents.push({type:p.type});
    }
  }
});
async function evaluate(fn,args=[]){
  const result=await command("Runtime.evaluate",{
    expression:"("+fn.toString()+")(..."+JSON.stringify(args)+")",
    awaitPromise:true,returnByValue:true,userGesture:true});
  if(result.exceptionDetails)throw new Error(result.exceptionDetails.exception?.description?.split("\n")[0]||result.exceptionDetails.text);
  return result.result.value;
}
async function test(name,fn,args=[]){
  try {
    const detail=await evaluate(fn,args);results.push({name,status:"PASS",detail});console.log("PASS",name);
  } catch(error){results.push({name,status:"FAIL",detail:error.message});console.log("FAIL",name,error.message);}
}
async function screenshot(name){
  await sleep(300);
  const {data}=await command("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});
  await writeFile(path.join(artifactDir,name+".png"),Buffer.from(data,"base64"));
}
function helpers(){
  window.$=s=>document.querySelector(s);
  window.all=s=>[...document.querySelectorAll(s)];
  window.wait=ms=>new Promise(r=>setTimeout(r,ms));
  window.check=(b,m)=>{if(!b)throw new Error(m);};
  window.until=async(predicate,message,timeout=12000)=>{
    const until=Date.now()+timeout;
    while(Date.now()<until){if(predicate())return;await wait(80);}
    throw new Error(message);
  };
  window.askCaptured=async(q,a)=>{
    const input=$(".askbox input");
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(input,q);
    input.dispatchEvent(new Event("input",{bubbles:true}));await wait(100);
    $(".askbox form .primary").click();
    await until(()=>$(".answer-text")?.textContent===a,"Captured answer did not render");
  };
}

try{
  const {targetId}=await command("Target.createTarget",{url:"about:blank"});
  sessionId=(await command("Target.attachToTarget",{targetId,flatten:true})).sessionId;
  for(const method of ["Page.enable","Runtime.enable","Network.enable"])await command(method);
  await command("Fetch.enable",{patterns:[{urlPattern:"https://*",requestStage:"Request"}]});
  await command("Page.addScriptToEvaluateOnNewDocument",{source:"("+helpers.toString()+")()"});
  await command("Emulation.setDeviceMetricsOverride",{width:1280,height:850,deviceScaleFactor:1,mobile:false});
  await command("Page.navigate",{url:"http://localhost:5173/"});
  await sleep(500);
  await test("real API health, mock badge absent, recipe listed",async(id,title,api)=>{
    const h=await (await fetch(api+"/health")).json();
    check(h.mock_mode===false,"Backend in mock mode");
    await until(()=>all(".recipe-card").some(a=>a.getAttribute("href")==="#/r/"+id),"Persisted recipe missing from library");
    const card=all(".recipe-card").find(a=>a.getAttribute("href")==="#/r/"+id);
    check(card.textContent.includes(title),"Recipe title mismatch");
    check(!$(".pill"),"Mock badge present");
    card.click();await until(()=>$(".step-main"),"Recipe steps not rendered");
  },[state.recipe_id,recipe.title,backendUrl]);
  await test("persisted generated steps and S3 video decode",async(count,duration)=>{
    await until(()=>$(".player video")?.readyState>=2,"Real S3 video did not decode",25000);
    const v=$(".player video");
    check(all(".step").length===count,"Step count mismatch");
    check(Math.abs(v.duration-duration)<.5,"Video duration mismatch");
    await v.play();await wait(350);v.pause();
    return {steps:count,duration:v.duration,decodedWidth:v.videoWidth};
  },[recipe.steps.length,state.media.duration]);
  await screenshot("real-recipe");
  await test("generated step seek and auto-stop",async(s)=>{
    const v=$(".player video");
    all(".step-main")[1].click();
    await until(()=>!v.seeking&&!v.paused&&v.currentTime>=s.start-.25,"Step not played");
    check(v.currentTime<=s.start+1,"Step began at unexpected time");
    v.playbackRate=8;await until(()=>v.paused,"Step failed to stop",12000);
    check(Math.abs(v.currentTime-s.end)<.75,"Step end mismatch");
    return {step:s.n,expectedEnd:s.end,actualEnd:v.currentTime};
  },[recipe.steps[1]]);
  await evaluate(()=>{$(".steps").scrollIntoView({block:"start"});});
  await screenshot("generated-steps");
  const grounded=report.predictions.find(r=>r.id==="q05"&&r.grounded&&r.covered) ||
    report.predictions.find(r=>r.grounded&&r.covered&&r.evidence);
  if(!grounded)throw new Error("No captured grounded clip available");
  await test("captured genuine answer and bounded video playback",async(r)=>{
    const v=$(".player video");
    v.playbackRate=1;
    await askCaptured(r.question,r.answer);
    await until(()=>!v.seeking&&!v.paused&&v.currentTime>=r.start-.25,"Answer clip did not play");
    check($(".answer .evidence")&&v.currentTime<r.start+1.5,"Evidence button/start mismatch");
    v.pause();
    const answerVideoTime=v.currentTime;
    return {question:r.id,clip:[r.start,r.end],currentTime:answerVideoTime};
  },[grounded]);
  await evaluate(()=>{$(".answer").scrollIntoView({block:"start"});});
  await screenshot("grounded-answer");
  await test("evidence button seeks to genuine evidence timestamp",async(r)=>{
    const v=$(".player video");
    $(".answer .evidence").click();
    await until(()=>!v.seeking&&!v.paused&&v.currentTime>=r.evidence_time-.25,"Evidence seek failed");
    check(v.currentTime<r.evidence_time+1.5,"Evidence start mismatch");
    v.playbackRate=8;await until(()=>v.paused,"Evidence clip did not stop");
    check(Math.abs(v.currentTime-Math.min(v.duration,r.evidence_time+8))<.75,"Evidence end mismatch");
  },[grounded]);
  const refusal=report.predictions.find(r=>!r.answerable&&!r.grounded);
  if(refusal)await test("captured refusal, no false video citation, persisted Ask Dadi",async(r)=>{
    await askCaptured(r.question,r.answer);
    check($(".answer.refused")&&!$(".answer .evidence"),"Refusal exposes video evidence");
    check(!$(".answer .row button:not([aria-label])"),"Refusal has replay action");
    await until(()=>$(".askdadi-card")?.textContent.includes(r.question),"Refusal question not persisted");
  },[refusal]);
  await screenshot("refused-answer");
  await command("Page.reload");
  await sleep(400);
  await test("reload retrieves persisted recipe and playable media",async(title,question)=>{
    await until(()=>$(".player video")?.readyState>=2,"Video not loaded after reload",25000);
    check($(".section-title").textContent===title,"Reload recipe mismatch");
    check(!question||$(".askdadi-card")?.textContent.includes(question),"Saved refusal not restored");
    check(!$(".pill"),"Mock badge present after reload");
  },[recipe.title,refusal?.question]);
  const summary=report.metrics;
  const rows=[
    ["Reference-rule answer match",summary.reference_rule_correctness.hits+"/"+summary.reference_rule_correctness.n],
    ["Full evidence interval coverage",summary.interval_coverage.hits+"/"+summary.interval_coverage.n],
    ["Mean interval overlap",(summary.mean_reference_interval_overlap.value*100).toFixed(1)+"%"],
    ["Median / p95 QA latency",(summary.median_latency_ms.value/1000).toFixed(2)+" / "+(summary.p95_latency_ms.value/1000).toFixed(2)+" s"],
    ["Unsupported-question refusal",summary.refusal_recall.hits+"/"+summary.refusal_recall.n],
    ["Cross-language step agreement",summary.multilingual_agreement.hits+"/"+summary.multilingual_agreement.n]
  ];
  // Render actual saved aggregate values as a small local evidence screenshot.
  const html="<html><meta charset='utf-8'><style>body{font:20px system-ui;background:#fbf6ef;color:#2b1d14;margin:60px}h1{color:#7a2e0e}table{border-collapse:collapse;width:90%;background:white}td{padding:16px;border-bottom:1px solid #eadfd2}td:last-child{font-weight:bold;color:#7a2e0e}</style><h1>Dadipedia — real-video pilot</h1><p>Tuna Salad Dip | 10 subtitle-based questions | 1 genuine AWS processing run</p><table>"+
    rows.map(([a,b])=>"<tr><td>"+a+"</td><td>"+b+"</td></tr>").join("")+
    "</table><p>Independent published captions; reference-rule matching, human grading unavailable.</p></html>";
  await command("Page.navigate",{url:"data:text/html;charset=utf-8,"+encodeURIComponent(html)});
  await screenshot("evaluation-results");
}finally{
  await writeFile(path.join(artifactDir,"browser-results.json"),JSON.stringify({results,consoleEvents,networkErrors,
    mediaResponses,observedTargetMediaBytes:mediaBytes,blockedOtherMedia},null,2));
  console.log(JSON.stringify({passed:results.filter(r=>r.status==="PASS").length,failed:results.filter(r=>r.status==="FAIL").length,
    consoleEvents:consoleEvents.length,networkErrors:networkErrors.length,mediaResponses,observedTargetMediaBytes:mediaBytes}));
  await command("Browser.close").catch(()=>{});
  chrome.kill();
  server.close();
  if(path.dirname(profile)===path.resolve(".venv")&&path.basename(profile).startsWith("live-pilot-profile-"))
    await rm(profile,{recursive:true,force:true,maxRetries:3,retryDelay:200}).catch(()=>{});
}
if(results.some(r=>r.status==="FAIL"))process.exitCode=1;
