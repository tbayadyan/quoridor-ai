import unittest

from quoridor.gui.geometry import BoardGeometry


class TestHitTest(unittest.TestCase):
    def test_cells_round_trip(self):
        for n in (5, 7, 9):
            geo = BoardGeometry(n, 600, 600)
            for cell in range(n * n):
                x, y = geo.cell_center(cell)
                self.assertEqual(geo.hit_test(x, y), ('cell', cell))

    def test_walls_round_trip(self):
        for n in (5, 7, 9):
            geo = BoardGeometry(n, 640, 560)
            m = n - 1
            for anchor in range(m * m):
                for kind in "HV":
                    x1, y1, x2, y2 = geo.wall_rect(kind, anchor)
                    # points along the wall but away from the middle crossing
                    if kind == 'H':
                        pts = [(x1 + geo.s * 0.4, (y1 + y2) / 2), (x2 - geo.s * 0.4, (y1 + y2) / 2)]
                    else:
                        pts = [((x1 + x2) / 2, y1 + geo.s * 0.4), ((x1 + x2) / 2, y2 - geo.s * 0.4)]
                    pts.append(geo.wall_center(kind, anchor))
                    for x, y in pts:
                        hit = geo.hit_test(x, y, prefer=kind)
                        self.assertEqual(hit[0], 'wall')
                        self.assertEqual(hit[1], kind)
                        # The wall found must cover the clicked point.
                        rx1, ry1, rx2, ry2 = geo.wall_rect(hit[1], hit[2])
                        self.assertTrue(rx1 - 1 <= x <= rx2 + 1 and ry1 - 1 <= y <= ry2 + 1,
                                        (n, kind, anchor, hit))

    def test_outside(self):
        geo = BoardGeometry(9, 600, 600)
        self.assertIsNone(geo.hit_test(1, 1))
        self.assertIsNone(geo.hit_test(599, 599))


if __name__ == "__main__":
    unittest.main()
