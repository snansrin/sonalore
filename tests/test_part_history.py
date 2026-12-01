import unittest
from sonalore.part_history import PartHistory, split_part, replace_part, sequence_layout, MAX_HISTORY


class PartHistoryTests(unittest.TestCase):
    def test_undo_redo_and_branch(self):
        h=PartHistory([(0,1),(3,5)])
        h.commit([(3,5)])
        self.assertEqual(h.undo(),[(0,1),(3,5)])
        self.assertEqual(h.redo(),[(3,5)])
        h.undo()
        h.commit([(0,1)])
        self.assertEqual(h.redo(),[(0,1)])

    def test_history_bound_and_invalid_edit(self):
        h=PartHistory([(0,1)])
        for i in range(MAX_HISTORY+5):
            h.commit([(i+1,i+2)])
        self.assertEqual(len(h.past),MAX_HISTORY)
        before=h.current
        with self.assertRaises(ValueError):
            h.commit([(5,4)])
        self.assertEqual(h.current,before)

    def test_split_trim_and_output_layout(self):
        parts=split_part([(10,12),(1,2)],0,11)
        self.assertEqual(parts,[(10,11),(11,12),(1,2)])
        parts=replace_part(parts,1,11.25,12)
        self.assertEqual(sequence_layout(parts),[(0,1,10,11),(1,1.75,11.25,12),(1.75,2.75,1,2)])
        with self.assertRaises(ValueError):
            split_part([(0,1)]*20,0,.5)

    def test_edge_trim_inward_and_minimum(self):
        from sonalore.part_history import trim_edge
        self.assertEqual(trim_edge((10,15),'left',2),(12,15))
        self.assertEqual(trim_edge((10,15),'right',-2),(10,13))
        self.assertEqual(trim_edge((10,15),'left',-2),(10,15))
        self.assertEqual(trim_edge((10,15),'right',2),(10,15))
        a,b=trim_edge((10,15),'left',20)
        self.assertAlmostEqual(b-a,.1)
        a,b=trim_edge((10,15),'right',-20)
        self.assertAlmostEqual(b-a,.1)
        with self.assertRaises(ValueError):
            trim_edge((10,15),'left',float('nan'))

    def test_edge_trim_is_undoable(self):
        from sonalore.part_history import trim_edge
        h=PartHistory([(0,5),(10,12)])
        h.commit([trim_edge((0,5),'right',-1),(10,12)])
        self.assertEqual(h.undo(),[(0,5),(10,12)])
        self.assertEqual(h.redo(),[(0,4),(10,12)])
