#!/usr/bin/env node
/** Apply a data-only furniture placement to an immutable base home. */
import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';
import {dirname,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {validateHome} from '../viewer/src/validate-home.js';
const args=process.argv.slice(2),value=k=>args[args.indexOf(k)+1];
if(!args.includes('--config')||!args.includes('--output'))throw Error('Usage: --config file --output NEW-home.json');
const configPath=value('--config'),output=value('--output');if(existsSync(output))throw Error('Output exists; use a new experiment path.');
const hash=b=>createHash('sha256').update(b).digest('hex'),configBytes=readFileSync(configPath),config=JSON.parse(configBytes),baseBytes=readFileSync(config.base),home=JSON.parse(baseBytes);
for(const k of ['id','title','description','furnishings'])home[k]=config[k];
// A window photograph can contain opaque indoor furniture/curtains projected
// across its glazing. A reviewed exclusion removes that overlay only; the
// window frame, glass, adjacent wall photos and geometry remain untouched.
for(const id of config.omitWindowPhotoPanels || []) {
  const panel=home.meshInterior?.fixtures.find(f=>f.id===id);
  const window=home.meshInterior?.fixtures.find(f=>f.id===id.replace(/-photo$/,'') && ['window','living-window'].includes(f.type));
  if(!panel || panel.type!=='photo-panel' || !window)throw Error('Only a named window photo overlay can be omitted: '+id);
  home.meshInterior.fixtures=home.meshInterior.fixtures.filter(f=>f.id!==id);
}
home.furnishingProvenance={baseId:JSON.parse(baseBytes).id,baseSha256:hash(baseBytes),config:configPath,configSha256:hash(configBytes),catalogSha256:hash(readFileSync(new URL('../viewer/src/furnishing-catalog.js',import.meta.url))),reconstructed:false};
if(config.omitWindowPhotoPanels?.length)home.furnishingProvenance.omittedWindowPhotoPanels=config.omitWindowPhotoPanels;
for(const [id,bounds] of Object.entries(config.roomBounds || {})) {const room=home.rooms.find(r=>r.id===id);if(!room)throw Error('Unknown room '+id);room.bounds=bounds;}
for(const [id,view] of Object.entries(config.roomViews || {})) {const room=home.rooms.find(r=>r.id===id);if(!room)throw Error('Unknown room '+id);room.spawn=view.spawn;room.yaw=view.yaw;room.pitch=view.pitch??0;}
if(config.start)home.start=config.start;
validateHome(home);mkdirSync(dirname(resolve(output)),{recursive:true});const bytes=JSON.stringify(home,null,2)+'\n';writeFileSync(output,bytes,{flag:'wx'});
console.log(JSON.stringify({home:home.id,placements:home.furnishings.length,bytes:Buffer.byteLength(bytes),sha256:hash(bytes),config:configPath,...home.furnishingProvenance}));
