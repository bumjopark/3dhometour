// A catalog controls discovery, not the lifetime of previously shared URLs.
// Hidden homes must still be local JSON files with an exact matching safe id.
import {t} from './tour-text.js';

export async function selectCatalogHome(homes,requested,fetchHome=fetch){
  if(!homes.length)throw Error(t('noHomes'));
  const listed=homes.find(item=>item.id===requested);if(listed)return listed;
  if(typeof requested==='string' && /^[a-z0-9][a-z0-9-]{0,94}$/.test(requested)){
    const url='./homes/'+requested+'.json';
    try{
      const response=await fetchHome(url);
      if(response.ok){const home=await response.json();if(home.id===requested && typeof home.title==='string')return {id:requested,url,label:t('unlistedPrefix', {}, 'ko')+home.title,title:home.title,hiddenFromCatalog:true};}
    }catch{/* An absent legacy URL retains the existing first-home fallback. */}
  }
  return homes[0];
}
