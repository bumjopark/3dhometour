#!/usr/bin/env python3
"""Metric scale of a traced floor plan from evidence inside the plan drawing.

Listing plans usually carry no dimension lines. Traced homes so far assumed an
outer width (e.g. 12 m), which then decides every plan wall, room and fixture
position. This tool replaces that guess with items a plan does draw at a known
real size: door openings, a bathtub, and the exclusive area of the unit.

Each length item gives a metres-per-pixel interval from its pixel length (plus
or minus the reading uncertainty) and the range of the standard size. The area
item gives only a lower bound: the official exclusive area cannot exceed the
area inside the traced outline minus the drawn balconies. Items are reported
separately; the tool never hides a disagreement by averaging it away.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def polygon_area(points) -> float:
    p = np.asarray(points, float)
    x, y = p[:, 0], p[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)


def length_interval(item, uncertainty_px):
    """m/px interval for a drawn length whose real size lies in standard_m."""
    pixels = float(np.linalg.norm(np.subtract(*np.asarray(item['pixels'], float))))
    u = item.get('uncertainty_px', uncertainty_px)
    lo_m, hi_m = item['standard_m']
    if pixels <= u or not 0 < lo_m <= hi_m:
        raise ValueError(f"{item['id']}: invalid pixel length or standard range")
    return pixels, (lo_m / (pixels + u), hi_m / (pixels - u))


def area_lower_bound(item):
    """The exclusive area is at most the outline minus balconies, so m/px >= sqrt(area / pixels)."""
    pixels = polygon_area(item['outline_px']) - sum(polygon_area(p) for p in item.get('excluded_px', []))
    if pixels <= 0:
        raise ValueError(f"{item['id']}: excluded regions exceed the outline")
    return pixels, float(np.sqrt(item['area_m2'] / pixels))


def estimate(cfg):
    current = cfg['current_m_per_px']
    rows, intervals, bound = [], [], 0.0
    for item in cfg['items']:
        if item['kind'] == 'length':
            pixels, (lo, hi) = length_interval(item, cfg.get('uncertainty_px', 1))
            intervals.append((lo, hi))
            rows.append({'id': item['id'], 'kind': 'length', 'pixels': pixels, 'standard_m': item['standard_m'],
                         'm_per_px': [lo, hi], 'factor_vs_current': [lo / current, hi / current],
                         'note': item.get('note')})
        elif item['kind'] == 'area_lower_bound':
            pixels, lo = area_lower_bound(item)
            bound = max(bound, lo)
            rows.append({'id': item['id'], 'kind': 'area_lower_bound', 'pixels2': pixels, 'area_m2': item['area_m2'],
                         'm_per_px_min': lo, 'factor_vs_current_min': lo / current, 'note': item.get('note')})
        else:
            raise ValueError(f"Unknown item kind {item['kind']}")
    if not intervals:
        raise ValueError('At least one length item is required')
    lows, highs = np.array(intervals).T
    intersection = [float(max(lows.max(), bound)), float(highs.min())]
    mids = np.sqrt(lows * highs)
    centre = float(np.exp(np.mean(np.log(mids))))
    return {
        'current_m_per_px': current, 'items': rows,
        'length_intersection_m_per_px': intersection if intersection[0] <= intersection[1] else None,
        'length_union_m_per_px': [float(lows.min()), float(highs.max())],
        'area_lower_bound_m_per_px': bound or None,
        'midpoint_geometric_mean_m_per_px': centre,
        'midpoint_factor_vs_current': centre / current,
        'midpoint_spread_vs_centre': [float(m / centre - 1) for m in mids],
        'midpoints_within_5_percent': bool(np.all(np.abs(mids / centre - 1) <= .05)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text())
    report = {'created_at': datetime.now(timezone.utc).isoformat(), 'tool': 'scripts/plan_scale.py',
              'config': str(args.config), 'config_sha256': sha(args.config),
              'script_sha256': sha(Path(__file__)), 'plan_image': cfg['plan_image'],
              'plan_image_sha256': sha(ROOT / cfg['plan_image']), **estimate(cfg),
              'limitations': ['Standard sizes are typical ranges for Korean apartments, not identified products.',
                              'Low-resolution drawings are stylised; one drawn element can disagree with another of the same real size.']}
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'config.json').write_bytes(args.config.read_bytes())
    (args.output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    keys = ('length_intersection_m_per_px', 'length_union_m_per_px', 'area_lower_bound_m_per_px',
            'midpoint_factor_vs_current', 'midpoints_within_5_percent')
    print(json.dumps({k: report[k] for k in keys}, indent=1))


if __name__ == '__main__':
    main()
