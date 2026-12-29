# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for climate.py: the winds read at the levels' own heights, and the table packed in the
# order the flight core's prevailing (world/games/air/flight/climate.go) reads it.
#
# usage: python3 -I test_climate.py
import array, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import climate


class Between(unittest.TestCase):
    def test_reads_a_height_from_the_levels_about_it(self):
        heights, values = [100, 1100, 3100], [2, 4, 10]
        self.assertEqual(climate.between(heights, values, 600), 3)
        self.assertEqual(climate.between(heights, values, 2600), 8.5)

    def test_holds_the_nearest_beyond_either_end(self):
        self.assertEqual(climate.between([100, 1100], [2, 4], 0), 2)
        self.assertEqual(climate.between([100, 1100], [2, 4], 9000), 4)


class Table(unittest.TestCase):
    def test_lays_each_value_where_the_core_reads_it(self):
        size = climate.MONTHS * climate.LEVELS * climate.HIGH * climate.WIDE
        east, north, height = (array.array("f", bytes(4 * size)) for _ in range(3))
        for i in range(size):
            height[i] = 1500.0 * (i // (climate.HIGH * climate.WIDE) % climate.LEVELS)
        month, level, latitude, longitude = 8, 2, 55, 170  # September, 5,000 m: between the levels at 4,500 and 6,000 m
        for k in (3, 4):
            at = ((month * climate.LEVELS + k) * climate.HIGH + round((90 - latitude) / 2.5)) * climate.WIDE + round(longitude / 2.5)
            east[at], north[at] = 30, 12
        table = climate.bake(east, north, height)
        rows, columns = 180 // climate.ROWS_APART + 1, 360 // climate.COLUMNS_APART
        self.assertEqual(len(table), climate.MONTHS * len(climate.HEIGHTS) * rows * columns * 2)
        at = ((month * len(climate.HEIGHTS) + level) * rows + (90 - latitude) // climate.ROWS_APART) * columns + longitude // climate.COLUMNS_APART
        self.assertEqual((table[2 * at], table[2 * at + 1]), (50, -20))  # east, and south from the north it blows to


if __name__ == "__main__":
    unittest.main()
