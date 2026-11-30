"""Build argument lists for Roomtour's YouTube video downloads."""
import re
import sys
from urllib.parse import parse_qs, urlsplit

YTDLP = (sys.executable, '-m', 'yt_dlp')
VIDEO_ID = re.compile(r'[a-zA-Z0-9_-]{11}')


def youtube_id(value):
    if VIDEO_ID.fullmatch(value):
        return value
    url = urlsplit(value)
    video = ''
    if url.scheme in ('https', 'http') and not url.username and not url.password:
        if url.netloc in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'):
            if url.path == '/watch':
                ids = parse_qs(url.query).get('v', [])
                if len(ids) == 1:
                    video = ids[0]
            elif re.fullmatch(r'/(shorts|embed|live)/[^/]+/?', url.path):
                video = url.path.rstrip('/').split('/')[-1]
        elif url.netloc in ('youtu.be', 'www.youtu.be'):
            video = url.path.strip('/')
    if not VIDEO_ID.fullmatch(video):
        raise ValueError('Expected a YouTube video URL or an 11-character ID')
    return video


def video_url(value):
    return 'https://www.youtube.com/watch?v=' + youtube_id(value)


def download_command(video, height, destination):
    import imageio_ffmpeg

    formats = (f'bv*[height<={height}][ext=mp4]+ba[ext=m4a]/'
               f'b[height<={height}][ext=mp4]/b[height<={height}]')
    return [*YTDLP, '--no-playlist', '-f', formats, '--merge-output-format', 'mp4',
            '--remux-video', 'mp4', '--ffmpeg-location', imageio_ffmpeg.get_ffmpeg_exe(),
            '-o', str(destination), '--', video_url(video)]
