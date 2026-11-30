import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {tourText, t, selectTourLanguage} from '../src/tour-text.js';

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');

test('tour phrases have two nonempty translations with matching placeholders', () => {
  assert.deepEqual(Object.keys(tourText.ko), Object.keys(tourText.en));
  const fields = text => (text.match(/\{\w+\}/g) ?? []).sort();
  for (const key of Object.keys(tourText.ko)) {
    assert.ok(tourText.ko[key].trim(), key);
    assert.ok(tourText.en[key].trim(), key);
    assert.deepEqual(fields(tourText.ko[key]), fields(tourText.en[key]), key);
  }
  assert.equal(t('performance', {fps:'60 FPS', submit:'22 ms', software:'', scale:100}, 'ko'),
    '60 FPS · 렌더 제출 22 ms\n렌더 해상도 100%');
});

test('static tour labels and translated runtime choices are in the dictionary', () => {
  const html = read('../public/index.html');
  const keys = new Set();
  for (const match of html.matchAll(/\bdata-t(?:-aria-label|-title|-content)?="([^"]+)"/g)) {
    for (const key of match[1].split(' ')) keys.add(key);
  }
  for (const file of ['main','room-video','outside','mobile-tour','catalog-selection','apartment-context']) {
    const js = read('../src/' + file + '.js');
    for (const match of js.matchAll(/\bt\(\s*['"]([\w]+)['"]/g)) keys.add(match[1]);
  }
  for (const key of ['videoSameUnit','videoOtherUnit','videoMirrorUnit','videoUnknownUnit','videoFileNoUnitEvidence',
    'autoKind','handKind','draftKind','oneSpace','spaceCount','videoEvidence','planEvidence','fullscreenEnter','fullscreenExit']) keys.add(key);
  for (const key of keys) assert.ok(tourText.en[key] && tourText.ko[key], key);
});

test('explicit language overrides storage and a new visitor starts in Korean', () => {
  assert.equal(selectTourLanguage('ko','en'),'ko');
  assert.equal(selectTourLanguage('en','ko'),'en');
  assert.equal(selectTourLanguage(null,'en'),'en');
  assert.equal(selectTourLanguage('invalid','ko'),'ko');
  assert.equal(selectTourLanguage(null,null),'ko');
});
