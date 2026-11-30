import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


def table_rows(document, section):
    body = document.split(f'## {section}\n', 1)[1].split('\n## ', 1)[0]
    return [tuple(cell.strip() for cell in line.strip('|').split('|'))
            for line in body.splitlines() if line.startswith('|')][2:]


class ThirdPartySourcesTest(unittest.TestCase):
    def test_package_pins_and_catalog_sources_are_documented(self):
        document = (ROOT / 'THIRD-PARTY.md').read_text()
        python_rows = table_rows(document, '파이썬 패키지 / Python packages')
        pins = {(name, version) for name, version, *_ in python_rows}
        for filename in ('requirements.txt', 'requirements-gpu.txt', 'requirements-test.txt'):
            for line in (ROOT / filename).read_text().splitlines():
                if '==' in line:
                    self.assertIn(tuple(line.split('==', 1)), pins, filename)

        browser_rows = table_rows(document, '브라우저 코드와 도구 / Browser code and tools')
        documented = {(name, version) for name, version, *_ in browser_rows}
        lock = json.loads((ROOT / 'viewer/package-lock.json').read_text())['packages']
        package = json.loads((ROOT / 'viewer/package.json').read_text())
        # Follow runtime edges from each direct dependency. Platform-specific
        # optional build binaries are not browser bundle dependencies.
        todo = set(package['dependencies']) | set(package['devDependencies'])
        checked = set()
        while todo:
            name = todo.pop()
            record = lock['node_modules/' + name]
            self.assertIn((name, record['version']), documented)
            checked.add(name)
            todo.update(set(record.get('dependencies', {})) - checked)

        homes = table_rows(document, '집 자료 / Home sources')
        catalog = json.loads((ROOT / 'configs/release/catalog.json').read_text())
        self.assertTrue(catalog)
        self.assertEqual({row['kind'] for row in catalog}, {'auto'})
        self.assertEqual([row['id'] for row in catalog], [row[0] for row in homes])
        for home_id, plan, videos, exterior, notice in homes:
            with self.subTest(home=home_id):
                home = json.loads((ROOT / 'viewer/public/homes' / (home_id + '.json')).read_text())
                for field, sources in [('floorplan', plan), ('video', videos)]:
                    url = re.search(r'https?://[^\s)]+', home['sources'][field]).group()
                    self.assertIn(f'({url})', sources)
                for video in home.get('videos', []):
                    if video.get('youtubeId'):
                        self.assertIn(video['youtubeId'], videos)
                self.assertTrue(exterior and notice)
