#!/usr/bin/env python3
"""Compose the frozen WO-43 evidence stages for original-input generation.

No manual home, unit lookup table, or evaluation pack is read here. This module
adds orchestration only; the selected fusion and sequence rules stay unchanged.
"""
import json
import math
import sys
from pathlib import Path

from auto_plan import dump, sha
from auto_video_fusion import fuse
from auto_video_sequence import assign_sequence

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / 'configs/automation/sequence-fusion.json'


def fuse_files(context, coarse, topology, cuts, settings=SETTINGS):
    read = lambda p: json.loads(Path(p).read_text())
    params = read(settings)
    evidence = fuse(read(coarse), read(context), read(topology), read(cuts), params)
    evidence['context_sha256'] = sha(context)
    return evidence, params


def assign_fused(home, evidence, topology, video_rules, fusion_settings):
    params = {**video_rules, 'anchor_window_samples': math.ceil(
        fusion_settings['anchor_horizon_seconds'] / evidence['sample_seconds'])}
    audit = assign_sequence(home, evidence, topology, params)
    for video in home['videos']:
        # Identity relative to itself does not verify single-unit continuity.
        video['sameUnit'] = 'unknown'
        video['unitContinuousVerified'] = False
    return audit


def collect(manifest, context, topology, rules, model_config, output, command, coarse_cache=None):
    """Run independent type and scene evidence inside the generation command."""
    output.mkdir(parents=True, exist_ok=False)
    params = json.loads(rules.read_text())
    cached=None
    if coarse_cache:
        evidence=json.loads(coarse_cache.read_text())
        observations=json.loads(context.read_text())
        identity=lambda rows:{r['id']:(r['youtubeId'],r['sha256']) for r in rows}
        if evidence.get('status')!='completed' or identity(evidence['sources'])!=identity(observations['sources']):
            raise ValueError('Independent video cache source/status mismatch')
        if evidence['sample_seconds']!=params['video']['sample_seconds'] or evidence.get('manual_coordinates')!=0:
            raise ValueError('Independent video cache sampling/manual-coordinate mismatch')
        (output/'coarse').mkdir();dump(output/'coarse/report.json',evidence)
        cached={'path':str(coarse_cache),'sha256':sha(coarse_cache),'scope':'Automatic raw frame classifications only; fusion and room assignment recomputed.'}
    else:
        command('video-independent-type', [sys.executable, 'scripts/auto_evidence.py',
                'videos', '--manifest', manifest, '--sample-seconds',
                str(params['video']['sample_seconds']), '--model-config', model_config,
                '--output', output / 'coarse'])
    command('video-scene-cuts', [sys.executable, 'scripts/video_scene_cuts.py',
            '--manifest', manifest, '--output', output / 'cuts'])
    coarse = output / 'coarse/report.json'
    cuts = output / 'cuts/report.json'
    evidence, settings = fuse_files(context, coarse, topology, cuts)
    dump(output / 'fused-evidence.json', evidence)
    dump(output / 'provenance.json', {
        'context_sha256': sha(context), 'coarse_sha256': sha(coarse),
        'cuts_sha256': sha(cuts), 'topology_sha256': sha(topology),
        'settings_path': str(SETTINGS.relative_to(ROOT)),
        'settings_sha256': sha(SETTINGS), 'rules_sha256': sha(rules),
        'reference_home_read': False, 'operator_decisions': [],
        'coarse_observation_cache':cached,
        'method': 'Composition of frozen WO-43 independent type + temporal plan + measured cuts'})
    return evidence, settings
