"""Bake the approved doorway rule and reject every change outside bedroom poses."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POSE_FIELDS = ('spawn', 'yaw', 'pitch')
CODE_PATHS = (
    'scripts/bedroom_starts.py', 'scripts/bake_doorway_starts.mjs',
    'viewer/src/doorway-start.js', 'viewer/src/navigation.js',
    'viewer/src/room-boundaries.js', 'viewer/src/automatic-view.js',
    'configs/automation/draft-screening.json',
)


def changes(before, after):
    """Return the allowed delta, or fail before it can reach a published file."""
    def protected(home):
        result = copy.deepcopy(home)
        for room in result['rooms']:
            if room.get('autoKind') == 'bedroom':
                for key in POSE_FIELDS:
                    room.pop(key, None)
        return result
    if protected(before) != protected(after):
        raise ValueError('Doorway step changed a field outside bedroom spawn/yaw/pitch')
    rows = []
    for old, new in zip(before['rooms'], after['rooms']):
        if old.get('autoKind') != 'bedroom':
            continue
        fields = [k for k in POSE_FIELDS if (k in old, old.get(k)) != (k in new, new.get(k))]
        if fields:
            rows.append({'room': old['id'], 'button': old['name'], 'fields': fields,
                         'before': {k: old[k] for k in POSE_FIELDS if k in old},
                         'after': {k: new[k] for k in POSE_FIELDS if k in new}})
    return rows


def bake(source, output, command):
    """Use the same CLI/applyDoorwayStarts(start='doorway') as rebuild_candidate."""
    source, output = Path(source), Path(output)
    output.mkdir(parents=True, exist_ok=False)
    before = json.loads(source.read_text())
    command('doorway-starts', ['scripts/with-node.sh', 'node',
            'scripts/bake_doorway_starts.mjs', source, output / 'home.json', output / 'report.json'])
    after = json.loads((output / 'home.json').read_text())
    delta = changes(before, after)
    report = json.loads((output / 'report.json').read_text())
    names = {r['id']: r['name'] for r in before['rooms']}
    rooms = [{**r, 'button': names[r['room']],
              'reason': r.get('reason') or ('Existing doorway rule found a safe connected '
                         'observed-door position with an inward view'
                         if r['status'] == 'applied' else 'No position selected')}
             for r in report['rooms']]
    return after, {'rule': report['rule'], 'rooms': rooms,
                   'applied': sum(r['status'] == 'applied' for r in rooms),
                   'held': [r for r in rooms if r['status'] != 'applied'],
                   'only_bedroom_pose_changed': True, 'changes': delta}
