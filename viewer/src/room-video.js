/** Room-level references, deliberately independent of camera/3D registration. */
import unitRelations from '../../configs/room-video/unit-relations.json' with {type:'json'};
import { roomName, roomNameNode } from './room-names.js';
import { markHomeText, t, tourLang } from './tour-text.js';

const relationKeys = new Map([
  ['same', 'videoSameUnit'], ['different', 'videoOtherUnit'], ['mirrored', 'videoMirrorUnit']
]);

function recordedEvidence(video) {
  return video.unitEvidence ?? unitRelations.videos[video.youtubeId]?.evidence;
}

export function videoUnitRelation(video, lang='ko') {
  const known=unitRelations.videos[video.youtubeId];
  const relation=video.unitRelation??(video.sameUnit===true?'same':known?.relation??(video.sameUnit===false?'different':'unknown'));
  const label = t(relationKeys.get(relation) || 'videoUnknownUnit', {}, lang);
  const evidence = recordedEvidence(video) ??
    t(video.file ? 'videoFileNoUnitEvidence' : 'videoNoUnitEvidence', {}, lang);
  return {relation, label, evidence};
}

export function validateRoomVideos(home) {
  if (home.videos === undefined && home.roomVideo === undefined) return;
  const fail = message => { throw new Error(`Invalid home data: ${message}`); };
  const identifier = value => typeof value === 'string' && /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(value);
  if (!Array.isArray(home.videos) || home.videos.length > 100) fail('videos must be an array of at most 100 videos.');
  if (!Array.isArray(home.roomVideo) || home.roomVideo.length > 1000) fail('roomVideo must be an array of at most 1000 segments.');
  const videos = new Set(), rooms = new Set(home.rooms.map(room => room.id));
  for (const video of home.videos) {
    if (!video || !identifier(video.id) || videos.has(video.id)) fail('videos requires unique valid ids.');
    videos.add(video.id);
    if ('file' in video) {
      if ('youtubeId' in video || !identifier(home.id) || typeof video.file!=='string' ||
          ![1,2,3,4,5].some(n=>video.file==='./my/'+home.id+'/video/'+n)) fail('Invalid private video reference.');
    } else if (typeof video.youtubeId !== 'string' || !/^[A-Za-z0-9_-]{11}$/.test(video.youtubeId)) fail('videos.youtubeId must be an 11-character YouTube ID.');
    if (typeof video.title !== 'string' || !video.title.trim() || video.title.length > 300 || /[<>\u0000-\u001f\u007f]/.test(video.title)) fail('videos.title must be plain nonempty text.');
    if (![true, false, 'unknown'].includes(video.sameUnit)) fail('videos.sameUnit must be true, false or "unknown".');
  }
  const seen = new Set();
  for (const segment of home.roomVideo) {
    if (!segment || !rooms.has(segment.room)) fail('roomVideo.room must reference an existing room.');
    if (!videos.has(segment.video)) fail('roomVideo.video must reference an existing video.');
    if (![segment.startSeconds, segment.endSeconds].every(t => Number.isInteger(t) && t >= 0 && t <= 86400) || segment.endSeconds <= segment.startSeconds) fail('roomVideo times must be integer seconds with end > start.');
    const key = [segment.room, segment.video, segment.startSeconds, segment.endSeconds].join('/');
    if (seen.has(key)) fail('roomVideo contains a duplicate segment.');
    seen.add(key);
  }
}

export function roomVideoSegments(home, room) {
  return (home?.roomVideo || []).filter(segment => segment.room === room)
    .map(segment => ({ ...segment, source: home.videos.find(video => video.id === segment.video) }));
}

export function videoTime(seconds) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

export function roomVideoUrl(segment, embedded = true) {
  const url = new URL(embedded ? `https://www.youtube-nocookie.com/embed/${segment.source.youtubeId}` : 'https://www.youtube.com/watch');
  if (embedded) {
    url.search = new URLSearchParams({ start: segment.startSeconds, end: segment.endSeconds, autoplay: 1, playsinline: 1, rel: 0 });
  } else url.search = new URLSearchParams({ v: segment.source.youtubeId, t: `${segment.startSeconds}s` });
  return url.href;
}

export function createRoomVideoDialog({ button, dialog, select, player, title, warning, link, close, suspend, resume }) {
  let segments = [], activeRoom = null;
  const lang = tourLang();
  function originalText(text) {
    if (lang !== 'en') return document.createTextNode(text);
    const span = markHomeText(document.createElement('span'));
    span.textContent = text;
    return span;
  }
  function videoTitle(source) {
    const autoNumber = source.file && /^원본 영상(\d+)$/.exec(source.title);
    return autoNumber ? document.createTextNode(t('videoSourceNumber', {number:autoNumber[1]}, lang)) : originalText(source.title);
  }
  function play() {
    const segment = segments[Number(select.value)];
    if (!segment) return;
    const unit = videoUnitRelation(segment.source, lang);
    const recorded = recordedEvidence(segment.source);
    warning.hidden = segment.source.sameUnit === true;
    warning.replaceChildren(unit.label + ' · ', recorded != null ? originalText(recorded) : unit.evidence);
    title.replaceChildren(roomNameNode(activeRoom.name, lang), ' · ' + t('videoDialogClip', {}, lang));
    const help=link.closest?.('.video-help'),label=select.labels?.[0];
    if(help)help.hidden=Boolean(segment.source.file);
    if(label)label.textContent=t('videoSelectSegment', {}, lang);
    close.setAttribute?.('aria-label', t('videoClose', {}, lang));
    link.hidden=Boolean(segment.source.file);
    if(segment.source.file){
      link.removeAttribute('href');
      const video=document.createElement('video');
      video.controls=true;video.playsInline=true;video.preload='metadata';
      Object.assign(video.style,{width:'100%',height:'100%',objectFit:'contain'});
      video.addEventListener('loadedmetadata',()=>{
        video.currentTime=segment.startSeconds;
        video.play().catch(()=>{}); // Native controls remain usable when autoplay is disabled.
      },{once:true});
      video.addEventListener('play',()=>{if(video.currentTime>=segment.endSeconds)video.currentTime=segment.startSeconds;});
      const clamp=()=>{
        if(video.currentTime<segment.startSeconds)video.currentTime=segment.startSeconds;
        else if(video.currentTime>=segment.endSeconds){
          video.pause();
          if(video.currentTime>segment.endSeconds)video.currentTime=segment.endSeconds;
        }
      };
      video.addEventListener('timeupdate',clamp);video.addEventListener('seeked',clamp);
      video.src='/'+segment.source.file.slice(2);
      player.replaceChildren(video);
      return;
    }
    link.href = roomVideoUrl(segment, false);
    const iframe = document.createElement('iframe');
    iframe.title = `${roomName(activeRoom.name, lang)} · ${segment.source.title}`;
    iframe.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
    iframe.allowFullscreen = true;
    iframe.referrerPolicy = 'strict-origin-when-cross-origin';
    iframe.src = roomVideoUrl(segment);
    player.replaceChildren(iframe);
  }
  button.addEventListener('click', () => {
    if (!segments.length) return;
    suspend();
    select.replaceChildren(...segments.map((segment, i) => {
      const option = document.createElement('option');
      option.value = i;
      const unit = videoUnitRelation(segment.source, lang);
      option.append(`${videoTime(segment.startSeconds)}–${videoTime(segment.endSeconds)} · `, videoTitle(segment.source), ' · ' + unit.label);
      return option;
    }));
    select.value = '0';
    select.disabled = segments.length === 1;
    dialog.showModal();
    play();
  });
  select.addEventListener('change', play);
  function closeDialog() { player.replaceChildren(); if(dialog.open)dialog.close(); }
  close.addEventListener('click', closeDialog);
  dialog.addEventListener('cancel', event => { event.preventDefault(); closeDialog(); });
  dialog.addEventListener('close', () => { player.replaceChildren(); suspend(); resume(); button.focus({ preventScroll: true }); });
  return {
    update(home, roomId) {
      activeRoom = home?.rooms.find(room => room.id === roomId);
      segments = roomVideoSegments(home, roomId);
      button.disabled = !segments.length;
      if (segments.length) {
        button.replaceChildren(t('videoWatch', {}, lang) + ' · ', roomNameNode(activeRoom.name, lang), ' ' + videoTime(segments[0].startSeconds));
      } else {
        button.textContent = t('videoNoClip', {}, lang);
      }
      button.dataset.videoRoom = roomId || '';
    },
    close: closeDialog,
    get open() { return dialog.open; },
  };
}
