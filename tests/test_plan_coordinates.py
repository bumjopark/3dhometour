import importlib.util
import unittest
from pathlib import Path


spec = importlib.util.spec_from_file_location(
    'build_additional_homes', Path(__file__).resolve().parents[1] / 'scripts/build_additional_homes.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PlanCoordinatesTest(unittest.TestCase):
    def test_reflection_preserves_distance_and_vertical_axis(self):
        origin, scale, axis_sum = [20, 40], .02, 500
        a, b = [60, 90], [320, 210]
        normal = [module.plan_point(p, origin, scale) for p in (a, b)]
        mirrored = [module.plan_point(p, origin, scale, axis_sum) for p in (a, b)]
        self.assertEqual([p[1] for p in normal], [p[1] for p in mirrored])
        self.assertAlmostEqual(normal[1][0] - normal[0][0], mirrored[0][0] - mirrored[1][0])
        self.assertAlmostEqual(normal[0][0] + mirrored[0][0], (axis_sum - 2 * origin[0]) * scale)
        self.assertEqual(module.plan_point([axis_sum-a[0], a[1]], origin, scale, axis_sum), normal[0])


if __name__ == '__main__':
    unittest.main()
