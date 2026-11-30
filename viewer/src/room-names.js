// Apartment plan labels. Each # stands for a number printed on the plan.
const roomNames = new Map(Object.entries({
  '거실': 'Living room',
  '현관': 'Entryway',
  '침실': 'Bedroom',
  '침실#': 'Bedroom #',
  '침실#(안방)': 'Bedroom # (primary)',
  '침실##통합옵션': 'Bedrooms # + # (combined option)',
  '안방': 'Primary bedroom',
  '주방': 'Kitchen',
  '식당': 'Dining room',
  '주방식당': 'Kitchen / dining room',
  '식당주방': 'Kitchen / dining room',
  '욕실': 'Bathroom',
  '욕실#': 'Bathroom #',
  '부부욕실': 'En suite bathroom',
  '안방욕실': 'En suite bathroom',
  '공용욕실': 'Shared bathroom',
  '가족욕실': 'Family bathroom',
  '드레스룸': 'Walk-in closet',
  '드레스실': 'Walk-in closet',
  '대형드레스룸': 'Large walk-in closet',
  '실외기실': 'A/C unit room',
  '실외기공간': 'A/C unit space',
  '실외기실대피공간': 'A/C unit room / refuge area',
  '다용도실': 'Utility room',
  '다용도실#': 'Utility room #',
  '알파룸': 'Flex room',
  '알파공간': 'Flex space',
  '발코니': 'Balcony',
  '발코니#': 'Balcony #',
  '발코니#다용도실': 'Balcony # / utility room',
  '안방발코니': 'Primary bedroom balcony',
  '오픈발코니': 'Open balcony',
  '복도': 'Hallway',
  '공용복도': 'Shared hallway',
  '팬트리': 'Pantry',
  '현관팬트리': 'Entry pantry',
  '주방팬트리': 'Kitchen pantry',
  '현관창고': 'Entry storage',
  '파우더': 'Vanity area',
  '파우더룸': 'Vanity area',
  '케어룸': 'Care room',
  // Exclusion labels also appear over the 3D plan.
  '설비공간': 'Service space',
  '욕실#드레스룸제한': 'Bathroom # / walk-in closet (restricted)',
  '욕실#제한': 'Bathroom # (restricted)',
  '욕실#출입제한': 'Bathroom # (restricted)',
  '발코니#팬트리제한': 'Balcony # / pantry (restricted)',
  '수납구역제한': 'Storage area (restricted)',
  '발코니#대피공간제한': 'Balcony # / refuge area (restricted)',
  '팬트리#개옵션제한': '# pantries (optional, restricted)',
  '발코니#제한': 'Balcony # (restricted)',
  '드레스룸상부제한': 'Upper closet area (restricted)',
  '발코니#실외기실제한': 'Balcony # / A/C unit room (restricted)',
  '다용도실#출입제한': 'Utility room # (restricted)',
  '다용도실#실외기실제한': 'Utility room # / A/C unit room (restricted)',
  '드레스룸부부욕실제한': 'Walk-in closet / en suite bathroom (restricted)',
  '공용욕실제한': 'Shared bathroom (restricted)',
  '발코니실외기실제한': 'Balcony / A/C unit room (restricted)',
  '유상옵션팬트리제한': 'Optional upgrade pantry (restricted)'
}));

function lookup(name) {
  if (name.includes('#')) return undefined;
  const key = name.replace(/\d+/g, '#').replace(/[\s/·]+/g, '');
  return roomNames.get(key);
}

export function hasRoomName(name) {
  return lookup(name) !== undefined;
}

export function roomName(name, lang) {
  if (lang !== 'en') return name;
  const template = lookup(name);
  if (template === undefined) return name;
  const numbers = name.match(/\d+/g) || [];
  let index = 0;
  return template.replace(/#/g, () => numbers[index++]);
}

export function roomNameNode(name, lang) {
  if (lang !== 'en' || hasRoomName(name)) return document.createTextNode(roomName(name, lang));
  const original = document.createElement('span');
  original.lang = 'ko';
  original.dataset.homeText = '';
  original.textContent = name;
  return original;
}
