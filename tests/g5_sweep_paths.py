"""Pure tests: python tests/g5_sweep_paths.py."""
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("sweep_paths",Path(__file__).resolve().parents[1]/"sweep_paths.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class SweepPaths(unittest.TestCase):
    def test_open_and_disconnected(self):
        self.assertEqual(m.edge_chains([(2,1),(1,0),(5,4)]),[((0,1,2),False),((4,5),False)])
    def test_cycle(self):
        self.assertEqual(m.edge_chains([(2,0),(2,1),(1,0)]),[((0,1,2),True)])
    def test_branch(self):
        edges=[(1,0),(1,2),(1,3),(3,4)]
        paths=m.edge_chains(edges)
        actual=[]
        for chain,closed in paths:
            actual.extend(tuple(sorted(pair)) for pair in zip(chain,chain[1:]))
            if closed: actual.append(tuple(sorted((chain[-1],chain[0]))))
        self.assertEqual(sorted(actual),sorted(tuple(sorted(e)) for e in edges))
        self.assertEqual(paths,m.edge_chains(list(reversed(edges))))
    def test_modes_and_origin(self):
        paths=[[(10,20,5),(12,20,5)]]
        self.assertEqual(m.validate_paths(paths,[False]),("2D",(10,20,5)))
        self.assertEqual(m.validate_paths(paths,[False],"3D"),("3D",(10,20,5)))
        spatial=[[(10,20,5),(12,20,6)]]
        self.assertEqual(m.validate_paths(spatial,[False])[0],"3D")
        with self.assertRaises(ValueError):m.validate_paths(spatial,[False],"2D")
    def test_invalid_and_open_coincidence(self):
        for path,flag in [([(0,0,0),(0,0,0)],False), ([(0,0,0),(1,0,0)],True), ([(0,0,0),(float("nan"),1,0)],False)]:
            with self.assertRaises(ValueError):m.validate_paths([path],[flag])
        m.validate_paths([[(0,0,0),(1,0,0),(0,0,0)]],[False])
if __name__=="__main__":unittest.main()
