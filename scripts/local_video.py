"""Validate and prepare private video sources before starting a generator."""
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

import imageio_ffmpeg

from roomtour_settings import batch_options
from youtube_input import youtube_id

EXTENSIONS = {'.mp4', '.m4v', '.mov', '.webm', '.mkv'}
INPUT_OPTIONS = ['-format_whitelist', 'mov,matroska', '-protocol_whitelist', 'file']
MAX_SECONDS = 1800


def source(value):
    if Path(value).suffix.lower() in EXTENSIONS:
        return Path(value)
    try:
        vid = youtube_id(value)
    except ValueError:
        raise ValueError('invalid-video') from None
    if vid.startswith('local-'):
        raise ValueError('reserved-video-id')
    return vid


def duration(path):
    """Use the video stream duration where available, including autorotated MOVs."""
    if not path.is_file() or not path.stat().st_size:
        raise ValueError('invalid-video')
    probe = shutil.which('ffprobe')
    if probe:
        result = subprocess.run([probe, '-v','error', *INPUT_OPTIONS, '-select_streams','V:0',
            '-show_entries','format=duration:stream=duration,codec_type', '-of','json','-i',str(path.resolve())],
            capture_output=True)
        try:
            data = json.loads(result.stdout)
            stream = data['streams'][0]
            stream_duration = stream.get('duration', 'N/A')
            seconds = Decimal(stream_duration if stream_duration != 'N/A' else data['format']['duration'])
            if stream['codec_type'] != 'video' or result.returncode:
                raise ValueError
        except (IndexError, KeyError, ValueError, InvalidOperation):
            raise ValueError('invalid-video') from None
    else:
        result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin','-hide_banner', *INPUT_OPTIONS,
            '-i',str(path.resolve()),'-map','0:V:0','-frames:v','1','-f','null','-'],capture_output=True)
        found = re.search(rb'Duration: (\d+):(\d+):([\d.]+)', result.stderr)
        if result.returncode or not found:
            raise ValueError('invalid-video')
        h,m,s = [Decimal(x.decode()) for x in found.groups()]
        seconds = h*3600 + m*60 + s
    if not seconds.is_finite() or seconds < 2:
        raise ValueError('short-video')
    return seconds


def prepare_sources(videos, inputs):
    if not 1 <= len(videos) <= 5:
        raise ValueError('video-count')
    seen = set()
    chosen = set()
    local = {}
    total = Decimal(0)
    size = 0
    for number, value in enumerate(videos, 1):
        if isinstance(value, Path):
            secs = duration(value)
            total += secs
            if total > MAX_SECONDS:
                raise ValueError('video-duration')
            size += value.stat().st_size
            with value.open('rb') as handle:
                identity = hashlib.file_digest(handle,'sha256').hexdigest()
            label = next(('local-'+identity[i:i+5] for i in range(len(identity)-4)
                          if 'local-'+identity[i:i+5] not in chosen), None)
            if label is None:
                raise ValueError('video-id-collision')
            chosen.add(label)
            local[number] = (label,secs)
        else:
            identity = value
        if identity in seen:
            raise ValueError('duplicate-video')
        seen.add(identity)
    check_space(inputs,size)
    return local, total, size


def check_space(path, size):
    if shutil.disk_usage(path).free < 2*size:
        raise ValueError('video-space')


def transcode(path, destination, *, seconds=None, progress=None):
    seconds = duration(path) if seconds is None else seconds
    prefix,_ = batch_options(0)
    cmd = [*prefix, imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-v','error','-progress','pipe:1',*INPUT_OPTIONS,
        '-i',str(path.resolve()),'-map','0:V:0','-map','0:a:0?',
        '-vf',"scale='if(gt(iw,ih),-2,min(720,iw))':'if(gt(iw,ih),min(720,ih),-2)',fps='min(30,source_fps)'",
        '-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k',
        '-map_metadata','-1','-map_chapters','-1','-movflags','+faststart',str(destination)]
    previous = 0
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True) as process:
        for line in process.stdout:
            key, _, value = line.strip().partition('=')
            if progress and key == 'out_time_us' and value.isdecimal():
                percent = min(99, int(int(value) / (float(seconds) * 10000)))
                if percent > previous:
                    progress(percent)
                    previous = percent
        status = process.wait()
    if status:
        raise ValueError('video-conversion')
    try:
        converted = duration(destination)
    except ValueError:
        raise ValueError('video-conversion') from None
    if seconds - converted > max(Decimal(1), seconds * Decimal('.02')):
        raise ValueError('video-conversion')
    if progress:
        progress(100)


def strip_local_links(value, ids):
    if isinstance(value, dict):
        return {k:strip_local_links(v, ids) for k,v in value.items()}
    if isinstance(value, list):
        return [strip_local_links(v,ids) for v in value]
    if isinstance(value,str) and value.startswith(('https://','http://')):
        try:
            if youtube_id(value) in ids:
                return None
        except ValueError:
            pass
    return value
