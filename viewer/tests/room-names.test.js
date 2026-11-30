import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { roomName, hasRoomName } from '../src/room-names.js';

test('every room and labeled exclusion in the release catalog has an English name', () => {
  const homes = JSON.parse(readFileSync(new URL('../../configs/release/catalog.json', import.meta.url), 'utf8'));
  assert.ok(homes.length > 0);
  for (const {id} of homes) {
    const source = new URL(`../public/homes/${id}.json`, import.meta.url);
    const {rooms, exclusions = []} = JSON.parse(readFileSync(source, 'utf8'));
    for (const name of [...rooms.map(r => r.name), ...exclusions.map(e => e.label).filter(Boolean)]) {
      assert.equal(roomName(name, 'ko'), name);
      assert.ok(hasRoomName(name), `${id}: ${name}`);
      assert.doesNotMatch(roomName(name, 'en'), /[가-힣#]/u);
    }
  }
});

test('numbers, compound rooms, separator variants and unlisted names', () => {
  assert.equal(roomName(' 침실 02 ', 'en'), 'Bedroom 02');
  assert.equal(roomName('침실1(안방)', 'en'), 'Bedroom 1 (primary)');
  assert.equal(roomName('침실 10·12 통합 옵션', 'en'), 'Bedrooms 10 + 12 (combined option)');
  for (const name of ['주방/식당', '주방 · 식당', '주방 식당']) {
    assert.equal(roomName(name, 'en'), 'Kitchen / dining room');
  }
  assert.equal(roomName('발코니2 · 다용도실', 'en'), 'Balcony 2 / utility room');
  assert.equal(roomName('다용도실1 · 출입 제한', 'en'), 'Utility room 1 (restricted)');
  for (const name of ['처음 본 이름 3', '침실#']) {
    assert.equal(hasRoomName(name), false);
    assert.equal(roomName(name, 'en'), name);
  }
});
