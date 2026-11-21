import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from render import resolve_input


class ConfigTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.config = self.root / 'job.json'
        self.source = self.root / 'input.cif'
        self.source.touch()
        self.options = {'input': 'input.cif', 'provenance': {'source': 'synthetic fixture', 'type': 'other'}}

    def test_input_relative_to_config(self):
        self.assertTrue(resolve_input(self.config, self.options).samefile(self.source))

    def test_missing_source(self):
        self.source.unlink()
        with self.assertRaisesRegex(ValueError, 'not found'):
            resolve_input(self.config, self.options)

    def test_session_requires_separate_workflow(self):
        self.source.rename(self.root / 'input.pse')
        with self.assertRaisesRegex(ValueError, 'coordinate files only'):
            resolve_input(self.config, dict(self.options, input='input.pse'))

    def test_missing_provenance(self):
        with self.assertRaisesRegex(ValueError, 'provenance.source'):
            resolve_input(self.config, dict(self.options, provenance={}))

    def test_unknown_model_type(self):
        with self.assertRaisesRegex(ValueError, 'provenance.type'):
            resolve_input(self.config, dict(self.options, provenance={'source': 'fixture', 'type': 'unspecified'}))
