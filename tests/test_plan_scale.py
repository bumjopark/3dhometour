import sys
import math
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import plan_scale
import rescale_plan


class PlanScaleTests(unittest.TestCase):
    def test_length_items_report_intervals_and_their_overlap(self):
        cfg = {'current_m_per_px': .02, 'uncertainty_px': 1, 'items': [
            {'id': 'door', 'kind': 'length', 'pixels': [[0, 0], [30, 0]], 'standard_m': [.9, 1.0]},
            {'id': 'tub', 'kind': 'length', 'pixels': [[0, 0], [0, 50]], 'standard_m': [1.5, 1.7]},
            {'id': 'area', 'kind': 'area_lower_bound', 'area_m2': 50,
             'outline_px': [[0, 0], [300, 0], [300, 300], [0, 300]], 'excluded_px': [[[0, 0], [100, 0], [100, 100], [0, 100]]]}]}
        r = plan_scale.estimate(cfg)
        self.assertAlmostEqual(r['items'][0]['m_per_px'][0], .9 / 31)
        self.assertAlmostEqual(r['items'][0]['m_per_px'][1], 1.0 / 29)
        self.assertAlmostEqual(r['length_intersection_m_per_px'][0], 1.5 / 51)
        self.assertAlmostEqual(r['length_intersection_m_per_px'][1], 1.0 / 29)
        self.assertAlmostEqual(r['area_lower_bound_m_per_px'], (50 / 80000) ** .5)

    def test_disjoint_items_have_no_intersection(self):
        cfg = {'current_m_per_px': .02, 'items': [
            {'id': 'a', 'kind': 'length', 'pixels': [[0, 0], [10, 0]], 'standard_m': [1, 1]},
            {'id': 'b', 'kind': 'length', 'pixels': [[0, 0], [10, 0]], 'standard_m': [2, 2]}]}
        self.assertIsNone(plan_scale.estimate(cfg)['length_intersection_m_per_px'])


class RescalePlanTests(unittest.TestCase):
    def test_mixed_sources_keep_metric_size_and_scale_only_plan_endpoint(self):
        home = {'fixtures': [
            {'id': 'oven', 'box': [6, .2, 1, 6.6, .8, 1.6]},
            {'id': 'counter', 'box': [6, 0, .4, 6.6, .9, 3]},
            {'id': 'window', 'box': [7, 1, .37, 8, 2, .43]}]}
        policies = {'anchor': [6, .4], 'fixtures': {
            'oven': {'mode': 'anchor'},
            'counter': {'mode': 'anchor', 'scale_faces': [['z', 'max']]},
            'window': {'mode': 'scale'}}}
        out = rescale_plan.scale_xz(home, 1.25, policies)
        boxes = {f['id']: f['box'] for f in out['fixtures']}
        self.assertEqual(boxes['oven'], [7.5, .2, 1.1, 8.1, .8, 1.7000000000000002])
        self.assertEqual(boxes['counter'], [7.5, 0, .5, 8.1, .9, 3.75])
        self.assertEqual(boxes['window'], [8.75, 1, .4625, 10, 2, .5375])
        self.assertEqual(home['fixtures'][0]['box'][0], 6)

    def test_rotated_fixture_and_collision_follow_anchored_geometry(self):
        f = {'id': 'oven', 'position': [6.3, .5, 1.3], 'size': [.6, .6, .6],
             'rotationY': math.pi / 2}
        home = {'meshInterior': {'fixtures': [f]},
                'obstacles': [{'fixtureId': 'oven', 'bounds': [6, 1, 6.6, 1.6]}]}
        out = rescale_plan.scale_xz(home, 1.25, {'anchor': [6, .4], 'fixtures': {'oven': {'mode': 'anchor'}}})
        result = out['meshInterior']['fixtures'][0]
        for actual, expected in zip(result['position'], [7.8, .5, 1.4]):
            self.assertAlmostEqual(actual, expected)
        for actual in result['size']:
            self.assertAlmostEqual(actual, .6)
        for actual, expected in zip(out['obstacles'][0]['bounds'], [7.5, 1.1, 8.1, 1.7]):
            self.assertAlmostEqual(actual, expected)

    def test_policy_errors_fail_closed(self):
        home = {'fixtures': [{'id': 'a', 'box': [0, 0, 0, 1, 1, 1]}]}
        for policies in [
            {'fixtures': {}},
            {'fixtures': {'a': {'mode': 'other'}}},
            {'fixtures': {'a': {'mode': 'anchor'}}},
            {'anchor': [0, 0], 'fixtures': {'a': {'mode': 'anchor', 'scale_faces': [['y', 'max']]}}},
            {'anchor': [10, 0], 'fixtures': {'a': {'mode': 'anchor', 'scale_faces': [['x', 'max']]}}},
        ]:
            with self.subTest(policies=policies), self.assertRaises(ValueError):
                rescale_plan.scale_xz(home, 1.25, policies)

    def test_import_fitted_geometry_preserves_spec_evidence(self):
        spec = {'fixtures': [{'id': 'a', 'box': [0, 0, 0, 1, 1, 1], 'evidence': 'source'}]}
        home = {'meshInterior': {'fixtures': [
            {'id': 'a', 'type': 'cabinet', 'position': [2, 1, 3], 'size': [4, 2, .5], 'rotationY': math.pi / 2}]}}
        out = rescale_plan.import_fixture_geometry(spec, home)
        self.assertEqual(out['fixtures'][0]['box'], [1.75, 0, 1, 2.25, 2, 5])
        self.assertEqual(out['fixtures'][0]['evidence'], 'source')
        self.assertEqual(spec['fixtures'][0]['box'], [0, 0, 0, 1, 1, 1])

    def test_plan_coordinates_scale_and_heights_do_not(self):
        home = {'floor': {'minX': 0, 'maxX': 10, 'minZ': 0, 'maxZ': 8, 'footprint': [[0, 0], [10, 8]]},
                'start': {'x': 1, 'z': 2, 'yaw': 0},
                'rooms': [{'bounds': [0, 0, 2, 2], 'spawn': [1, 1]}],
                'walls': [{'from': [0, 0], 'to': [10, 0], 'thickness': .22, 'height': 2.4}],
                'openings': [{'from': [1, 0], 'to': [2, 0]}], 'exclusions': [{'bounds': [0, 0, 1, 1]}],
                'fixtures': [{'id': 'base', 'box': [1, 0, 1, 2, .9, 1.5]}]}
        out = rescale_plan.scale_xz(home, 1.5)
        self.assertEqual(out['floor']['maxX'], 15)
        self.assertEqual(out['start']['z'], 3)
        self.assertEqual(out['walls'][0]['to'], [15, 0])
        self.assertEqual(out['walls'][0]['thickness'], .22)
        self.assertEqual(out['fixtures'][0]['box'], [1.5, 0, 1.5, 3, .9, 2.25])
        self.assertEqual(home['fixtures'][0]['box'][3], 2)  # input untouched

    def test_vertical_face_group_moves_only_y(self):
        spec = {'fixtures': [{'id': 'top', 'box': [0, .86, 0, 1, .9, 1]}, {'id': 'splash', 'box': [0, .9, 0, 1, 1.6, .1]}]}
        out = rescale_plan.shift_faces(spec, [['top', 'y', 'both'], ['splash', 'y', 'min']], -.04)
        self.assertEqual([round(v, 6) for v in out['fixtures'][0]['box']], [0, .82, 0, 1, .86, 1])
        self.assertEqual([round(v, 6) for v in out['fixtures'][1]['box']], [0, .86, 0, 1, 1.6, .1])
        with self.assertRaises(ValueError):
            rescale_plan.shift_faces(spec, [['top', 'x', 'both']], .1)


if __name__ == '__main__':
    unittest.main()
