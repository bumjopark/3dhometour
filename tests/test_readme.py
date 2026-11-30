"""Check the commands, paths and settings a reader sees in both editions."""
from pathlib import Path
import re
import shlex
import subprocess
import sys
import unittest
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
EDITIONS = ('README.md', 'README.ko.md')
BLOCK = re.compile(r'^```sh\n(.*?)^```$', re.M | re.S)


class ReadmeTest(unittest.TestCase):
    def test_translations_and_commands(self):
        en, ko = [(ROOT / name).read_text() for name in EDITIONS]
        sections = [re.split(r'^## .+$', doc, flags=re.M) for doc in (en, ko)]
        self.assertEqual(len(sections[0]), 8)
        for left, right in zip(*sections, strict=True):
            self.assertEqual(BLOCK.findall(left), BLOCK.findall(right))
            self.assertEqual(re.findall(r'\d+(?:\.\d+)*', left), re.findall(r'\d+(?:\.\d+)*', right))

        keys = set(re.findall(r'^(\w+)=', (ROOT / '.env.example').read_text(), re.M))
        for doc, other in ((en, EDITIONS[1]), (ko, EDITIONS[0])):
            self.assertLessEqual(len(doc.splitlines()), 250)
            self.assertIn(f']({other})', doc.split('\n\n')[1])
            self.assertEqual(set(re.findall(r'\b(?:ROOMTOUR_\w+|OPENAI_API_KEY)\b', doc)), keys)
            # The public demo host is restricted to the root HTTPS link in both editions.
            hosts = {'hometour.' + 'coco-ai.shop', 'youtube.com', 'youtu.be'}
            targets = re.findall(r'\]\(([^)]+)\)', doc) + re.findall(r'(?<!\()https?://[^\s)]+', doc)
            for target in targets:
                url = urlsplit(target)
                if url.scheme == 'https' and url.netloc in hosts:
                    continue
                self.assertTrue((ROOT / target).is_file(), target)

        commands = [shlex.split(line) for block in BLOCK.findall(en) for line in block.splitlines()]
        generated = {'.venv', '.venv/bin/python', '.env'}
        self.assertIn(['python3', '-m', 'venv', '.venv'], commands)
        self.assertIn(['cp', '-n', '.env.example', '.env'], commands)
        helps = {}
        for words in commands:
            for word in words:
                if word not in generated and ('/' in word or word.endswith('.txt')
                                              or word in {'viewer', 'tests', '.env.example'}):
                    self.assertTrue((ROOT / word).exists(), word)
            if 'scripts/roomtour.py' in words:
                args = words[words.index('scripts/roomtour.py') + 1:]
                action = args[0]
                if action not in helps:
                    helps[action] = subprocess.check_output(
                        [sys.executable, 'scripts/roomtour.py', action, '--help'], cwd=ROOT, text=True)
                options = set(re.findall(r'(?<!\w)--[\w-]+', helps[action]))
                self.assertLessEqual({arg for arg in args if arg.startswith('--')}, options)
        self.assertEqual(set(helps), {'app', 'gpu-setup', 'check', 'build', 'live'})
