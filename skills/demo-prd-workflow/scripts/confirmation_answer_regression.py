#!/usr/bin/env python3
"""Check actual confirmation script for lossless accepted notes and honest decision status."""
import argparse,json,subprocess,shutil
from pathlib import Path

def run(module, node):
    source=module.read_text(); start=source.index("JS = r'''")+len("JS = r'''"); script=source[start:source.index("'''",start)]
    harness=r'''
const fs=require('fs'),vm=require('vm');const script=JSON.parse(fs.readFileSync(0,'utf8'));let checks=[];
const test=(name,fn)=>{try{fn();checks.push({name,passed:true})}catch(e){checks.push({name,passed:false,error:e.message})}};
for(const domain of ['reservation','billing']){
const e={id:domain+'-rule',originalId:'original',moduleId:domain,moduleName:domain,kind:'rule_completion',question:'Rule?',currentFacts:['Known'],suggestion:['Proposal'],suggestionHash:'h',adoptionScope:'complete',missingAfterAdoption:[],impact:'Review later',dependsOn:[]};const data={entries:[e],projectId:domain,projectTitle:domain,baselineVersion:'v1',baselineHash:'b',ledgerHash:'l',catalogHash:'c',suggestionVersion:'v1',initialPrd:{path:'review.docx',sha256:'d'}};
let area={disabled:true},status={textContent:''};const card={dataset:{},querySelector:s=>s==='textarea'?area:status,querySelectorAll:()=>[]};const c={Intl,Date,Set,Map,document:{getElementById:id=>id==='catalog-data'?{textContent:JSON.stringify(data)}:card}};vm.createContext(c);vm.runInContext(script.slice(0,script.indexOf('function notify')),c);vm.runInContext(script.slice(script.indexOf('function statusText'),script.indexOf('function filterCards')),c);const exec=s=>vm.runInContext(s,c),id=e.id;
function set(choice,note){c.value={choice,note,updatedAt:null};exec('answers[DATA.entries[0].id]=value');}
function assert(value,msg){if(!value)throw Error(msg)}
test(domain+':accepted-note-export-import-roundtrip',()=>{set('accept','Preserve this exact supplemental note.');const s=exec('makeSnapshot()');c.snapshot=s;const restored=exec('validateSnapshot(snapshot)');assert(restored[id].choice==='accept'&&restored[id].note===c.value.note,'accepted note was lost');});
test(domain+':accepted-note-is-pending-review',()=>assert(exec('derived(DATA.entries[0],answers[DATA.entries[0].id])')==='accepted_with_note_pending_review','supplement counted as complete'));
test(domain+':accepted-note-editor-enabled',()=>{exec('updateCard(DATA.entries[0].id)');assert(area.disabled===false,'accepted note cannot be entered')});
test(domain+':complete-without-note-remains-complete',()=>{set('accept','');assert(exec('derived(DATA.entries[0],answers[DATA.entries[0].id])')==='accepted_complete','complete proposal status changed')});
test(domain+':principle-never-complete',()=>{exec("DATA.entries[0].adoptionScope='principle_only'");assert(exec('derived(DATA.entries[0],answers[DATA.entries[0].id])')==='accepted_principle','principle counted as complete')});
test(domain+':custom-note-required',()=>{set('custom',' ');c.snapshot=exec('makeSnapshot()');let rejected=false;try{exec('validateSnapshot(snapshot)')}catch{rejected=true}assert(rejected,'empty custom accepted')});
test(domain+':custom-note-editor-enabled',()=>{exec('updateCard(DATA.entries[0].id)');assert(area.disabled===false,'custom editor disabled')});
test(domain+':ignored-note-not-applied',()=>{set('ignore','inactive note');exec('updateCard(DATA.entries[0].id)');assert(area.disabled===true&&exec('makeSnapshot().entries[0].answer.note')==='','ignored note exported as active')});
test(domain+':unanswered-note-disabled',()=>{set(null,'');exec('updateCard(DATA.entries[0].id)');assert(area.disabled===true,'unanswered note enabled')});
test(domain+':bad-import-preserves-answer',()=>{set('accept','Do not lose this');let before=exec('JSON.stringify(answers)');c.snapshot=exec('makeSnapshot()');c.snapshot.baselineHash='other';let rejected=false;try{exec('validateSnapshot(snapshot)')}catch{rejected=true}assert(rejected&&before===exec('JSON.stringify(answers)'),'bad import mutated existing answer')});
}
console.log(JSON.stringify({passed:checks.every(x=>x.passed),assertions:checks.length,checks,boundary:'Actual snapshot, validation and card-state functions in an isolated JS context; not a real browser save/download test.'}));
'''
    result=subprocess.run([node,'-e',harness],input=json.dumps(script),text=True,capture_output=True)
    if result.returncode: raise RuntimeError(result.stderr)
    return json.loads(result.stdout)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--module',type=Path,default=Path(__file__).with_name('confirmation_page.py'));ap.add_argument('--node',default=shutil.which('node'));ap.add_argument('--out',type=Path);a=ap.parse_args()
    if not a.node:ap.error('node executable required')
    report=run(a.module,a.node)
    if a.out:a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({'passed':report['passed'],'assertions':report['assertions'],'failed':[x['name'] for x in report['checks'] if not x['passed']]},ensure_ascii=False));raise SystemExit(0 if report['passed'] else 1)
