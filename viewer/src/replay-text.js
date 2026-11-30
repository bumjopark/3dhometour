export function formatDuration(seconds, lang='ko') {
  const whole = Math.round(seconds), m = Math.floor(whole / 60), s = whole % 60;
  if(lang==='en')return m ? (s ? `${m}m ${s}s` : `${m}m`) : `${s}s`;
  return m ? (s ? `${m}분 ${s}초` : `${m}분`) : `${s}초`;
}

export function speedLabel(speed, lang='ko') {
  if (!Number.isFinite(speed) || speed <= 0) return '';
  if(lang==='en')return speed >= 1.5 ? `×${Math.round(speed)} faster` : speed < .7 ? 'Slow motion' : 'Real time';
  return speed >= 1.5 ? `×${Math.round(speed)} 빠르게` : speed < 0.7 ? '천천히 보기' : '실제 속도';
}

export function describeStage(stage, lang='ko') {
  if(lang==='en')return englishDescription(stage) + (stage.fallback && stage.id!=='ext-photo' ? ' No matching frame was found. The example view is used.' : '');
  const text = describeStageCore(stage);
  return stage.fallback && stage.id !== 'ext-photo' ? `${text} 맞는 장면이 없어 창밖은 예시 풍경으로 둬요.` : text;
}

function describeStageCore(stage) {
  switch (stage.id) {
    case 'card': return `도면에서 방 이름 ${stage.count}개와 욕실 종류를 읽음`;
    case 'read': return `도면에서 방 이름·치수 글자를 찾아 읽어요. 글자 ${stage.count}개를 읽었어요.`;
    case 'outline': return stage.dimension ? `집 외곽선을 따고, 치수 ${stage.dimension.text}을(를) ${stage.dimension.meters} m로 읽어 축척을 정해요.` : '집 외곽선을 따고, 전용면적으로 축척을 정해요.';
    case 'rooms': return `벽선과 방 이름으로 방 ${stage.rooms.length}개를 나누고 벽 ${stage.walls.length}개를 세워요.`;
    case 'openings': return `벽 틈에서 문 ${stage.doors.length}개, 바깥 벽의 밝은 구간에서 창 ${stage.windows.length}개를 찾아요.`;
    case 'furniture': return `방 종류와 크기에 맞춰 예시 가구 ${stage.items.length}개를 놓아요. 실제 가구 위치는 아니에요.`;
    case 'fixtures': return `욕실 설비와 현관문을 확인해 ${stage.items.length}개를 놓아요.${stage.bathKinds === 'printed-names' ? ' 욕조·샤워는 도면의 욕실 이름으로 정해요.' : ''}`;
    case 'video': {
      const rooms = new Set(stage.clips.map(c => c.room)).size;
      return `영상 장면 ${stage.samples}개를 AI로 판독해(질문 ${stage.qwen}번) 방 ${rooms}곳에 영상 구간 ${stage.clips.length}개를 붙여요.`;
    }
    case 'walk': return `현관에서 모든 방까지 걸어갈 수 있는지 길을 찾아요. ${stage.reachable}/${stage.rooms} 통과.`;
    case 'check': {
      const n = Object.values(stage.issues || {}).reduce((a, b) => a + b, 0);
      return stage.passed ? '가구·문·벽을 자동 점검해요. 통과.' : `가구·문·벽을 자동 점검해요. 확인 필요 ${n}건은 사람이 이어서 봐요.`;
    }
    case 'ext-search': return stage.reused ? `지난 실행에서 고른 같은 단지 영상 ${stage.chosen}개를 다시 써요. 검색 결과가 바뀌어도 같은 장면으로 판정해요.`
      : `같은 단지 영상을 검색해요(검색 ${stage.queries}번, 결과 ${stage.results}개). 영상 ${stage.chosen}개를 골라 ${stage.downloaded}개를 받았어요.`;
    case 'ext-scan': return `GPU로 영상 장면 ${stage.frames}장을 훑어 창밖이 화면을 채운 장면을 찾아요. ${stage.passing}장 통과${stage.decodeDefects ? `, 읽지 못한 영상 ${stage.decodeDefects}개` : ''}.`;
    case 'ext-room': return `창밖 장면 앞뒤를 AI로 보고(질문 ${stage.qwen}번) 어느 방인지 읽어요. 거실 장면 ${stage.living}장.` +
      (stage.viewQwen === undefined ? '' : ` 그 장면이 집 안 창에서 찍은 것인지 한 번 더 물어요(질문 ${stage.viewQwen}번). ${stage.inside ? '집 안 창 장면을 골랐어요.' : '모두 드론·바깥 장면이었어요.'}`);
    case 'ext-photo': {
      const near = stage.coverage?.near, start = stage.coverage?.start;
      const pct = v => v === undefined ? '-' : `${Math.round(v * 100)}%`;
      return `거실 창에 붙여 보고 창을 얼마나 덮는지 재요(시작 ${pct(start)}, 창 앞 1m ${pct(near)}). ${stage.passed ? '기준을 넘어 자동으로 채택했어요.' : '기준에 못 미쳐 예시 풍경으로 둬요.'}`;
    }
    default: return '';
  }
}

const titles=[
 ['card','도면 입력 카드 읽기','Read the input card'],['read','도면 글자 읽기','Read plan labels'],['outline','바깥 외곽과 축척','Trace the outline and scale'],
 ['rooms','방과 벽 나누기','Divide rooms and walls'],['openings','문과 창 찾기','Find doors and windows'],['furniture','예시 가구 놓기','Place example furniture'],
 ['fixtures','욕실 설비와 현관문','Fit bathrooms and entry doors'],['video','영상에서 방 찾기','Match video clips'],['walk','걸어서 확인','Check paths'],
 ['check','자동 점검','Review the layout'],['ext-search','같은 단지 영상 찾기','Find exterior footage'],['ext-scan','창밖 장면 훑기','Scan window views'],
 ['ext-room','앞뒤 장면으로 방 읽기','Identify the room'],['ext-photo','거실 창에 붙이기','Test the window photo'],
];
export const stageIds=titles.map(r=>r[0]);
export function stageTitle(stage,lang){const r=titles.find(r=>r[0]===stage.id);return lang==='en'?(r?.[2]??stage.id):(stage.title??r?.[1]??stage.id);}
const translations=new Map([
 ['창밖은 예시 건물입니다(맞는 영상 장면을 찾지 못함)','Example buildings are shown because no suitable frame was found.'],
 ['같은 단지 다른 세대 영상 · 세대·층·방향 미확인','Footage from another home in the same complex. Unit, floor and orientation are unverified.'],
 ['이후 사람이 확인·보정을 거쳐 지금의 집이 됐어요. 창밖 사진, 시작 위치, 방 이름 다듬기 같은 단계예요.','The published home includes human review of the window photo, starting pose and room names.'],
 ['사람 손 없이 자동으로 완성됐어요. 도면 읽기부터 창밖까지 모두 자동 규칙으로 정했어요.','The home was built automatically, from reading the plan to choosing the view.'],
]);
export const recordText=(s,lang)=>lang==='en'?(translations.get(s)??s):s;
export const replayText={
 ko:{actual:'실제 걸린 시간',skip:'건너뛰기',video:'영상',scenery:'예시 풍경',photoAlt:'자동 채택된 창밖 사진',photoCaption:'자동 채택된 거실 창밖 사진',step:'단계',withPrep:'단계 사이 준비 포함',preparation:'단계 사이 준비 시간까지 포함한 시간이에요.',outside:'창밖: ',offer:'▶ 구축 과정 보기',
 intro:l=>`평면도 ${l.inputs?.plans??1}장과 영상 ${l.inputs?.videos??1}개로 ${l.final==='automatic'?'사람 손 없이 ':''}집을 짓는 과정`,compressed:(a,b)=>`실제 ${a} → ${b}로 다시보기`,finished:(f,t)=>`${f==='automatic'?'자동 완성 · ':''}실제 실행 ${t}`},
 en:{actual:'Actual elapsed time',skip:'Skip replay',video:'Video',scenery:'Example view',photoAlt:'Selected window photo',photoCaption:'Selected living room window view',step:'stages',withPrep:'Includes preparation',preparation:'Includes preparation between stages.',outside:'Window view: ',offer:'▶ Watch build replay',
 intro:l=>`Building from ${l.inputs?.plans??1} plan and ${l.inputs?.videos??1} video(s)`,compressed:(a,b)=>`Actual time ${a} · Replay ${b}`,finished:(f,t)=>`Completed in ${t}`},
};
function englishDescription(s){
 switch(s.id){
 case 'card':return `Read ${s.count} room names and the bathroom fixture types.`;
 case 'read':return `Read ${s.count} labels and dimensions printed on the plan.`;
 case 'outline':return s.dimension?`Traced the outline using the printed dimension ${s.dimension.text} (${s.dimension.meters} m).`:'Traced the outline and estimated scale from floor area.';
 case 'rooms':return `Placed ${s.rooms.length} rooms and ${s.walls.length} walls.`;
 case 'openings':return `Located ${s.doors.length} doors and ${s.windows.length} windows.`;
 case 'furniture':return `Placed ${s.items.length} pieces of example furniture based on room size and type.`;
 case 'fixtures':return `Checked the bathrooms and entry door. Placed ${s.items.length} fixtures.`;
 case 'video':return `Read ${s.samples} video scenes and linked ${s.clips.length} clips to rooms.`;
 case 'walk':return `Reached ${s.reachable} of ${s.rooms} rooms from the entry.`;
 case 'check':return s.passed?'Layout checks passed.':`Layout review found ${Object.values(s.issues||{}).reduce((a,b)=>a+b,0)} issues.`;
 case 'ext-search':return `Selected ${s.chosen} videos and downloaded ${s.downloaded}.`;
 case 'ext-scan':return `Scanned ${s.frames} frames, of which ${s.passing} met the view criteria.`;
 case 'ext-room':return `Found ${s.living} living room frames among the nearby scenes.`;
 case 'ext-photo':return s.passed?'The photo met the window coverage threshold.':'The photo did not meet the coverage threshold.';
 default:return '';
 }
}
const livePairs={
 queue:['작업 줄','Build queue'], heading:['구축 단계','Build stages'], elapsed:['현재 단계 시간','Current stage time'],total:['전체 시간','Total time'],cost:['기록된 비용','Recorded cost'],waiting:['도면을 기다리는 중','Waiting for the plan'],preview:['도면과 글자 위치','Plan and detected text'],done:['끝남','Done'],now:['진행 중','In progress'],pending:['남음','Pending'],scenes:['판독한 장면','Scenes read'],window:['창밖 조사','Window footage'],prepare:['입력 준비','Preparing inputs'],search:['영상 검색','Video search'],download:['영상 받기','Download'],scan:['장면 훑기','Frame scan'],frames:['장면 고르기','Frame selection'],neighbors:['앞뒤 장면','Nearby frames'],room:['방 판독','Room identification'],view:['시점 판독','View classification'],photo:['사진 평가','Photo evaluation'],queries:['검색','queries'],results:['결과','results'],chosen:['선택','selected'],downloaded:['받음','downloaded'],frames_scanned:['훑은 장면','frames scanned'],saved:['저장','saved'],passing:['통과','passed'],picked:['선택','selected'],times:['시점','timestamps'],qwen:['판독','reads'],living_frames:['거실 장면','living room frames'],fallback:['예시 풍경','Example view'],unknown:['미확인','Unknown'],living:['거실','Living room'],bedroom:['침실','Bedroom'],kitchen:['주방','Kitchen'],bathroom:['욕실','Bathroom'],bath:['욕실','Bathroom'],entry:['현관','Entry'],exterior:['외부','Exterior'],balcony:['발코니','Balcony'],utility:['다용도실','Utility'],dress:['드레스룸','Dressing room'],other:['기타','Other'],corridor:['복도','Hallway'],reason:['종료 사유','Reason'],
};
export const liveText=Object.fromEntries(['ko','en'].map((lang,i)=>[lang,Object.fromEntries(Object.entries(livePairs).map(([k,v])=>[k,v[i]]))]));
