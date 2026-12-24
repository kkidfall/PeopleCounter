import unittest

from counter import Polygon,configured_counter,footpoint
from detector import merge_views
from overlap_scores import clusters


class OverlapTests(unittest.TestCase):
    def test_staggered_and_same_frame_groups(self):
        self.assertEqual(clusters([0,10,21]),set())
        self.assertEqual(clusters([0,10,20,25,50]),{0,1,2,3})
        self.assertEqual(clusters([7,7,7]),{0,1,2})

    def test_reordered_detections_do_not_duplicate(self):
        primary=[(10,60,50,160),(30,60,70,160),(50,60,90,160)]
        second=[(51,58,92,161),(11,59,51,161),(31,61,71,161)]
        self.assertEqual(merge_views(primary,second),primary)
        self.assertEqual(merge_views(primary,[]),primary)
        self.assertEqual(merge_views([],second),second)

    def test_single_box_cannot_suppress_three(self):
        boxes=[(10,60,50,160),(30,60,70,160),(50,60,90,160)]
        combined=merge_views([boxes[1]],boxes)
        self.assertCountEqual(combined,boxes)
        self.assertEqual(merge_views([boxes[1]],[boxes[1]]),[boxes[1]])

    def test_different_levels(self):
        top=(10,0,110,48)
        low=(10,50,110,110)
        self.assertEqual(merge_views([top],[low]),[top,low])

    def test_trio_across_both_edges(self):
        c=configured_counter(Polygon(((100,70),(240,70),(240,210),(100,210))),True,True)
        for x in range(30,290,5):
            boxes=[(x+i-19,50,x+i+19,160) for i in (-20,0,20)]
            combined=merge_views([boxes[1]],boxes)
            c.update([footpoint(b,.05) for b in combined])
        self.assertEqual((c.entered,c.left),(3,3))

    def test_opt_in_only(self):
        from fleet import Fleet
        from detector import detect_region
        from unittest.mock import Mock
        detect=Mock(return_value=[])
        self.assertEqual(detect_region(detect,object()),[])
        detect.assert_called_once()
        for settings in [dict(overlap=True),dict(overlap='false',crowd=True,booth=True)]:
            with self.assertRaises(ValueError):
                Fleet(':memory:',{'feeds':[dict(id=1,name='Test',source=0,**settings)]})

    def test_region_translation_after_merging(self):
        from unittest.mock import MagicMock, patch
        from detector import detect_region
        view=MagicMock(shape=(200,300,3))
        with patch('detector.enhanced_boxes',return_value=[(1,1,20,40),(17,1,36,40)]) as extra:
            result=detect_region(lambda v:[],view,(20,30,120,130),True)
            extra.assert_called_once()
        self.assertEqual(result,[(21,31,40,70),(37,31,56,70)])

    def test_isolated_or_touching_extra_is_rejected(self):
        from detector import supported_splits
        base=(10,60,50,160)
        isolated=(50,60,90,160)
        self.assertEqual(supported_splits([base],[base,isolated],[isolated]),[base])
        self.assertEqual(supported_splits([base],[isolated],[isolated]),[base])

    def test_overlapping_pair_is_supported(self):
        from detector import supported_splits
        a,b=(10,60,50,160),(35,60,75,160)
        self.assertEqual(supported_splits([a],[a,b],[b]),[a,b])
