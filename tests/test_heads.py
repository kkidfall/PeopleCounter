import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark_heads import fuse,project
from head_scores import merge_events
import head_detector


class HeadBench(unittest.TestCase):
    def test_hash_before_loading(self):
        with patch.object(head_detector,'MODEL',Path(__file__)):
            with self.assertRaises(ValueError):
                head_detector.load()

    def test_one_head_does_not_count_body_twice(self):
        boxes=[(70,180,130,290)]
        heads=[(100,191,20,20,.6)]
        self.assertEqual(fuse(boxes,heads),[(100,284)])
        self.assertEqual(fuse(boxes,heads,True),[(100,284)])

    def test_three_visible_heads_one_visible_body(self):
        boxes=[(70,180,130,290)]
        heads=[(100,191,20,20,.6),(76,188,20,20,.7),(122,186,20,20,.6)]
        self.assertEqual(fuse(boxes,heads,True),[(100,284),(76,278),(122,276)])

    def test_unmatched_head_and_near_duplicates(self):
        heads=[(80,150,20,18,.9),(83,153,20,18,.6)]
        self.assertEqual(fuse([],heads,True),[])
        self.assertEqual(fuse([],heads),[project(heads[0])])

    def test_merge_independent_counts_once(self):
        self.assertEqual(merge_events([91,108],[92,95,106]),[91,95,108])
        self.assertEqual(merge_events([50],[60]),[50])
        self.assertEqual(merge_events([50],[71]),[50,71])
        self.assertEqual(merge_events([],[3,3]),[3,3])
