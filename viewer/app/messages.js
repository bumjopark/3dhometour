const pairs={
  repositoryLink:['GitHub 저장소','GitHub repository'],
  browseOnly:['이 사이트는 둘러보기 전용입니다. 직접 집을 지으려면 README에 따라 설치하고 실행하세요.','This site is for browsing only. To build your own home, follow the README to install and run Roomtour.'],
  videoPrep:['영상 준비','Prepare videos'],convert:['변환','Converting'],downloadVideo:['내려받기','Downloading'],
  videoFiles:['내 영상 파일','My video files'],chooseVideos:['영상 파일 선택','Choose videos'],
  conversionHint:['영상은 합쳐서 30분까지입니다. 변환할 때 위치 정보 같은 부가 정보를 지웁니다. 이 PC에서 4K 영상 변환은 영상 길이의 약 1.4배가 걸립니다.','Up to 30 minutes in total. Conversion removes metadata such as location. On this PC, converting 4K footage takes about 1.4 times its duration.'],
  removeFile:['빼기','Remove'],fileReady:['올림 완료','Uploaded'],uploadPercent:['올리는 중 {n}%','Uploading {n}%'],
  'invalid-video':['지원하는 동영상 파일이나 YouTube 주소를 선택하세요.','Choose a supported video file or YouTube URL.'],
  'video-duration':['영상의 총 길이는 30분까지입니다.','Videos must total 30 minutes or less.'],
  'short-video':['각 영상은 2초 이상이어야 합니다.','Each video must be at least 2 seconds long.'],
  'duplicate-video':['같은 영상을 두 번 넣었습니다.','This video has already been added.'],
  'reserved-video-id':['이 YouTube 영상 ID는 파일 입력에 예약되어 있습니다.','This YouTube ID is reserved for uploaded files.'],
  'video-count':['영상은 주소와 파일을 합쳐 1~5개를 선택하세요.','Choose 1 to 5 videos across files and URLs.'],
  'video-space':['영상 파일을 저장하고 변환할 디스크 공간이 부족합니다.','There is insufficient disk space to store and convert the videos.'],
  'video-conversion':['영상 파일을 변환할 수 없습니다.','The video file could not be converted.'],
  'video-large':['영상 파일 한 개는 최대 4 GB입니다.','Each video file must be 4 GB or smaller.'],
  submittedVideos:['전송된 영상','Submitted videos'],duration:['{m}분 {s}초','{m}m {s}s'],unknownCost:['비용 확인 안 됨','Cost unconfirmed'],watchBuild:['짓는 과정 보기','Watch build'],fixHelp:['복구 명령','Repair command'],
  about:['소개','About'],buildInvite:['도면과 영상으로 새 집 짓기 →','Build a home with your floor plan and video →'],
  mineGroup:['내가 지은 집','My homes'],mineInfo:['이 기기에서 지은 집을 다시 둘러보세요.','Revisit the homes built on this device.'],
  autoGroup:['자동으로 지은 집','Automatically built homes'],autoInfo:['도면과 집 소개 영상으로 방과 창을 찾고 가구를 배치했습니다. 여기에 실린 집은 생성 후 사람이 배치를 손보지 않았습니다.','Roomtour identified the rooms and windows and placed the furniture from each plan and video. The layouts shown here received no hand edits.'],
  draftGroup:['예전 자동 초안','Earlier automatic drafts'],draftInfo:['초기 자동 생성 방식으로 지은 집입니다.','Explore homes made with an earlier version of the builder.'],
  handGroup:['사람이 다듬은 집','Hand-refined homes'],handInfo:['사람이 도면과 영상을 대조해 구조와 실내를 다듬었습니다.','The layouts and interiors were refined by hand using the plans and footage.'],
  oneVideo:['영상 1개','1 video'],videoCount:['영상 {n}개','{n} videos'],
  aboutLead:['도면 한 장과 집 소개 영상으로 걸어 다닐 수 있는 3D 집을 자동으로 만듭니다.','Roomtour automatically turns a floor plan and a video tour into a 3D home you can walk through.'],
  steps:['잠실 집이 지어지는 과정','How the Jamsil home was built'],inputStep:['도면과 영상 넣기','Add a floor plan and video'],buildStep:['단계별로 지어지는 집 보기','Watch the home take shape'],walkStep:['걸으며 원본 영상과 견주기','Walk through and compare with the footage'],
  inputAlt:['잠실 구축 과정에 나타난 원본 도면','The original Jamsil floor plan in the build replay'],buildAlt:['잠실 도면 위에 만들어지는 구조','The structure taking shape in the Jamsil replay'],walkAlt:['잠실 거실에서 본 실내','Interior view from the Jamsil living room'],
  measured:['처음 본 집 5채로 진행한 별도 시험','Separate test on five previously unseen homes'],completion:['완성한 집','Homes built'],completedValue:['5채 중 5채','5 of 5'],target:['모든 목표 통과','Met all targets'],targetValue:['5채 중 2채','2 of 5'],
  limits:['사용 범위와 한계','Scope and limitations'],hardware:['집을 지으려면 NVIDIA GPU와 OpenAI API 키가 필요합니다.','Building requires an NVIDIA GPU and an OpenAI API key.'],
  appearance:['가구와 대부분의 창밖 풍경은 예시이며 치수는 추정값입니다.','Furniture and most window views are illustrative. Dimensions are estimates.'],
  permission:['도면과 영상을 사용할 권리는 사용자가 확인해 주세요.','Check that you have permission to use the floor plan and footage.'],
  browse:['지은 집 보기','Browse homes'],buildFilm:['집이 지어지는 모습','Watch a home being built'],walkFilm:['집 안을 걷는 모습','Watch a walkthrough'],
  brand:['Roomtour','Roomtour'],ko:['한국어','한국어'],en:['English','English'],library:['집','Homes'],build:['새 집 짓기','Build a home'],queue:['작업 줄','Build queue'],
  libraryEmpty:['아직 지은 집이 없습니다','Your library is empty'],libraryHelp:['도면과 집 소개 영상을 넣어 첫 집을 만들어 보세요.','Add a floor plan and a video tour to build your first home.'],
  queueEmpty:['진행 중인 작업이 없습니다','No builds yet'],queueHelp:['시작한 작업의 단계와 결과가 여기에 표시됩니다.','Build stages and results will appear here.'],
  chooseFile:['파일 선택','Choose file'],noFile:['선택한 파일 없음','No file selected'],missingFile:['도면 이미지를 선택하세요.','Choose a plan image.'],
  title:['집 이름','Home name'],plan:['도면 파일','Floor plan'],fileHint:['이미지 한 장 · 최대 30 MB','One image · up to 30 MB'],videos:['YouTube 영상 주소','YouTube videos'],videoHint:['한 줄에 하나씩, 최대 5개','One URL per line, up to five'],
  start:['짓기 시작','Start build'],check:['설정 확인','Check setup'],before:['시작하기 전에','Before you start'],scope:['적용 범위','Scope'],scopeValue:['84㎡ 한국 아파트 2D 평면도','2D plans of 84 m² Korean apartments'],time:['소요 시간','Build time'],timeValue:['23~88분','23–88 minutes'],cost:['GPT 비용','GPT cost'],costValue:['0.29~1.31달러','US$0.29–1.31'],rights:['시간과 비용은 처음 본 집 5채에서 측정했습니다. 도면과 영상의 사용 권한은 사용자가 확인해야 합니다.','Time and cost were measured on five previously unseen homes. You are responsible for permission to use the plan and videos.'],
  tour:['투어 열기','Open tour'],replay:['구축 과정 보기','Watch build replay'],rooms:['공간 {n}개','{n} spaces'],seconds:['{n}초','{n}s'],usd:['{n}달러','US${n}'],cancel:['취소','Cancel'],cancelInfo:['취소해도 GPU 서버에 이미 전송된 작업은 제한 시간까지 실행될 수 있습니다. 이미 보낸 요청의 비용은 아직 장부에 없을 수 있습니다.','GPU work already submitted may run until its time limit after cancellation. Submitted requests may not appear in the ledger yet.'],
  queued:['대기','Queued'],building:['짓는 중','Building'],completed:['완성','Complete'],held:['입력 보류','Input held'],failed:['실패','Failed'],canceled:['취소됨','Canceled'],interrupted:['중단','Interrupted'],checking:['확인 중…','Checking…'],ready:['설정 확인 완료','Setup is ready'],uploading:['도면을 보내는 중…','Uploading plan…'],checkFailed:['확인이 필요합니다','Setup needs attention'],reason:['이유','Reason'],stage:['현재 단계','Current stage'],preparing:['입력 준비','Preparing inputs'],
  'bad-plan':['지원하지 않는 도면 형식입니다.','Unsupported plan format.'],'too-large':['도면은 30 MB 이하여야 합니다.','The plan must be 30 MB or less.'],'bad-input':['집 이름과 YouTube 주소 1~5개를 확인하세요.','Check the home name and provide one to five YouTube URLs.'],'empty-input':['파일이 비어 있습니다.','The file is empty.'],'build-failed':['짓기를 마치지 못했습니다.','The build could not finish.'],network:['앱 서버에 연결하지 못했습니다.','Cannot reach the app server.'],error:['요청을 처리하지 못했습니다.','The request could not be completed.'],
  'ocr-upload':['도면 전송','Uploading plan'],'ocr-submit':['글자 읽기 요청','Submitting OCR'],'ocr-wait':['글자 읽기','Reading plan text'],'ocr-download':['글자 위치 받기','Retrieving OCR'],
  'area-shadow':['면적 확인','Area estimate'],'room-and-wall-proposals':['방과 벽 배치','Rooms and walls'],'openings-windows-and-assembly':['문과 창 구성','Doors and windows'],'card-cell-reread':['방 글자 재판독','Reading room labels'],'card-label-reread':['방 이름 재확인','Checking room names'],'entrance-strips':['현관 구성','Entrance layout'],'furniture-spawns':['가구와 시작 자세','Furniture and starting poses'],'doorway-starts':['침실 시작 자세','Bedroom starting poses'],'living-window-starts':['거실 시작 자세','Living room starting pose'],'room-video-assignment':['방별 영상 연결','Assigning room clips'],'photo-faces':['관측면 확인','Observed surfaces'],
  'input-triage':['입력 확인','Input review'],'vlm-input-card':['도면 입력 카드','Plan input card'],'plan-ocr':['도면 글자 읽기','Plan OCR'],'plan-label-review':['도면 이름 확인','Plan labels'],'plan-footprint':['외곽 계산','Footprint'],'metric-scale-proposal':['축척 추정','Scale estimate'],'auto-furnish':['가구 배치','Furniture'],'required-fixtures':['필수 설비','Fixtures'],'video-classification':['영상 분류','Video classification'],'video-independent-type':['영상 유형 확인','Video type'],'video-scene-cuts':['영상 장면 나누기','Video scenes'],'navigation':['보행 검사','Walkability'],'draft-screening':['초안 검사','Draft review'],'window-view':['창밖 영상 훑기','Window views']
};
export const messages=Object.fromEntries(['ko','en'].map((lang,i)=>[lang,Object.fromEntries(Object.entries(pairs).map(([key,v])=>[key,v[i]]))]));

export function appendBrowseRepositoryLink(lang) {
  if (!document.documentElement.hasAttribute('data-browse-only')) return;
  const link = document.createElement('a');
  link.href = 'https://github.com/bumjopark/3dhometour';
  link.textContent = messages[lang].repositoryLink;
  document.querySelector('[data-t=browseOnly]').append(' ', link);
}
