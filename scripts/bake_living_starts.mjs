#!/usr/bin/env node
/** Store the existing window search in generator output, without changing viewer defaults. */
import {readFileSync, writeFileSync, existsSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {resolve} from 'node:path';
import {automaticStart, photoWindowStart, centralViewClearance} from '../viewer/src/automatic-view.js';
import {largestRoomWindow} from '../viewer/src/window-start.js';
export const CODE_PATHS = ['scripts/living_starts.py','scripts/bake_living_starts.mjs',
  'viewer/src/automatic-view.js','viewer/src/window-start.js','viewer/src/navigation.js',
  'viewer/src/room-boundaries.js','viewer/src/furnishing-catalog.js',
  'configs/automation/default-rules.json','configs/automation/living-window-start.json'];
const defaults=JSON.parse(readFileSync(new URL('../configs/automation/default-rules.json',import.meta.url)));
const fallback=JSON.parse(readFileSync(new URL('../configs/automation/living-window-start.json',import.meta.url)));
export function applyLivingStarts(home,{parameters=defaults.furniture.start_view,policy=fallback}={}) {
  if(!Number.isFinite(policy.fallback_minimum_clearance)||policy.fallback_minimum_clearance<2||!Number.isFinite(policy.fallback_clearance_slack))throw Error('Invalid living fallback policy');
  const rows=[];
  for(const room of home.rooms.filter(r=>r.autoKind==='living')) {
    const old={spawn:room.spawn,yaw:room.yaw,pitch:room.pitch},window=largestRoomWindow(home,room);
    const row={room:room.id,button:room.name,rule:'maintain',before:old,window:window?.id??null,reason:null};
    let candidate;
    if(!window)row.reason='No living-room window';
    else {
      try {candidate=automaticStart(home,parameters,{roomId:room.id,window}).selected;row.rule='3m';}
      catch(error) {
        row.strict_reason=error.message;
        try {
          const p=photoWindowStart(home,parameters,{roomId:room.id,window,clearance_slack:policy.fallback_clearance_slack}).selected;
          row.fallback_clearance=centralViewClearance(p,p.yaw,home,{sector_degrees:60,maximum:parameters.maximum}).sector.distance;
          if(row.fallback_clearance>=policy.fallback_minimum_clearance){candidate=p;row.rule='fallback';}
          else row.reason='Fallback front 60-degree clearance below configured floor';
        }catch(error){row.reason=error.message;}
      }
    }
    if(candidate){room.spawn=[candidate.x,candidate.z];room.yaw=candidate.yaw;room.pitch=candidate.pitch;home.start={x:candidate.x,z:candidate.z,yaw:candidate.yaw,pitch:candidate.pitch};}
    row.pose={x:room.spawn[0],z:room.spawn[1],yaw:room.yaw??0,pitch:room.pitch??0};
    row.clearance=centralViewClearance(row.pose,row.pose.yaw,home,{sector_degrees:60,maximum:parameters.maximum}).sector.distance;
    rows.push(row);
  }
  return rows;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  const [input,output,reportPath,rulesPath]=process.argv.slice(2);
  if(!input||!output||!reportPath||existsSync(output)||existsSync(reportPath))throw Error('Usage: INPUT NEW-OUTPUT NEW-REPORT [RULES]');
  const home=JSON.parse(readFileSync(input)),rules=rulesPath?JSON.parse(readFileSync(rulesPath)):defaults;
  const rooms=applyLivingStarts(home,{parameters:rules.furniture.start_view});
  const hash=p=>createHash('sha256').update(readFileSync(p)).digest('hex');
  const report={rooms,fallback_count:rooms.filter(r=>r.rule==='fallback').length,code:Object.fromEntries(CODE_PATHS.map(p=>[p,hash(new URL('../'+p,import.meta.url))])),rules_sha256:rulesPath?hash(rulesPath):hash(new URL('../configs/automation/default-rules.json',import.meta.url))};
  writeFileSync(output,JSON.stringify(home,null,2)+'\n');writeFileSync(reportPath,JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify(rooms));
}
