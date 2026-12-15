"""Regression: prefer complete mixed-aspect cards over strong nested crops."""
import unittest

import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment

from app_service import propose
from scene_fixtures import make_case, make_negative


def match_whole(boxes, found, threshold):
    a, b = np.asarray(boxes), np.asarray(found).reshape(-1, 4)
    overlap = np.maximum(0, np.minimum(a[:, None, 2:], b[None, :, 2:])
                        - np.maximum(a[:, None, :2], b[None, :, :2])).prod(2)
    denom = np.maximum((a[:, 2:]-a[:, :2]).prod(1)[:, None],
                      (b[:, 2:]-b[:, :2]).prod(1)[None, :])
    matches = overlap / denom
    match_rows, match_cols = linear_sum_assignment(-(matches >= threshold).astype(int))
    return np.count_nonzero(matches[match_rows, match_cols] >= threshold)


class WholePhotoTests(unittest.TestCase):
    def test_mixed_aspect_native_and_shifted(self):
        image, boxes, _ = make_case()
        canvas = Image.new('RGB', (image.width+70, image.height+89), image.getpixel((0,0)))
        canvas.paste(image, (27, 51))
        for src, expected in ((image, boxes), (canvas, np.asarray(boxes)+[27,51,27,51])):
            with self.subTest(canvas=src.size):
                found = propose(src)
                self.assertLessEqual(len(found), 6)
                self.assertEqual(match_whole(expected, found, .80), 6)
                self.assertGreaterEqual(match_whole(expected, found, .90), 5)

    def test_outline_art_is_not_a_photo(self):
        art, _ = make_negative()
        self.assertEqual(propose(art), [])


if __name__ == '__main__':
    unittest.main()
