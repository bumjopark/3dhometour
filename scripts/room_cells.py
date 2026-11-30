"""Enclosed floor cells of an automatic home, computed from its own walls.

The structure is not changed. Door gaps (a wall end facing another wall
within ``max_gap`` metres along the wall direction) are closed only for this
analysis, so every room-sized pocket of floor becomes one cell. A cell that no
room's bounds cover is an *unassigned cell*: the walls exist, the room does not.
"""
import math

import numpy as np
from scipy import ndimage

RES = 0.05


class Grid:
    def __init__(self, home, res=RES, pad=0.3):
        f = home['floor']
        self.res = res
        self.x0 = f['minX'] - pad
        self.z0 = f['minZ'] - pad
        self.w = int(math.ceil((f['maxX'] - f['minX'] + 2 * pad) / res)) + 1
        self.h = int(math.ceil((f['maxZ'] - f['minZ'] + 2 * pad) / res)) + 1

    def ij(self, x, z):
        return int(round((z - self.z0) / self.res)), int(round((x - self.x0) / self.res))

    def xz(self, i, j):
        return self.x0 + j * self.res, self.z0 + i * self.res


def _polygon_mask(grid, points):
    import cv2
    mask = np.zeros((grid.h, grid.w), np.uint8)
    pts = np.array([[round((x - grid.x0) / grid.res), round((z - grid.z0) / grid.res)] for x, z in points], np.int32)
    cv2.fillPoly(mask, [pts], 1)
    return mask.astype(bool)


def _wall_rect(grid, a, b, thickness, mask):
    (x1, z1), (x2, z2) = a, b
    half = max(thickness, grid.res) / 2
    if abs(z1 - z2) <= abs(x1 - x2):
        xa, xb, za, zb = min(x1, x2), max(x1, x2), z1 - half, z1 + half
    else:
        xa, xb, za, zb = x1 - half, x1 + half, min(z1, z2), max(z1, z2)
    i0, j0 = grid.ij(xa, za)
    i1, j1 = grid.ij(xb, zb)
    mask[max(i0, 0):min(i1, grid.h - 1) + 1, max(j0, 0):min(j1, grid.w - 1) + 1] = True


def wall_mask(home, grid):
    mask = np.zeros((grid.h, grid.w), bool)
    for w in home.get('walls', []):
        _wall_rect(grid, w['from'], w['to'], w.get('thickness', 0.2), mask)
    return mask


def close_door_gaps(home, grid, walls, max_gap=1.2):
    """Return (closed mask, closures). A closure runs from a wall end along the
    wall direction to the first wall pixel within ``max_gap`` metres."""
    closed = walls.copy()
    closures = []
    own = {}
    for w in home.get('walls', []):
        m = np.zeros_like(walls)
        _wall_rect(grid, w['from'], w['to'], w.get('thickness', 0.2), m)
        own[w['id']] = m
    for w in home.get('walls', []):
        (x1, z1), (x2, z2) = w['from'], w['to']
        length = math.hypot(x2 - x1, z2 - z1)
        if length < 1e-6:
            continue
        ux, uz = (x2 - x1) / length, (z2 - z1) / length
        for (ex, ez), (dx, dz) in (((x2, z2), (ux, uz)), ((x1, z1), (-ux, -uz))):
            others = walls & ~own[w['id']]
            # Probe from the wall end itself (WO-147 A). The old start at
            # thickness/2 + res skipped 0.1-0.2 m gaps and jumped over a crossing
            # wall whose centre line the end touched, closing across the next room.
            steps = int(max_gap / grid.res) + 1
            hit = None
            for k in range(1, steps + 1):
                d = k * grid.res
                i, j = grid.ij(ex + dx * d, ez + dz * d)
                if not (0 <= i < grid.h and 0 <= j < grid.w):
                    break
                if others[i, j]:
                    hit = d
                    break
            # A hit on the first step is a touching wall (T-junction): nothing to close.
            if hit is not None and hit > grid.res + 1e-9:
                end = (ex + dx * hit, ez + dz * hit)
                _wall_rect(grid, (ex, ez), end, w.get('thickness', 0.2), closed)
                closures.append({'wall': w['id'], 'from': [round(ex, 4), round(ez, 4)],
                                 'to': [round(end[0], 4), round(end[1], 4)], 'gap_m': round(hit, 3)})
    return closed, closures


def room_rect_mask(grid, bounds):
    m = np.zeros((grid.h, grid.w), bool)
    i0, j0 = grid.ij(bounds[0], bounds[1])
    i1, j1 = grid.ij(bounds[2], bounds[3])
    m[max(i0, 0):min(i1, grid.h - 1) + 1, max(j0, 0):min(j1, grid.w - 1) + 1] = True
    return m


def cells(home, max_gap=1.2, min_area=0.6, assigned_fraction=0.25):
    """Enclosed cells with their room coverage.

    ``assigned_fraction``: a cell is assigned to a room when that room's bounds
    cover at least this share of the cell. Auto bounds sit 0.2-0.5 m inside the
    walls, so a room's own cell is usually covered 50-90%.
    """
    grid = Grid(home)
    inside = _polygon_mask(grid, home['floor']['footprint'])
    walls = wall_mask(home, grid)
    closed, closures = close_door_gaps(home, grid, walls, max_gap)
    free = inside & ~closed
    labels, n = ndimage.label(free)
    rooms = [(r, room_rect_mask(grid, r['bounds'])) for r in home['rooms']]
    out = []
    px = grid.res * grid.res
    for k in range(1, n + 1):
        m = labels == k
        area = float(m.sum() * px)
        if area < min_area:
            continue
        ii, jj = np.nonzero(m)
        xa, za = grid.xz(ii.min(), jj.min())
        xb, zb = grid.xz(ii.max(), jj.max())
        bbox = [round(xa, 4), round(za, 4), round(xb, 4), round(zb, 4)]
        cover = []
        for r, rm in rooms:
            share = float((m & rm).sum() * px) / area
            if share > 0.01:
                cover.append({'room': r['id'], 'button': r['name'], 'share': round(share, 3)})
        cover.sort(key=lambda c: -c['share'])
        out.append({'cell': k, 'area_m2': round(area, 3), 'bbox': bbox,
                    'fill': round(area / max((xb - xa) * (zb - za), px), 3),
                    'covered_by': cover,
                    'assigned': bool(cover and cover[0]['share'] >= assigned_fraction)})
    return {'grid': {'res': grid.res, 'x0': grid.x0, 'z0': grid.z0, 'w': grid.w, 'h': grid.h},
            'closures': closures, 'cells': out}, labels, grid


def cell_at(result_labels, grid, x, z):
    i, j = grid.ij(x, z)
    if 0 <= i < grid.h and 0 <= j < grid.w:
        return int(result_labels[i, j]) or None
    return None
