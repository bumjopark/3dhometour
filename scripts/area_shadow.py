"""Record the frozen area estimate without supplying it to house generation.

Prediction is saved before geometry and before separately authored ground truth.
Failure is an unavailable measurement, never a zero or a house-generation error.
"""
import argparse
import copy
import datetime
import json
from pathlib import Path

import numpy as np
from PIL import Image

from auto_area_scale import infer
from auto_plan import dump, sha

ROOT = Path(__file__).resolve().parents[1]


def record(plan, ocr, meta, output, activation):
    output.mkdir(parents=True, exist_ok=False)
    row = {
        'id': meta['id'], 'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'purpose': 'evaluation-only shadow; never used by metric generation',
        'used_for_generation': False, 'printed_ground_truth_read': False,
        'status': 'unavailable', 'axes': None, 'whole_extent_m': None,
        'plan_sha256': sha(plan), 'activation_path': str(activation),
        'code_sha256': sha(Path(__file__)),
    }
    try:
        if ocr['plan_sha256'] != row['plan_sha256']:
            raise ValueError('OCR provenance mismatch')
        rgb = np.asarray(Image.open(plan).convert('RGB'))
        _, audit, mask, polygon, region = infer(
            plan, rgb, copy.deepcopy(ocr), copy.deepcopy(meta), activation, output/'footprint')
        axes = dict(zip(('x', 'z'), audit['meters_per_pixel_axes']))
        extent = np.ptp(np.asarray(polygon), axis=0)
        row.update(status='predicted', axes=axes,
                   whole_extent_m={a: float(extent[i] * axes[a]) for i, a in enumerate(('x', 'z'))},
                   polygon=polygon, pixel_area=int(mask.sum()), region_selection=region,
                   area=audit['area'], raw_scale=audit['raw_scale'],
                   completeness=audit['completeness'], audit=audit)
    except Exception as error:
        row['reason'] = f'{type(error).__name__}: {error}'
    if (output/'footprint/evidence.json').exists():
        evidence=json.loads((output/'footprint/evidence.json').read_text())
        row.update(footprint_evidence=str(output/'footprint/evidence.json'),
                   region_selection=evidence['region_selection'],completeness=evidence['completeness'],excess=evidence.get('excess'))
    row['saved_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    dump(output / 'prediction.json', row)
    return {'status': row['status'], 'prediction': str(output / 'prediction.json'),
            'sha256': sha(output / 'prediction.json'), 'used_for_generation': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--ocr', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--activation', type=Path, default=ROOT / 'configs/automation/area-scale-activation.json')
    args = parser.parse_args()
    meta = json.loads(args.manifest.read_text())
    print(json.dumps(record(ROOT / meta['plan'], json.loads(args.ocr.read_text()), meta,
                            args.output, args.activation)))
