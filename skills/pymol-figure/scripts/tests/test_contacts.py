import json
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contact_candidates import parse, digest
from contact_scene import draw, examples


class ContactTests(unittest.TestCase):
    def setUp(self):
        t = TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.p = self.root / "fixture.pdb"
        self.p.write_text(
            "ATOM      1  N   MET A  10       1.000   0.000   0.000  1.00 10.00           N  \nHETATM    2  N2  LIG B  20       3.700   0.000   0.000  1.00 10.00           N  \n"
        )
        self.x = self.root / "report.xml"
        self.xml = '<report><plipversion>test</plipversion><bindingsite><identifiers><hetid>LIG</hetid><chain>B</chain><position>20</position><inchikey>REF</inchikey></identifiers><interactions><hydrogen_bonds><hydrogen_bond id="1"><restype>MET</restype><reschain>A</reschain><resnr>10</resnr><protisdon>True</protisdon><donoridx>1</donoridx><acceptoridx>2</acceptoridx><ligcoo><x>3.700</x><y>0</y><z>0</z></ligcoo><protcoo><x>1</x><y>0</y><z>0</z></protcoo></hydrogen_bond></hydrogen_bonds></interactions></bindingsite></report>'
        self.x.write_text(self.xml)

    def read(self, key="REF"):
        return parse(self.x, self.p, "LIG:B:20", ["A"], key)

    def test_source_atoms_and_roles(self):
        row = self.read()["rows"][0]
        self.assertEqual(
            row["atoms"], {"lig": ["LIG:B:20/N2"], "prot": ["MET:A:10/N"], "water": []}
        )
        self.assertEqual(row["geometry"]["protisdon"], "True")

    def test_same_serial_wrong_coordinates_excluded(self):
        self.x.write_text(self.xml.replace("3.700", "1.500"))
        r = self.read()["rows"]
        self.assertFalse(r[0]["mapped"])
        self.assertFalse(examples(r))

    def test_candidate_with_wrong_chemistry_cannot_draw(self):
        report = self.read("DIFFERENT")
        self.assertTrue(report["rows"][0]["mapped"])
        self.assertFalse(report["chemistry_checked"])
        cfg = {k: report[k] for k in ["source_sha256", "chains", "ligand"]}
        cfg["source"] = "synthetic"
        p = self.root / "cfg"
        p.write_text(json.dumps(cfg))
        tab = self.root / "table"
        tab.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "chemistry"):
            draw(self.p, p, self.root / "new", tab)
        self.assertFalse((self.root / "new").exists())

    def test_partner_chain_and_ligand_ambiguity(self):
        self.assertFalse(parse(self.x, self.p, "LIG:B:20", ["C"])["rows"][0]["mapped"])
        self.x.write_text(
            self.xml.replace(
                "</report>",
                self.xml.split("<bindingsite>")[1]
                .split("</report>")[0]
                .join(["<bindingsite>", "</report>"]),
            )
        )
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.read()
