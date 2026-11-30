#!/usr/bin/env node
/** Bake the common bedroom doorway start (user v8, section 0-1) into an automatic home. */
import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {applyDoorwayStarts} from '../viewer/src/doorway-start.js';
const [input,output,reportPath]=process.argv.slice(2);
if(!input||!output||!reportPath||existsSync(output))throw Error('Usage: INPUT NEW-OUTPUT REPORT');
const home=JSON.parse(readFileSync(input));
const reports=applyDoorwayStarts(home,{start:'doorway'});
writeFileSync(output,JSON.stringify(home,null,2)+'\n');
writeFileSync(reportPath,JSON.stringify({rule:'doorway (v8 common default for automatic bedrooms)',rooms:reports.map(r=>({room:r.room,button:r.button,status:r.status,reason:r.reason??null,selected:r.selected?{x:r.selected.x,z:r.selected.z,yaw:r.selected.yaw,pitch:r.selected.pitch}:null}))},null,2)+'\n');
console.log(JSON.stringify(reports.map(r=>[r.room,r.status])));
