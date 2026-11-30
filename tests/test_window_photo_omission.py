import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class WindowPhotoOmissionTests(unittest.TestCase):
    def test_only_window_overlay_is_removed_and_nonwindow_photo_is_rejected(self):
        config=json.loads((ROOT/'configs/furnishings/suwon84aot.json').read_text())
        base=json.loads((ROOT/config['base']).read_text())
        fixtures=base['meshInterior']['fixtures']
        window=next(f for f in fixtures if f['type'] in ['window','living-window'] and any(p['id']==f['id']+'-photo' for p in fixtures))
        overlay=window['id']+'-photo'
        other=next(f['id'] for f in fixtures if f['type']=='photo-panel' and f['id']!=overlay)
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            for number,ids in enumerate(([overlay],[other])):
                config['omitWindowPhotoPanels']=ids;path=folder/f'config-{number}.json';path.write_text(json.dumps(config))
                target=folder/f'home-{number}.json'
                result=subprocess.run(['node',str(ROOT/'scripts/furnish_home.mjs'),'--config',str(path),'--output',str(target)],cwd=ROOT,capture_output=True,text=True)
                if number==0:
                    self.assertEqual(result.returncode,0,result.stderr)
                    home=json.loads(target.read_text())
                    self.assertEqual(home['meshInterior']['fixtures'],[f for f in fixtures if f['id']!=overlay])
                    self.assertEqual(home['walls'],base['walls'])
                else:
                    self.assertNotEqual(result.returncode,0)
                    self.assertIn('Only a named window photo overlay',result.stderr)
                    self.assertFalse(target.exists())
