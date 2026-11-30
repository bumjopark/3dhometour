import {lstatSync, readdirSync, realpathSync, unlinkSync} from 'node:fs';
import {join} from 'node:path';

export const videoExtensions=new Set(['.mp4','.m4v','.mov','.webm','.mkv']);
export const videoUpload=/^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}\.(?:mp4|m4v|mov|webm|mkv)$/;
export const localUpload=v=>v && typeof v==='object' && typeof v.upload==='string' && videoUpload.test(v.upload);
const storedUpload=/^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}\.(?:mp4|m4v|mov|webm|mkv|png|jpg|jpeg|webp|bmp|tif|tiff)(?:\.part)?$/;
export function removeUpload(directory,name){
  if(!storedUpload.test(name))return;
  if(realpathSync(directory)!==directory)return;
  try{unlinkSync(join(directory,name));}catch(error){if(error.code!=='ENOENT')throw error;}
}
export function cleanStale(directory,kept){
  for(const name of readdirSync(directory)){
    if(!storedUpload.test(name) || kept.has(name))continue;
    if(Date.now()-lstatSync(join(directory,name)).mtimeMs>=24*60*60*1000)removeUpload(directory,name);
  }
}
