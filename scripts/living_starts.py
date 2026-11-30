"""Generator living-window stage, with a narrow mutation boundary."""
import copy
import json
from pathlib import Path

CODE_PATHS = ('scripts/living_starts.py', 'scripts/bake_living_starts.mjs',
              'viewer/src/automatic-view.js', 'viewer/src/window-start.js',
              'viewer/src/navigation.js', 'viewer/src/room-boundaries.js',
              'viewer/src/furnishing-catalog.js', 'configs/automation/default-rules.json',
              'configs/automation/living-window-start.json')
POSE_FIELDS = ('spawn', 'yaw', 'pitch')


def changes(before, after):
    def protected(home):
        result = copy.deepcopy(home)
        result.pop('start', None)
        for room in result['rooms']:
            if room.get('autoKind') == 'living':
                for key in POSE_FIELDS:
                    room.pop(key, None)
        return result
    if protected(before) != protected(after):
        raise ValueError('Living step changed a field outside living spawn/yaw/pitch and home.start')
    return [{'room': a['id'], 'button': a['name'],
             'before': {k: a.get(k) for k in POSE_FIELDS},
             'after': {k: b.get(k) for k in POSE_FIELDS}}
            for a, b in zip(before['rooms'], after['rooms'])
            if any((k in a, a.get(k)) != (k in b, b.get(k)) for k in POSE_FIELDS)]


def bake(source, output, command, rules):
    source, output = Path(source), Path(output)
    output.mkdir(parents=True, exist_ok=False)
    before = json.loads(source.read_text())
    command('living-window-starts', ['scripts/with-node.sh', 'node', 'scripts/bake_living_starts.mjs',
            source, output / 'home.json', output / 'report.json', rules])
    after = json.loads((output / 'home.json').read_text())
    delta = changes(before, after)
    report = json.loads((output / 'report.json').read_text())
    report.update(changes=delta, only_living_pose_and_home_start_changed=True)
    return after, report
