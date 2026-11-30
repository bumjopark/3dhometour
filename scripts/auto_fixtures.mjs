#!/usr/bin/env node
import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {addRequiredFixtures} from '../viewer/src/automatic-fixtures.js';
import {resolveBathroomCard,resolveVlmBathroomCard} from '../viewer/src/bathroom-card.js';
import {rejectionSummary} from '../viewer/src/rejections.js';
const [input,output,rulesPath='configs/automation/default-rules.json']=process.argv.slice(2);
if(!input||!output||existsSync(output))throw Error('Usage: INPUT NEW-OUTPUT-DIRECTORY [RULES]');
mkdirSync(output,{recursive:true});
const raw=readFileSync(input),rules=JSON.parse(readFileSync(rulesPath)),settingsRaw=readFileSync(rules.required_fixtures.settings),settings=JSON.parse(settingsRaw),home=JSON.parse(raw);
const hash=b=>createHash('sha256').update(b).digest('hex');
try{
  const option=name=>{const i=process.argv.indexOf(name);return i<0?null:process.argv[i+1];},cardPath=option('--input-card'),auditPath=option('--plan-audit'),cardSource=option('--card-source');
  let card=null;
  if(cardPath){
    const inputCard=JSON.parse(readFileSync(cardPath));
    const audit=(inputCard.bathrooms?.length||cardSource==='vlm-card')?JSON.parse(readFileSync(auditPath)):null;
    if(audit&&inputCard.plan&&hash(readFileSync(inputCard.plan))!==audit.source_plan_sha256)throw Error('Input card and OCR plan hash differ');
    card=cardSource==='vlm-card'?resolveVlmBathroomCard(home,inputCard,audit):resolveBathroomCard(home,inputCard,audit);
    if(card){Object.assign(card,{path:cardPath,sha256:hash(readFileSync(cardPath)),planAuditPath:auditPath,planAuditSha256:hash(readFileSync(auditPath))});if(!card.gate_passed)throw Error('Four or more unmatched bathroom card entries');}
    // WO-162: kinds decided from printed names fall back to the size rule when they do not fit.
    if(card&&cardSource){if(!['printed-name-rule','vlm-card'].includes(cardSource))throw Error('Unknown card source');Object.assign(card,{source:cardSource,fallbackToSizeRule:true});}
  }
  const report=addRequiredFixtures(home,settings,rules.furniture.start_view,card);
  if(card)report.bathroomCard=card;
  report.rejectedCandidates=rejectionSummary();
  if(card)report.bathroomCard.codeSha256=hash(readFileSync('viewer/src/bathroom-card.js'));
  Object.assign(report,{inputSha256:hash(raw),rulesPath,rulesSha256:hash(readFileSync(rulesPath)),settingsPath:rules.required_fixtures.settings,settingsSha256:hash(settingsRaw),
    codeSha256:Object.fromEntries(['scripts/auto_fixtures.mjs','viewer/src/automatic-fixtures.js','viewer/src/bathroom-layout.js','viewer/src/bathroom-wall-ledges.js','viewer/src/bathroom-view.js','viewer/src/room-footprint.js','viewer/src/bathroom-recovery.js','viewer/src/rejections.js'].map(p=>[p,hash(readFileSync(p))]))});
  writeFileSync(output+'/home.json',JSON.stringify(home,null,2)+'\n');
  writeFileSync(output+'/report.json',JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify({home:home.id,openings:report.openings.length,placements:report.placements.map(f=>f.kind),omitted:report.omitted,clearance:report.startView.selected.sector.distance}));
}catch(e){writeFileSync(output+'/report.json',JSON.stringify({status:'failed',error:e.message,inputSha256:hash(raw)},null,2)+'\n');throw e;}
