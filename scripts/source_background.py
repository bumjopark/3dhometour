"""Identify edge-connected paper panels from the source pixels."""
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi


@lru_cache(maxsize=1)
def _default_pale_policy():
    # Area-scale profiles also select a diagram and crop its footprint. Older
    # profiles enable paper removal but predate the tint settings.
    rules = Path(__file__).resolve().parents[1] / 'configs/automation/default-rules.json'
    return json.loads(rules.read_text())['plan']['page_background_pale']


def _edge_connected(mask):
    seeds = np.zeros_like(mask)
    seeds[0], seeds[-1] = mask[0], mask[-1]
    seeds[:, 0], seeds[:, -1] = mask[:, 0], mask[:, -1]
    return ndi.binary_propagation(seeds, mask=mask)


def page_background(rgb, params):
    """Remove edge-connected neutral panels and supported pale paper tints."""
    result = np.zeros(rgb.shape[:2], bool)
    if not params.get('remove_page_background', False):
        return result
    edge = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    colors, counts = np.unique(edge, axis=0, return_counts=True)
    tolerance = params['page_background_tolerance']
    minimum = params['page_background_minimum']
    pixels = rgb.astype(np.int16)
    pale = params['page_background_pale'] if 'page_background_pale' in params else _default_pale_policy()
    tones = []
    for color, count in zip(colors, counts):
        chroma = int(color.max()) - int(color.min())
        if count >= 20 and chroma <= tolerance and minimum <= color.mean() < 242:
            flat = np.max(np.abs(pixels - color), axis=2) <= tolerance
            result |= _edge_connected(flat)
        elif (pale and tolerance < chroma <= pale['maximum_chroma']
              and color.min() >= pale['minimum_channel']
              and count >= len(edge) * pale['minimum_edge_fraction']):
            tones.append(color)
    if tones:
        # Several edge tones can belong to one continuous printed gradient.
        # Flood their union once so a wall still isolates an identically tinted room.
        paper = np.zeros_like(result)
        for color in tones:
            paper |= np.max(np.abs(pixels - color), axis=2) <= pale['color_tolerance']
        result |= _edge_connected(paper)
    return result

