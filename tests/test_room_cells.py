import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import room_cells  # noqa: E402


def wall(i, a, b, t=0.2):
    return {'id': f'w{i}', 'from': list(a), 'to': list(b), 'thickness': t}


def home(rooms, walls):
    return {'floor': {'minX': 0, 'minZ': 0, 'maxX': 6, 'maxZ': 4,
                      'footprint': [[0, 0], [6, 0], [6, 4], [0, 4]]},
            'rooms': rooms, 'walls': walls}


BOX = [wall(0, (0, 0), (6, 0)), wall(1, (6, 0), (6, 4)), wall(2, (6, 4), (0, 4)), wall(3, (0, 4), (0, 0))]


class RoomCellsTest(unittest.TestCase):
    def test_door_gap_is_closed_and_empty_room_cell_is_unassigned(self):
        # Partition at x=4 with a 0.9 m door gap; only the left room exists.
        walls = BOX + [wall(4, (4, 0), (4, 1.5)), wall(5, (4, 2.4), (4, 4))]
        res, labels, grid = room_cells.cells(home([{'id': 'living1', 'name': '거실', 'bounds': [0.3, 0.3, 3.7, 3.7]}], walls))
        cells = sorted(res['cells'], key=lambda c: c['bbox'][0])
        self.assertEqual(len(cells), 2)
        self.assertTrue(cells[0]['assigned'])
        self.assertFalse(cells[1]['assigned'])
        self.assertGreater(cells[1]['area_m2'], 6)
        self.assertEqual(room_cells.cell_at(labels, grid, 5, 2), cells[1]['cell'])
        self.assertTrue(res['closures'])

    def test_wide_opening_is_not_closed(self):
        walls = BOX + [wall(4, (4, 0), (4, 0.8)), wall(5, (4, 3.2), (4, 4))]
        res, _, _ = room_cells.cells(home([], walls))
        self.assertEqual(len(res['cells']), 1)


if __name__ == '__main__':
    unittest.main()


class DoorGapProbeTest(unittest.TestCase):
    """WO-147 A: the probe starts at the wall end (independent review findings)."""
    def test_short_collinear_gaps_are_closed(self):
        for gap in (0.1, 0.15, 0.2):
            walls = BOX + [wall(4, (4, 0), (4, 2.0)), wall(5, (4, 2.0 + gap), (4, 4))]
            res, _, _ = room_cells.cells(home([], walls))
            self.assertEqual(len(res['cells']), 2, gap)

    def test_wall_ending_on_a_crossing_wall_does_not_close_across_the_next_room(self):
        # Horizontal partition z=2 from x=0 to 6; a short wall ends on its centre line.
        walls = BOX + [wall(4, (0, 2), (6, 2)), wall(5, (3, 2), (3, 3.1))]
        res, labels, grid = room_cells.cells(home([], walls))
        for c in res['closures']:
            self.assertFalse(c['wall'] == 'w5' and c['to'][1] < 1.9, c)  # never through the z=2 wall
        # The lower room stays one cell (the old probe jumped the crossing wall and split it).
        self.assertEqual(room_cells.cell_at(labels, grid, 1, 1), room_cells.cell_at(labels, grid, 5, 1))
