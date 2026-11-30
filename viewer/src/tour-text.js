// Source strings serve as the Korean reference, including punctuation and spacing.
const phrases = {
  brandSubtitle: ["SPATIAL LAB", "SPATIAL LAB"],
  version: ["PROTOTYPE 02", "PROTOTYPE 02"],
  videoToSpace: ["VIDEO → SPACE", "VIDEO → SPACE"],
  sourceAndUncertainty: ["SOURCE & UNCERTAINTY", "SOURCE & UNCERTAINTY"],
  evidenceFirst: ["EVIDENCE FIRST", "EVIDENCE FIRST"],
  project: ["PROJECT", "PROJECT"],
  research: ["RESEARCH", "RESEARCH"],
  apartmentScenery: ["창밖은 예시 풍경입니다. 건물·층수·거리·조경은 실제 단지 복원이 아닙니다.", "The window view is illustrative. Buildings, floors, distances and landscaping are approximate."],
  unlistedPrefix: ["목록 밖 · ", "Unlisted · "],
  siteDescription: ["실제 집 소개 영상과 도면으로 만드는 주택 3D 투어 검증실. 도면 기반 구조와 영상에서 학습한 부분 복원, 개선 기록을 확인합니다.", "Explore 3D homes built from floor plans and video tours, including reconstructed views and the evidence behind them."],
  siteTitle: ["공간 기록 — 주택 3D 검증실", "Spatial Lab — 3D Home Tours"],
  siteBrand: ["공간 기록", "Spatial Lab"],
  shortcuts: ["바로 가기", "Shortcuts"],
  homes: ["집 목록", "Homes"],
  feedback: ["의견 남기기", "Give feedback"],
  versions: ["평면도·영상 → 버전별 체험 ↗", "Plans, videos and tour versions ↗"],
  qualityCosts: ["품질·제작 비용 ↗", "Quality and costs ↗"],
  journal: ["전체 기록 ↗", "Project journal ↗"],
  lab: ["주택 3D 투어 검증실", "3D home tour lab"],
  heading: ["공간을 걷고, 구조를 확인하다.", "Walk through the home and explore its layout."],
  subtitle: ["집 안의 경험과 집 전체의 구조를 하나의 화면에서 살펴보세요.", "Walk from room to room or view the whole floor plan."],
  report: ["↓ 검증 기록 저장", "↓ Save report"],
  selectHome: ["주택 선택", "Select a home"],
  loading: ["불러오는 중…", "Loading…"],
  selectRoom: ["방 선택 ▾", "Rooms ▾"],
  syntheticBadge: ["가상 조작 예제", "Interactive sample"],
  roomList: ["공간 둘러보기", "Explore rooms"],
  walkHelp: ["공간을 선택하면 내부 시점으로 이동합니다.", "Choose a room to step inside."],
  chooseSpace: ["공간 선택", "Select a room"],
  dataSources: ["데이터 출처", "Data sources"],
  structure: ["구조 모형", "Structural model"],
  sampleGeometry: ["가상 도형", "Sample geometry"],
  reconstruction: ["영상 복원", "Video reconstruction"],
  unavailable: ["미제공", "Not provided"],
  unknownAreas: ["미확인 영역", "Unverified areas"],
  restricted: ["출입 제한", "Access restricted"],
  viewEvidence: ["근거와 미확인 항목 보기", "Evidence and uncertainties"],
  checkingSources: ["실제 자료로 검증 중", "Checking source material"],
  crossCheck: ["집별 영상·도면을 대조하고 있습니다.", "Videos and floor plans are compared for each home."],
  reviewHistory: ["실험 결과와 개선 기록 보기 ↗", "See experiments and revisions ↗"],
  viewer: ["3D 주택 뷰어", "3D home viewer"],
  homeRooms: ["집·방", "Homes & rooms"],
  viewMode: ["시점 선택", "Choose a view"],
  overview: ["▱ 위에서 보기", "▱ Overhead"],
  walk: ["⌾ 내부 투어", "⌾ Walk through"],
  wide: ["넓게 보기", "Wide view"],
  examples: ["예시 가구", "Example furniture"],
  evidenceShort: ["근거·미확인 항목", "Evidence"],
  settings: ["설정", "Settings"],
  resetView: ["시점 초기화", "Reset view"],
  viewport: ["3D 공간. 위에서 보기는 드래그와 스크롤, 내부 투어는 WASD와 마우스로 조작합니다.", "3D space. Drag and scroll in overhead view. Use WASD and the mouse to walk."],
  structureOverview: ["구조 모형 · 천장 숨김", "Structural model · ceiling hidden"],
  unknownNorth: ["방향 미확인", "Orientation unverified"],
  clickWalk: ["클릭하여 둘러보기", "Click to explore"],
  mouseWalk: ["WASD 이동 · 마우스 시선", "WASD to move · mouse to look"],
  movePad: ["이동 패드", "Movement controls"],
  forward: ["앞으로 이동", "Move forward"],
  left: ["왼쪽으로 이동", "Move left"],
  back: ["뒤로 이동", "Move back"],
  right: ["오른쪽으로 이동", "Move right"],
  preparing: ["공간을 준비하고 있습니다…", "Preparing the room…"],
  dragRotate: ["드래그로 회전", "Drag to rotate"],
  scrollZoom: ["스크롤로 확대", "Scroll to zoom"],
  sampleScale: ["가상 예제 · 미터 단위", "Sample · metres"],
  notReal: ["실제 주택 복원 결과가 아닙니다.", "This sample uses a fictional home."],
  measuringRender: ["렌더링 측정 중", "Measuring rendering time"],
  buildStages: ["제작 단계", "Build stages"],
  workflow: ["복원은 자료에서 시작합니다.", "Reconstruction starts with sources."],
  qualityReview: ["집별 복원 품질·제작 비용 검증 중", "Reviewing reconstruction quality and cost for each home"],
  sourceReview: ["자료 확인", "Check sources"],
  sourceTypes: ["영상 · 도면 · 타입 · 확장 여부", "Video · plan · unit type · extension"],
  sourceComparison: ["원본 자료 대조", "Compare original material"],
  rebuild: ["공간 복원", "Reconstruct the space"],
  rebuildSteps: ["프레임 추출 · 카메라 추정 · 학습", "Extract frames · estimate cameras · train"],
  repeatTrials: ["실제 구간 반복 실험", "Repeat tests on recorded footage"],
  alignment: ["구조와 정합", "Align the structure"],
  alignmentChecks: ["치수 · 방 연결 · 누락 공간", "Dimensions · room connections · missing spaces"],
  unverified: ["미검증", "Unverified"],
  browserTour: ["브라우저 체험", "Browser tour"],
  browserControls: ["이동 · 충돌 · 시점 전환", "Movement · collisions · view changes"],
  sampleTest: ["가상 예제로 시험", "Tested with a sample"],
  compare: ["품질·제작 비용 비교 →", "Compare quality and costs →"],
  footer: ["보여주는 것과 확인된 것을 구분합니다.", "See which details the sources confirm."],
  evidenceHeading: ["확인된 것, 아직 모르는 것", "Evidence and uncertainties"],
  close: ["닫기", "Close"],
  evidenceNote: ["비용·GPU 처리 시간·실제 주택 정확도는 자료가 없으면 미측정으로 남깁니다. 가상 예제의 성능을 실사 데이터의 성능으로 일반화할 수 없습니다.", "Cost, GPU time and accuracy are reported when measured. Performance on the sample does not establish performance on a real home."],
  otherUnitWarning: ["같은 타입 다른 세대일 수 있음", "The clip may show another unit with the same layout."],
  playbackHelp: ["재생되지 않으면", "If the video does not play,"],
  youtubeLink: ["YouTube에서 이 구간 보기 ↗", "watch this segment on YouTube ↗"],
  releaseDescription: ["Roomtour에서 도면과 집 소개 영상으로 지은 집을 걸어 보세요.", "Walk through homes built from floor plans and video tours in Roomtour."],
  releaseTitle: ["Roomtour · 집 둘러보기", "Roomtour · Explore homes"],
  releaseBrand: ["Roomtour", "Roomtour"],
  korean: ["한국어", "한국어"],
  english: ["English", "English"],
  language: ["언어", "Language"],
  recordedInKorean: ["아래 내용은 한국어로 기록되어 있습니다.", "Details below are recorded in Korean."],
  furnishedOverview: ["도면 + 예시 가구 · 천장 숨김", "Floor plan + example furniture · ceiling hidden"],
  furnishedWalk: ["도면 + 예시 가구 · 실물 복원 아님", "Floor plan + example furniture · illustrative layout"],
  videoModel: ["영상 참고 3D 모형", "Video-informed 3D model"],
  planModel: ["도면 기반 3D 모형", "Floor-plan-based 3D model"],
  hiddenCeiling: [" · 천장 숨김", " · ceiling hidden"],
  estimatedDimensions: [" · 치수 추정", " · estimated dimensions"],
  structureWalk: ["내부 투어 · 구조 모형", "Walkthrough · structural model"],
  autoFurniture: ["가구·가전은 자동 규칙 배치 예시입니다. 방·벽·창·영상 배정은 확인이 필요합니다.", "Furniture and appliances are examples placed automatically. Rooms, walls, windows and clip assignments still need verification."],
  exampleFurniture: ["가구·가전은 위치를 참고한 예시 모형입니다. 도면 치수·마감은 추정입니다.", "Furniture and appliances illustrate approximate positions. Dimensions and finishes are estimated."],
  hiddenFurniture: ["예시 가구 숨김 · 도면 기반 구조와 추정 마감입니다. 실사 복원이 아닙니다.", "Example furniture hidden. The model uses the plan and estimated finishes."],
  bakedLight: [" 조명은 예시입니다. 가구를 숨기면 실시간 조명으로 돌아갑니다.", " Lighting is illustrative. Hiding furniture restores real-time lighting."],
  orbitTouch: ["끌어서 회전 · 두 손가락으로 확대", "Drag to rotate · pinch to zoom"],
  orbitMouse: ["드래그로 회전 · 스크롤로 확대", "Drag to rotate · scroll to zoom"],
  walkTouch: ["끌어서 둘러보기 · 왼쪽 아래로 이동", "Drag to look · use the lower-left controls to move"],
  walkMouse: ["WASD 이동 · 마우스 시선 · Esc 해제", "WASD to move · mouse to look · Esc to release"],
  idle: ["대기 · 변경 시 렌더", "Idle · renders on change"],
  measuring: ["측정 중", "Measuring"],
  performance: ["{fps} · 렌더 제출 {submit}\n{software}렌더 해상도 {scale}%", "{fps} · render submission {submit}\n{software}render resolution {scale}%"],
  software: ["소프트웨어 · ", "Software · "],
  unknownExample: ["미확인 영역 예시", "Example unverified area"],
  unverifiedEntry: ["출입 제한 · 미확인", "Restricted · unverified"],
  bakedView: ["고정 3D 맵 · 조명 계산 실험", "Fixed 3D model · baked lighting trial"],
  overviewHelp: ["공간을 고르면 해당 공간의 원본 영상을 볼 수 있습니다.", "Choose a room to view its original footage."],
  estimatedPhoto: ["영상 부분 + 도면 충돌 · 추정 정합", "Reconstructed footage + plan collisions · estimated alignment"],
  alignedPhoto: ["내부 투어 · 영상 복원 / 도면 충돌", "Walkthrough · reconstructed footage with plan collisions"],
  outOfCoverage: ["촬영 범위 밖 · 구조 모형 표시", "Outside filmed area · showing structural model"],
  hybridView: ["거실 GPU 복원 + 고정 모형 · 비교용", "Reconstructed living room + fixed model · comparison"],
  firstPhoto: ["영상 부분의 첫 화면을 준비하고 있습니다…", "Preparing the first reconstructed view…"],
  loadingPhoto: ["영상 복원 데이터를 불러옵니다.", "Loading reconstructed footage."],
  loadedPhoto: ["파일 로드 · 첫 화면 준비 중", "File loaded · preparing view"],
  photoError: ["영상 복원을 불러오지 못했습니다. 파일 경로와 형식을 확인하세요.", "Could not load the reconstruction. Check the file path and format."],
  estimatedKitchen: ["주방 영상 부분 · 추정 정합 · 실측 미검증", "Kitchen footage · estimated alignment and dimensions"],
  lowScale: ["추정 축척 · 신뢰도 낮음 · 실사 미완성", "Low-confidence scale · partial reconstruction"],
  structureBadge: ["도면 기반 구조 모형", "Floor-plan model"],
  modelBadge: ["영상·도면 참고 3D 모형 · 치수 추정", "Video and plan model · estimated dimensions"],
  estimatedTour: ["추정 구조 체험", "Explore the estimated layout"],
  manualSource: ["도면 · 수작업 입력", "Floor plan · entered by hand"],
  awaitingLoad: ["파일 연결 · 로드 대기", "File linked · awaiting load"],
  kitchenCaveat: ["주방 촬영 범위만 표시 · 반대 시선·미관측 표면 품질 불보장 · 전체 집 실사 완성본 아님", "Only the filmed portion of the kitchen is reconstructed. Reverse angles and unseen surfaces are uncertain."],
  separatePhoto: ["구조 모형과 영상 복원을 구분해 표시합니다.", "The structural model and reconstructed footage are shown separately."],
  partialModel: ["수동 추정 구조모형 · 실사 미완성. 현재 3개 자료 실험 모두 실사 완성본이 아닙니다.", "Manually estimated structural model. None of the three source trials produced a complete photographic reconstruction."],
  manual3d: ["도면·영상 관찰 · 수작업 3D", "Hand-built 3D from plans and footage"],
  kitchenFinishes: ["주방 가구·재질은 영상 참고. 치수·가려진 면·조명은 추정이며 실측 복원이 아닙니다.", "Kitchen furniture and materials follow the footage. Dimensions, hidden surfaces and lighting are estimated."],
  estimatedFinishes: ["도면 기반 구조와 추정 마감입니다. 사진 복원은 적용되지 않았습니다.", "The structure follows the plan. Finishes are estimated and photographic reconstruction is unavailable."],
  draftBadge: ["자동 생성 초안 · 확인 필요", "Automatic draft · needs review"],
  autoSource: ["원본 도면 자동 인식 · 검토 전", "Automatically read from the plan · awaiting review"],
  autoCaveat: ["방·벽·창·영상 배정은 자동 추정이며 확인이 필요합니다. 가구는 규칙 배치 예시, 실내 사진 복원은 미적용입니다.", "Rooms, walls, windows and clip assignments are estimated. The interior uses example furniture placed by rules."],
  areaScaleNote: [" 도면에 치수가 없어 면적으로 크기를 추정했습니다.", " Dimensions were estimated from area because the plan has no measurements."],
  hybridCaveat: ["관측된 거실 표면은 GPU 결과, 부족한 부분은 고정 모형으로 표시합니다. 창 깊이·가려진 면·치수는 추정입니다.", "Observed living-room surfaces use the GPU reconstruction. A fixed model fills missing parts. Window depth, hidden surfaces and dimensions are estimated."],
  estimatedScale: ["도면 비율 기반 / 미터 축척 추정", "Proportions from plan · estimated metre scale"],
  modelScale: ["구조 모형 · 미터 단위", "Structural model · metres"],
  areaScale: ["도면에 치수가 없어 면적으로 크기를 추정했습니다", "Scale estimated from area because the plan has no measurements"],
  spaceCount: ["{count}개 공간", "{count} rooms"],
  oneSpace: ["{count}개 공간", "{count} room"],
  checkAlignment: ["정합 근거를 확인하세요.", "See the evidence for alignment."],
  confidence: ["축척 신뢰도: ", "Scale confidence: "],
  excludedEvidence: ["출입 제한 근거: ", "Reason for restricted access: "],
  videoEvidence: ["영상 근거: ", "Video source: "],
  planEvidence: ["도면 근거: ", "Plan source: "],
  roomEvidence: [" 근거: ", " evidence: "],
  photoEvidence: ["영상 복원 출처: ", "Reconstruction source: "],
  alignmentLink: ["추정 정합 근거와 한계 기록", "Estimated alignment and its limitations"],
  homeResponse: ["주택 파일 응답 {status}", "Home file returned {status}"],
  outsideError: ["창밖 사진 설정을 읽을 수 없습니다.", "Could not read the window-view settings."],
  homeError: ["공간을 열 수 없습니다: {message}", "Could not open the home: {message}"],
  estimatedPhotoReady: ["영상 부분 · 추정 정합 / 화면 표시", "Reconstructed footage visible · estimated alignment"],
  photoReady: ["영상 복원 · 화면 표시", "Reconstructed footage visible"],
  fpsNote: ["FPS는 최근 약 1.2초의 관측값입니다. 실제 주택 벤치마크가 아닙니다.", "FPS is measured over the last 1.2 seconds and describes this session only."],
  missingCosts: ["시간·비용 미측정은 0이 아닌 null입니다.", "Unmeasured time and cost are recorded as null."],
  firstFrameNote: ["초기 시간은 주택 JSON 로드 시작부터 구조 모형 렌더 명령 제출까지입니다. 실제 화면 표시 완료 또는 전체 페이지 로딩 시간이 아닙니다.", "Initial time runs from loading the home JSON to submitting the structural model for rendering. Full page loading and display latency are excluded."],
  graphicsLost: ["그래픽 연결이 끊겼습니다. 페이지를 새로고침해 주세요.", "The graphics connection was lost. Reload the page."],
  listError: ["주택 목록을 읽을 수 없습니다.", "Could not read the home list."],
  noHomes: ["등록된 주택이 없습니다.", "No homes are available."],
  startError: ["3D 화면을 시작할 수 없습니다. WebGL2 지원과 브라우저 그래픽 가속을 확인하세요. ({message})", "Could not start the 3D view. Check WebGL2 support and browser graphics acceleration. ({message})"],
  urlLens: ["주소에서 선택한 시야: {lens}", "Field of view set by the URL: {lens}"],
  blockedFurniture: ["가구가 놓일 자리입니다. 빈 곳으로 이동한 뒤 켜 주세요.", "Furniture occupies this spot. Move to a clear area before enabling it."],
  mouseLockError: ["마우스 잠금을 사용할 수 없습니다. 화면을 누른 채 드래그하고 WASD로 이동하세요.", "Mouse lock is unavailable. Drag to look around and use WASD to move."],
  outsideMixed: ["창밖은 영상 사진과 예시 풍경을 함께 사용합니다.", "Window views combine frames from the footage with illustrative scenery."],
  outsideOther: [" 같은 단지 다른 세대 창밖일 수 있음", " The view may come from another unit in the complex."],
  outsideShared: [" 일부 창은 같은 집의 다른 창에서 찍은 배경을 공유한 추정입니다.", " Some windows share an estimated view taken from another window in the home."],
  outsideBuildings: [" 주변 건물은 사진의 형태·색을 참고한 예시이며 실제 단지 배치 복원이 아닙니다.", " Nearby buildings illustrate shapes and colours from the photos. Their positions are approximate."],
  outsideEdges: [" 창별 전망 실험: 사진과 모형의 경계가 남아 있습니다.", " Experimental views may show seams between photos and models."],
  outsidePanorama: ["창밖 관측 사진을 방향별로 합쳤습니다. 관측하지 못한 곳은 예시 풍경이며, 건물 거리·층 높이는 검증되지 않았습니다.", "Window photos were joined by direction. Unseen areas are illustrative. Building distances and floor heights are unverified."],
  outsideMissing: ["이 비교본에 사용할 수 있는 창밖 사진이 없어 예시 풍경을 표시합니다.", "This comparison uses illustrative scenery because no window photo is available."],
  outsideUnitUnknown: [" 촬영 세대가 도면과 같은 세대인지 확인되지 않았습니다.", " The filmed unit has not been matched to the plan."],
  outsideGradient: [" 사진 주변의 흐린 색은 관측 색상으로 만든 예시 그라데이션입니다.", " Soft colours around the photo are gradients sampled from the footage."],
  outsideGrid: [" 사진 윤곽·색에 맞춘 주변 건물과 창 격자는 예시 모형입니다. 배치 거리와 지면 높이는 실측값이 아닙니다.", " Nearby buildings and window grids follow the photo contours and colours. Distances and ground heights are estimated."],
  outsideApproved: [" 확인된 방향만 기본 적용했습니다.", " Only verified directions are used by default."],
  outsideDepth: [" 확인된 방향에 깊이 3층을 기본 적용했습니다. 거리와 가려진 배경은 미확인입니다.", " Verified directions use three depth layers. Distances and hidden scenery are unverified."],
  outsideTrial: [" 깊이 3층 비교본 · 거리와 가려진 배경은 미확인 · 기본 화면과 비교해 주세요.", " Three-layer comparison. Distances and hidden scenery are unverified."],
  outsideReview: [" 자동 처리 비교본 · 경계와 방향 확인 필요", " Automatic comparison · boundaries and directions need review."],
  outsideAutoTrial: ["자동 창밖 사진 비교본 · 세대·방향·거리 미확인 · 사진 밖은 예시 풍경입니다.", "Automatic window-photo comparison. Unit, direction and distance are unverified. Areas beyond the photo are illustrative."],
  outsideAuto: ["자동 창밖 사진 · 사람 확인 없이 자동 규칙으로 골랐습니다. 나머지 창과 사진 밖은 예시 풍경입니다.", "Window photos were selected automatically. Other windows and scenery beyond the photos are illustrative."],
  outsideLimited: ["자동 창밖 사진 · 세대·방향·거리 미확인 · 승인된 거실·침실 창에만 적용했습니다. 나머지 창과 사진 밖은 예시 풍경입니다.", "Only approved living-room and bedroom windows use the automatically selected photos. Unit, direction and distance are unverified. Other scenery is illustrative."],
  outsideLiving: [" 거실 창 사진은 같은 단지 다른 세대 영상입니다(층·방향 미확인).", " The living-room view is from another unit in the complex. Floor and direction are unverified."],
  outsideScenery: ["창밖은 예시 풍경입니다.", "The view outside is illustrative."],
  clearSky: ["하늘은 맑은 날 예시", "The sky illustrates a clear day."],
  autoKind: ["자동", "Automatic"],
  draftKind: ["예전 자동 초안", "Earlier draft"],
  handKind: ["수작업", "Hand-refined"],
  videoSameUnit: ["기준 영상과 같음", "Reference video"],
  videoOtherUnit: ["같은 타입 다른 세대", "Different unit"],
  videoMirrorUnit: ["반전 타입", "Mirrored unit"],
  videoUnknownUnit: ["세대 모름", "Unit unverified"],
  videoNoUnitEvidence: ["기준 영상과 같은 세대인지 확인되지 않았습니다.", "The unit shown in this clip has not been verified against the reference video."],
  videoFileNoUnitEvidence: ["기준 영상과 같은 세대인지 확인되지 않았습니다.", "The unit shown in this clip has not been verified against the plan."],
  videoWatch: ["실제 영상 보기", "Watch clip"],
  videoDialogClip: ["실제 영상", "Video clip"],
  videoSelectSegment: ["영상 구간 선택", "Video segment"],
  videoClose: ["영상 닫기", "Close video"],
  videoSourceNumber: ["원본 영상{number}", "Video {number}"],
  videoNoClip: ["이 공간은 영상 없음", "No clip for this room"],
  fullscreenExit: ["전체 화면 닫기", "Exit full screen"],
  fullscreenEnter: ["전체 화면", "Full screen"],
  fullscreenUnavailable: ["이 브라우저에서는 전체 화면을 열 수 없습니다.", "Full screen is unavailable in this browser."],
};

export const tourText = Object.freeze(Object.fromEntries(['ko', 'en'].map((lang, i) => [
  lang, Object.freeze(Object.fromEntries(Object.entries(phrases).map(([key, pair]) => [key, pair[i]]))),
])));

export function selectTourLanguage(query, saved) {
  return query === 'en' || query === 'ko' ? query : saved === 'en' ? 'en' : 'ko';
}

// Language switches reload the tour. Resolve once so frame updates need no storage access.
let currentLanguage;
export function tourLang() {
  if (!currentLanguage) {
    const query = new URLSearchParams(globalThis.location?.search).get('lang');
    let saved;
    try { saved = globalThis.localStorage?.getItem('roomtour-app-lang'); } catch { /* Storage is optional. */ }
    currentLanguage = selectTourLanguage(query, saved);
  }
  return currentLanguage;
}

export function t(key, values, lang = tourLang()) {
  const phrase = tourText[lang][key];
  if (phrase === undefined) throw new Error('Unknown tour phrase: ' + key);
  return values ? phrase.replace(/\{(\w+)\}/g, (_, name) => values[name]) : phrase;
}

// Replace a label's own text, leaving its nested icon, link or input intact.
export function applyTourText() {
  const lang = tourLang();
  document.documentElement.lang = lang;
  for (const el of document.querySelectorAll('[data-t]')) {
    const keys = el.dataset.t.split(' ');
    const nodes = [...el.childNodes].filter(node => node.nodeType === Node.TEXT_NODE && node.data.trim());
    nodes.forEach((node, i) => {
      node.data = node.data.replace(/\S[\s\S]*\S|\S/, () => t(keys[i]));
    });
  }
  for (const attr of ['aria-label', 'title', 'content']) {
    const key = 'data-t-' + attr;
    for (const el of document.querySelectorAll('[' + key + ']')) el.setAttribute(attr, t(el.getAttribute(key)));
  }
  document.getElementById('evidence-language').hidden = lang !== 'en';
  const languages = document.querySelector('[data-tour-language]');
  const headerLinks = languages.parentElement;
  const compact = matchMedia('(pointer:coarse) and (max-width:700px) and (max-height:599px)');
  function positionLanguages() {
    const parent = compact.matches ? document.querySelector('.mobile-menu-links') : headerLinks;
    if (languages.parentElement !== parent) parent.append(languages);
  }
  positionLanguages();
  compact.addEventListener('change', positionLanguages);
  for (const button of languages.querySelectorAll('button')) {
    button.setAttribute('aria-pressed', String(button.dataset.lang === lang));
    button.addEventListener('click', () => {
      const choice = button.dataset.lang;
      try { localStorage.setItem('roomtour-app-lang', choice); } catch { /* The URL still carries the language. */ }
      const url = new URL(location.href);
      url.searchParams.set('lang', choice);
      location.assign(url.href);
    });
  }
}

export function markHomeText(element) {
  if (tourLang() === 'en') {
    element.lang = 'ko';
    element.dataset.homeText = '';
  }
  return element;
}
