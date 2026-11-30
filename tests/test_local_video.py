import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import imageio_ffmpeg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import local_video


class VideoConversionTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ffprobe'), 'ffprobe locates a video packet in the test input')
    def test_recoverable_corruption_and_truncated_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = root/'source.mp4'
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-loglevel', 'error', '-f', 'lavfi',
                            '-i', 'testsrc2=s=160x96:r=12', '-t', '20', '-c:v', 'libx264',
                            '-movflags', '+faststart', str(clean)], check=True)
            packets = json.loads(subprocess.check_output([
                'ffprobe','-v','error','-select_streams','v:0','-show_packets',
                '-show_entries','packet=pos,size','-of','json',str(clean)]))['packets']
            raw = clean.read_bytes()
            packet = next(p for p in packets[10:] if int(p['size'])>100)
            at = int(packet['pos'])+12
            bad = root/'damaged.mp4'
            bad.write_bytes(raw[:at]+bytes(b^255 for b in raw[at:at+6])+raw[at+6:])
            cut = root/'shortened.mp4'
            cut.write_bytes(raw[:len(raw)*7//10])
            with patch.object(local_video,'batch_options',return_value=([],0)):
                ticks = []
                output = root/'complete.mp4'
                local_video.transcode(bad,output,progress=ticks.append)
                self.assertAlmostEqual(float(local_video.duration(output)),20,delta=1)
                self.assertEqual(ticks,sorted(set(ticks)))
                self.assertEqual(ticks[-1],100)
                with self.assertRaisesRegex(ValueError,'video-conversion'):
                    local_video.transcode(cut,root/'incomplete.mp4')
