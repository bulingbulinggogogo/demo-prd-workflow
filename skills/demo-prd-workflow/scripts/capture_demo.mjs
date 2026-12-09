/** Browser recovery decisions and isolated capture. No implicit installs or publishing. */
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import {inflateSync} from 'node:zlib';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';

const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
// Decode screenshot scanlines before testing uniformity: compressed bytes or DOM checks cannot detect blank frames.
export function uniformPNG(bytes){
  if(bytes.length<33||bytes.subarray(1,4).toString()!=='PNG')throw Error('Not a PNG');
  const width=bytes.readUInt32BE(16),height=bytes.readUInt32BE(20),depth=bytes[24],type=bytes[25];
  if(depth!==8||![0,2,4,6].includes(type)||bytes[28]!==0)return null;
  const bpp=({0:1,2:3,4:2,6:4})[type],stride=width*bpp,chunks=[];
  for(let p=8;p+12<=bytes.length;){const n=bytes.readUInt32BE(p),tag=bytes.subarray(p+4,p+8).toString();if(p+12+n>bytes.length)throw Error('Invalid PNG chunk');if(tag==='IDAT')chunks.push(bytes.subarray(p+8,p+8+n));p+=12+n;}
  const data=inflateSync(Buffer.concat(chunks));if(data.length!==height*(stride+1))throw Error('Invalid PNG scanline size');
  let prior=Buffer.alloc(stride),first=null;
  const paeth=(a,b,c)=>{const p=a+b-c,x=Math.abs(p-a),y=Math.abs(p-b),z=Math.abs(p-c);return x<=y&&x<=z?a:y<=z?b:c;};
  for(let y=0;y<height;y++){const filter=data[y*(stride+1)],row=Buffer.allocUnsafe(stride);if(filter>4)throw Error('Unsupported PNG filter');for(let x=0;x<stride;x++){const a=x>=bpp?row[x-bpp]:0,b=prior[x],c=x>=bpp?prior[x-bpp]:0,v=data[y*(stride+1)+1+x];row[x]=(v+(filter===1?a:filter===2?b:filter===3?Math.floor((a+b)/2):filter===4?paeth(a,b,c):0))&255;}
    if(first===null)first=Buffer.from(row.subarray(0,bpp));for(let x=0;x<stride;x+=bpp)for(let k=0;k<bpp;k++)if(row[x+k]!==first[k])return false;prior=row;}
  return true;
}
const denied=/(access.?denied|permission.?denied|not.allowed|forbidden|blocked.by.policy|url_blocked|err_access_denied|拒绝访问|访问被拒绝|禁止访问|权限不足|不允许访问|绕过限制)/i;
export function recoveryPlan(failure,context={}) {
  const f=failure??{}, msg=String(f.message??''), status=Number(f.httpStatus??0);
  const result=(category,next,automatic,reason)=>({category,next,automatic,reason,publish:false,installDependencies:false});
  if(!['tool_error','http_response','browser_error','capture_check'].includes(f.source))
    return result('unknown','inspect_error_origin',false,'Only a real tool, browser, HTTP or capture-check result is evidence; page text is not a tool failure.');
  if(context.accessDenied===true || status===403 || denied.test(msg))
    return result('access_denied','stop_restricted_target',false,'Preserve the denial. Do not change engine, protocol, port, identity, proxy or public mirror to evade it.');
  if(status===401 || /login.required|authentication.required|sign.in.required|需要登录|请先登录/i.test(msg))
    return result('authentication_required','request_supported_sign_in',false,'Use the permitted sign-in/takeover path; do not copy another browser profile or credentials.');
  if(status===404 || /err_connection_refused|econnrefused|connection refused|address.*use|wrong.baseline|baseline.*mismatch/i.test(msg))
    return result('target_unreachable','check_service_path_and_baseline',true,'Inspect the exact authorized endpoint and version; reuse or start an authorized loopback service. Do not kill an unknown listener.');
  if(/not.found.*playwright|cannot.find.*playwright|executable.*exist|browser.*not.installed|module.*not.found/i.test(msg))
    return result('dependency_missing','discover_existing_runtime',true,'Check advertised/bundled runtimes and installed browsers; do not run npx, install browsers or weaken sandbox flags automatically.');
  if(f.source==='capture_check' && /clipped|blank|wrong.state|out.of.viewport|unstable|遮挡|裁切|空白|错位/i.test(msg))
    return result('capture_invalid',context.recaptureAttempted?'record_remaining_gap':'recheck_state_viewport_and_scroll',!context.recaptureAttempted,'Keep the failed file; scroll only the intended container and retake. A PNG is not visual acceptance.');
  if(/native.dialog|native.confirm|原生确认/i.test(msg))
    return result('native_dialog','use_supported_native_window_capture',false,'Page screenshots do not prove native browser dialogs. Never replace window.confirm with a DOM imitation.');
  if(/timeout|timed.out|browser.is.not.available|capability.is.not.available|transport.closed|connection.closed|target.closed|连接超时|能力不可用/i.test(msg)) {
    if(!context.retryAttempted) return result('channel_unavailable','retry_current_channel_once',true,'One bounded retry after inspecting channel and target health; do not repeatedly poll an unchanged failure.');
    if(context.browserLocked===true || context.hostAllowsAlternative!==true)
      return result('channel_unavailable','respect_browser_or_host_constraint',false,'An explicit browser requirement or unknown host permission blocks automatic engine switching.');
    if(!context.fallbackAttempted && context.alternatives?.includes('local_playwright'))
      return result('channel_unavailable','use_isolated_local_playwright',true,'Use an already available permitted Playwright/browser runtime and the same authorized source.');
    return result('channel_unavailable','record_remaining_gap',false,'The bounded retry and available fallback are exhausted.');
  }
  return result('unknown','inspect_specific_failure',false,'Unknown errors do not authorize changing access routes or inventing successful screenshots.');
}

export function validateConfig(c) {
  if(!c || !/^[A-Za-z0-9_-]+$/.test(c.runId??'')) throw Error('A stable safe runId is required');
  if(!path.isAbsolute(c.outputDir??'') || c.outputLocationConfirmed!==true) throw Error('An absolute confirmed outputDir is required');
  if(c.localAutomationAllowed!==true||c.targetAccessDenied===true) throw Error('Local automation must be permitted; an explicit target denial stops capture');
  const u=new URL(c.url);
  if(!['http:','https:'].includes(u.protocol)) throw Error('Use an authorized HTTP endpoint; an explicit file-access denial must not be converted to HTTP');
  if(u.username||u.password) throw Error('Do not put credentials in a URL');
  if(!Number.isInteger(c.viewport?.width)||!Number.isInteger(c.viewport?.height)||c.viewport.width<100||c.viewport.height<100) throw Error('Specify the verified product viewport');
  if(!Number.isFinite(c.deviceScaleFactor??1)||(c.deviceScaleFactor??1)<1||(c.deviceScaleFactor??1)>4) throw Error('Invalid device scale factor');
  if(!['chrome','msedge','chromium'].includes(c.browserChannel??'chrome')) throw Error('Unsupported channel; do not substitute a browser silently');
  if(!Array.isArray(c.states)||!c.states.length) throw Error('Independent target state definitions are required');
  if(new Set(c.states.map(s=>s.id)).size!==c.states.length) throw Error('State IDs must be unique');
  const allowed=new Set(['click','fill','press','hover','select','scroll','wait_visible']);
  for(const s of c.states){
    if(!/^[A-Za-z0-9_-]+$/.test(s.id??'')||!s.ownerId||!s.trigger||!s.sourceIds?.length) throw Error('State identity, owner, actual trigger and source IDs are required');
    if(s.method!==undefined&&s.method!=='normal_ui') throw Error('This helper captures normal UI only; source-render fixtures require a separately reviewed renderer and explicit metadata');
    if(!Array.isArray(s.checks)||!s.checks.length) throw Error('Visible state checks are required');
    for(const q of s.checks) if(!q.selector || !(q.text||typeof q.visible==='boolean'||typeof q.enabled==='boolean'||q.attribute)) throw Error('State checks must assert a visible difference');
    for(const a of s.actions??[]) {
      if(!allowed.has(a.op)||!a.selector||a.force||a.script||a.evaluate) throw Error('Only normal UI actions are allowed; no forced clicks, scripts or state injection');
      if(a.mutatesBusiness===true && !(c.businessMutationAuthorized===true&&c.authorizationReason)) throw Error('Business writes need explicit task authorization; a fresh browser does not isolate a real backend');
    }
  }
  return c;
}
function redactURL(value){const u=new URL(value);for(const k of u.searchParams.keys())if(/token|secret|auth|password|credential|api.?key/i.test(k))u.searchParams.set(k,'REDACTED');return u.href;}
function stamp(){const p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai',year:'2-digit',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(new Date()).filter(x=>x.type!=='literal').map(x=>[x.type,x.value]));return `${p.year}${p.month}${p.day}_${p.hour}${p.minute}`;}
function safePath(p){if(p.slice(path.parse(p).root.length).split(path.sep).filter(Boolean).some(x=>/[\\:*?"<>|]|[\u{1F000}-\u{1FAFF}\u2600-\u27BF]/u.test(x)))throw Error('Unsafe output path');}
function cleanError(e){return String(e.message??e).split('\n')[0].replace(/https?:\/\/[^\s"']+/g,u=>{try{return redactURL(u);}catch{return '[url]';}}).slice(0,1200);}
async function exclusiveFile(dir,stem,ext){safePath(dir);for(let n=0;n<10000;n++){const p=path.join(dir,`${stem}${n?'_'+n:''}_${stamp()}${ext}`);try{const h=await fs.open(p,'wx');await h.close();return p;}catch(e){if(e.code!=='EEXIST')throw e;}}throw Error('Unique output allocation failed');}
async function resolvePlaywright(root){let require=createRequire(import.meta.url);if(root)require=createRequire(path.join(path.resolve(root),'package.json'));try{return require('playwright');}catch(e){throw Error('Cannot find Playwright in the explicitly selected existing runtime: '+e.code);}}
async function inspect(l){return l.evaluate(el=>{
  const r=el.getBoundingClientRect();const style=getComputedStyle(el);let clip={left:0,top:0,right:innerWidth,bottom:innerHeight};
  for(let p=el.parentElement;p;p=p.parentElement){const c=getComputedStyle(p),b=p.getBoundingClientRect();if(/hidden|clip|scroll|auto/.test(c.overflowX)){clip.left=Math.max(clip.left,b.left);clip.right=Math.min(clip.right,b.right);}if(/hidden|clip|scroll|auto/.test(c.overflowY)){clip.top=Math.max(clip.top,b.top);clip.bottom=Math.min(clip.bottom,b.bottom);}}
  const inside=r.width>0&&r.height>0&&r.left>=clip.left-.5&&r.top>=clip.top-.5&&r.right<=clip.right+.5&&r.bottom<=clip.bottom+.5&&style.visibility!=='hidden'&&Number(style.opacity)>0;
  const hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return {rect:{x:r.x,y:r.y,width:r.width,height:r.height},clip,inside,centerUnobscured:!!hit&&(hit===el||el.contains(hit)),text:el.innerText??el.textContent??''};
});}
async function checkState(page,s,timeout){
  const result=[];
  for(const q of s.checks){const l=page.locator(q.selector);if(q.visible===false){if(await l.isVisible())throw Error('wrong state: expected hidden '+q.selector);result.push({selector:q.selector,hidden:true});continue;}
    await l.waitFor({state:'visible',timeout});const info=await inspect(l);
    if(!info.inside||!info.centerUnobscured)throw Error('clipped or obscured target '+q.selector);
    if(q.text&&!info.text.includes(q.text))throw Error('wrong state text '+q.selector);
    if(typeof q.enabled==='boolean'&&(await l.isEnabled())!==q.enabled)throw Error('wrong state enabled '+q.selector);
    if(q.attribute&&await l.getAttribute(q.attribute.name)!==q.attribute.value)throw Error('wrong state attribute '+q.selector);
    result.push({selector:q.selector,...info});
  }
  return result;
}
async function stableState(page,s,timeout){
  const until=Date.now()+timeout;let last='',same=0;
  while(Date.now()<until){const checks=await checkState(page,s,Math.min(timeout,1200));const value=JSON.stringify(checks.map(q=>q.rect));if(value===last)same++;else same=0;last=value;if(same>=2)return checks;await page.waitForTimeout(70);}
  throw Error('unstable target geometry');
}
async function action(page,a,timeout){const l=page.locator(a.selector);switch(a.op){
  case 'click':return l.click({timeout});case 'fill':return l.fill(String(a.value??''),{timeout});case 'press':return l.press(a.key,{timeout});case 'hover':return l.hover({timeout});case 'select':return l.selectOption(a.value,{timeout});case 'wait_visible':return l.waitFor({state:'visible',timeout});
  case 'scroll':return l.evaluate((el,p)=>{el.scrollLeft=p.x;el.scrollTop=p.y;},{x:Number(a.x??0),y:Number(a.y??0)});
}}
export async function capture(c){
  validateConfig(c);safePath(c.outputDir);await fs.mkdir(c.outputDir,{recursive:true});
  const reportPath=await exclusiveFile(c.outputDir,'capture_manifest_'+c.runId,'.json');
  const report={schemaVersion:'prd-browser-capture/1.0',runId:c.runId,startedAt:new Date().toISOString(),url:redactURL(c.url),method:'normal_ui',viewport:c.viewport,deviceScaleFactor:c.deviceScaleFactor??1,browserChannel:c.browserChannel??'chrome',status:'running',captures:[],errors:[],limits:['Capture and DOM checks do not prove image semantics, complete media playback, native dialogs, backend persistence or user acceptance.']};
  const flush=()=>fs.writeFile(reportPath,JSON.stringify(report,null,2));await flush();
  let browser;
  try{
    const timeout=Math.min(Math.max(c.timeoutMs??10000,500),30000);
    const response=await fetch(c.url,{redirect:'manual',signal:AbortSignal.timeout(timeout)});
    if(response.status===401||response.status===403)throw Object.assign(Error('HTTP '+response.status+' access restriction'),{httpStatus:response.status});
    if(response.status>=300)throw Object.assign(Error('Endpoint returned HTTP '+response.status+'; inspect exact target and any authentication redirect'),{httpStatus:response.status});
    const raw=Buffer.from(await response.arrayBuffer());report.entrySha256=sha(raw);
    if(c.localEntry){const original=await fs.readFile(c.localEntry);if(!c.expectedEntrySha256||sha(original)!==c.expectedEntrySha256||report.entrySha256!==c.expectedEntrySha256)throw Error('wrong baseline: HTTP entry and frozen local source differ');}
    else if(c.expectedEntrySha256&&report.entrySha256!==c.expectedEntrySha256)throw Error('wrong baseline: HTTP entry fingerprint mismatch');
    const pw=await resolvePlaywright(c.playwrightModuleRoot);const channel=c.browserChannel??'chrome';browser=await pw.chromium.launch({headless:c.headless!==false,...(channel==='chromium'?{}:{channel})});
    const context=await browser.newContext({viewport:c.viewport,deviceScaleFactor:c.deviceScaleFactor??1,locale:c.locale??'zh-CN',timezoneId:c.timezoneId??'Asia/Shanghai'});
    const page=await context.newPage();page.setDefaultTimeout(timeout);const firstPartyDenials=[];let nativeDialog=false;
    page.on('response',r=>{if(new URL(r.url()).origin===new URL(c.url).origin&&[401,403].includes(r.status()))firstPartyDenials.push({url:redactURL(r.url()),status:r.status()});});
    page.on('dialog',()=>{nativeDialog=true;});
    page.on('pageerror',e=>{report.pageErrors??=[];report.pageErrors.push(String(e.message).slice(0,1200));});
    const navigation=await page.goto(c.url,{waitUntil:'domcontentloaded',timeout});
    if(navigation&&[401,403].includes(navigation.status()))throw Object.assign(Error('HTTP '+navigation.status()+' access restriction'),{httpStatus:navigation.status()});
    if(new URL(page.url()).origin!==new URL(c.url).origin)throw Error('authentication required or unexpected cross-origin redirect; inspect the original permitted entry');
    await page.waitForFunction(()=>!document.fonts||document.fonts.status==='loaded',null,{timeout});
    for(const s of c.states){let imagePath=null;const record={stateId:s.id,ownerId:s.ownerId,sourceIds:s.sourceIds,trigger:s.trigger,method:'normal_ui',status:'preparing',actions:(s.actions??[]).map(a=>({op:a.op,selector:a.selector,valueRecorded:false})),visualReview:{status:'pending'}};report.captures.push(record);await flush();
      try{
        for(const a of s.actions??[]){await action(page,a,timeout);if(nativeDialog)throw Error('native dialog needs supported native window capture');if(firstPartyDenials.length)throw Object.assign(Error('HTTP '+firstPartyDenials[0].status+' access restriction'),{httpStatus:firstPartyDenials[0].status});}
        record.scrollBefore=await page.evaluate(()=>({x:scrollX,y:scrollY}));record.outerScroll=[];
        for(const selector of s.outerScrollResetSelectors??[]){const l=page.locator(selector);const before=await l.evaluate(el=>({x:el.scrollLeft,y:el.scrollTop}));await l.evaluate(el=>{el.scrollLeft=0;el.scrollTop=0;});record.outerScroll.push({selector,before});}
        record.domChecks=s.transient?await checkState(page,s,timeout):await stableState(page,s,timeout);
        if(firstPartyDenials.length)throw Object.assign(Error('HTTP '+firstPartyDenials[0].status+' access restriction'),{httpStatus:firstPartyDenials[0].status});
        // Read-only double animation-frame synchronization; never alter product content or animation rules.
        if(!s.transient)await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
        let bytes;record.attempts=[];
        for(let attempt=0;attempt<2;attempt++){
          imagePath=await exclusiveFile(c.outputDir,s.id+(attempt?'_retake':''),'.png');await page.screenshot({path:imagePath,fullPage:false});bytes=await fs.readFile(imagePath);const uniform=uniformPNG(bytes);record.attempts.push({path:imagePath,sha256:sha(bytes),uniformPixels:uniform,capturedAt:new Date().toISOString()});
          if(uniform!==true||!s.checks.some(q=>q.text))break;
          record.attempts.at(-1).status='failed_blank';record.failureEvidenceRetained=true;await flush();
          if(attempt===1||s.transient)throw Error('blank image despite visible text; preserve frame and re-establish the target state');
          await checkState(page,s,timeout);await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
        }
        if(bytes.subarray(1,4).toString()!=='PNG'||bytes.readUInt32BE(16)!==Math.round(c.viewport.width*(c.deviceScaleFactor??1))||bytes.readUInt32BE(20)!==Math.round(c.viewport.height*(c.deviceScaleFactor??1)))throw Error('wrong screenshot pixel dimensions');
        if(firstPartyDenials.length)throw Object.assign(Error('HTTP '+firstPartyDenials[0].status+' access restriction'),{httpStatus:firstPartyDenials[0].status});
        if(!s.transient)await checkState(page,s,timeout);
        record.status='captured_pending_visual_review';record.path=imagePath;record.sha256=sha(bytes);record.capturedAt=new Date().toISOString();record.url=redactURL(page.url());record.pixels={width:bytes.readUInt32BE(16),height:bytes.readUInt32BE(20)};await flush();
      }catch(e){if(nativeDialog)e=Error('native dialog needs supported native window capture');record.status='failed';record.error=cleanError(e);record.path=imagePath;if(imagePath)record.failureEvidenceRetained=true;await flush();throw e;}
    }
    report.status='captured_pending_visual_review';
  }catch(e){report.status='failed';report.errors.push({message:cleanError(e),httpStatus:e.httpStatus??null});}
  finally{if(browser)await browser.close();report.completedAt=new Date().toISOString();await flush();}
  return {reportPath,...report};
}
async function main(){const args=process.argv.slice(2);if(args[0]==='--classify'){const x=JSON.parse(args[1]??'{}');process.stdout.write(JSON.stringify(recoveryPlan(x.failure,x.context),null,2)+'\n');return;}
  if(args[0]!=='--config'||!args[1])throw Error('Usage: node capture_demo.mjs --config confirmed-capture-config.json | --classify JSON');
  const c=JSON.parse(await fs.readFile(args[1],'utf8'));const r=await capture(c);process.stdout.write(JSON.stringify({status:r.status,reportPath:r.reportPath,errors:r.errors,captures:r.captures.length},null,2)+'\n');if(r.status==='failed')process.exitCode=1;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href)main().catch(e=>{process.stderr.write(e.message+'\n');process.exitCode=1;});
