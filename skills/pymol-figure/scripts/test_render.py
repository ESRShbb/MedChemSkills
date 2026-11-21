"""Behavioral checks; run with the same Python/PyMOL interpreter as render.py."""
import json
from pathlib import Path
import tempfile
import unittest
import pymol2
from render import snapshot, select, render, resolve_input
from compose import compose


class InvariantTests(unittest.TestCase):
    def test_snapshot_detects_second_state_change(self):
        with pymol2.PyMOL() as p:
            c = p.cmd
            c.fragment('gly', 'structure_obj')
            c.create('structure_obj', 'structure_obj', 1, 2)
            baseline = snapshot(c)
            c.color('red', 'all')
            c.hide('everything')
            self.assertEqual(baseline, snapshot(c))
            c.translate([1, 0, 0], 'structure_obj', state=2, camera=0)
            self.assertNotEqual(baseline, snapshot(c))

    def test_snapshot_detects_bond_change(self):
        with pymol2.PyMOL() as p:
            c = p.cmd
            c.fragment('gly', 'structure_obj')
            baseline = snapshot(c)
            c.unbond('name N', 'name CA')
            self.assertNotEqual(baseline, snapshot(c))

    def test_empty_and_ambiguous_endpoints(self):
        with pymol2.PyMOL() as p:
            c = p.cmd
            c.fragment('gly', 'structure_obj')
            with self.assertRaises(ValueError):
                select(c, 'missing', 'resn ATP')
            with self.assertRaises(ValueError):
                select(c, 'ambiguous', 'all', single=True)
            self.assertEqual(select(c, 'unique', 'name CA', single=True), 1)

    def test_failure_is_recorded_not_passed(self):
        with tempfile.TemporaryDirectory(prefix='pymol-figure-test-') as tmp:
            root = Path(tmp)
            with pymol2.PyMOL() as p:
                p.cmd.fragment('gly')
                p.cmd.save(str(root/'input.pdb'))
            cfg = {'input': 'input.pdb', 'provenance': {'source': 'synthetic glycine fixture',
                   'type': 'other'}, 'protein': 'all', 'ligand': 'resn ATP'}
            config = root/'config.json'
            config.write_text(json.dumps(cfg))
            with self.assertRaises(ValueError):
                render(config, root/'failed')
            report = json.loads((root/'failed/validation.json').read_text())
            self.assertEqual(report['status'], 'failed')
            with self.assertRaises(ValueError):
                compose(root/'failed', root/'bad.svg')
            with self.assertRaises(ValueError):
                render(config, root/'failed')
            self.assertFalse((root/'bad.svg').exists())

    def test_existing_session_rejected(self):
        with tempfile.TemporaryDirectory(prefix='pymol-figure-test-') as tmp:
            root = Path(tmp)
            (root/'session.pse').write_bytes(b'not a coordinate file')
            with self.assertRaises(ValueError):
                resolve_input(root/'config.json', {'input': 'session.pse'})


if __name__ == '__main__':
    unittest.main(verbosity=2)
