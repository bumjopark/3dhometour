#!/usr/bin/env node
import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';
import {dirname} from 'node:path';import {createHash} from 'node:crypto';
import {screenDraft} from '../viewer/src/draft-screening.js';import {applyWindowStarts} from '../viewer/src/window-start.js';
const [input,output,...flags]=process.argv.slice(2);if(!input||!output||existsSync(output))throw Error('Use INPUT NEW-REPORT [--report-only]');
const bytes=readFileSync(input),home=JSON.parse(bytes);applyWindowStarts(home);
const result=screenDraft(home);result.home_sha256=createHash('sha256').update(bytes).digest('hex');
result.settings_path='configs/automation/draft-screening.json';result.settings_sha256=createHash('sha256').update(readFileSync(result.settings_path)).digest('hex');
result.effective_room_starts='Same approved window start transform as public viewer; input JSON unchanged';
mkdirSync(dirname(output),{recursive:true});writeFileSync(output,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({home:home.id,passed:result.passed,errors:result.errors.length}));
if(!result.passed&&!flags.includes('--report-only'))process.exitCode=1;
