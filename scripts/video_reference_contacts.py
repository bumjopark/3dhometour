#!/usr/bin/env python3
"""Private source-review sheets at explicit timestamps, never public assets."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw
from imageio_ffmpeg import get_ffmpeg_exe

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--video', type=Path, required=True)
p.add_argument('--times', required=True, help='Comma-separated seconds')
p.add_argument('--output', type=Path, required=True)
p.add_argument('--max-width',type=int,default=320,help='Keep source resolution up to this width; never upscale')
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=False)
times = [float(t) for t in a.times.split(',')]
rows = []
for i, t in enumerate(times):
    file = a.output / f'{i:03d}-{t:g}s.jpg'
    subprocess.run([get_ffmpeg_exe(), '-v', 'error', '-threads', '2', '-ss', str(t), '-i', str(a.video), '-frames:v', '1', '-vf', f"scale=w='min({a.max_width},iw)':h=-2", '-threads', '2', str(file)], check=True)
    if not file.is_file():
        (a.output/'failure.json').write_text(json.dumps({'video':str(a.video), 'failed_seconds':t, 'error':'No frame at timestamp; check video duration', 'completed_frames':rows}, indent=2)+'\n')
        raise ValueError(f'No source frame at {t}s; partial frames retained')
    rows.append({'seconds': t, 'file': file.name, 'pixels':list(Image.open(file).size),'sha256': hashlib.sha256(file.read_bytes()).hexdigest()})
for start in range(0, len(rows), 24):
    batch = rows[start:start+24]
    sheet = Image.new('RGB', (1280, ((len(batch)+3)//4)*210), '#17221d')
    draw = ImageDraw.Draw(sheet)
    for j, row in enumerate(batch):
        x, y = (j%4)*320, (j//4)*210
        im = Image.open(a.output/row['file']); im.thumbnail((318,180)); sheet.paste(im,(x,y))
        draw.text((x+5,y+184), f"{row['seconds']:g}s", fill='white')
    sheet.save(a.output / f'contact-{start//24:02d}.jpg', quality=88)
(a.output/'frames.json').write_text(json.dumps({'video': str(a.video), 'frames': rows}, indent=2)+'\n')
