import json
import sys
import math
import unittest
import tempfile
import subprocess
from pathlib import Path

import openpyxl
from rdkit import Chem
from rdkit import rdBase

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import sar
import reports


class TestSAR(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        self.assets = ROOT / "assets"

    def fixture(self, mode="exploratory", **kw):
        config = json.loads((self.assets / (mode + ".json")).read_text())
        return sar.run(self.assets / "example.csv", {**config, **kw})[0]

    def data(self, lines, config=None, header="id,smiles,IC50_nM", **kw):
        p = self.p / "table.csv"
        p.write_text(header + "\n" + lines, encoding="utf8")
        with rdBase.BlockLogs():
            return sar.run(p, config or {}, **kw)[0]

    def test_complete_square(self):
        d = self.fixture()
        self.assertEqual(d["meta"]["verified_maps"], 6)
        self.assertEqual(len(d["Pairs"]), 9)
        self.assertEqual(len(d["MultiSite"]), 6)
        self.assertEqual(len(d["Cycles"]), 1)
        r = d["Cycles"][0]
        self.assertAlmostEqual(r["residual"], -math.log10(25))
        self.assertAlmostEqual(r["additive_nm"], 2)
        self.assertEqual(r["observed_nm"], 50)
        self.assertEqual([g["missing"] for g in d["Gaps"]], ["E", "E"])

    def test_counterexample(self):
        t = next(t for t in self.fixture()["Trends"] if t["site"] == "R1")
        self.assertEqual((t["positive_pairs"], t["negative_pairs"]), ("A → B", "C → D"))
        self.assertEqual((t["comparisons"], t["exact"]), (3, 2))

    def test_hypothesis(self):
        effects = self.fixture("hypothesis")["Pairs"]
        self.assertEqual([r["assessment"] for r in effects], ["supports", "opposes", "unresolved"])
        self.assertEqual(effects[0]["role"], "anchor")
        self.assertAlmostEqual(effects[0]["fold"], 10)
        self.assertAlmostEqual(effects[2]["min_fold"], 6.25)
        self.assertNotIn("delta", effects[2])
        self.assertEqual(effects[0]["delta_HBD"], -1)

    def test_reverse_anchor(self):
        r = self.fixture("hypothesis", anchor=["B", "A"], min_delta=0.6)["Pairs"]
        self.assertEqual(r[0]["assessment"], "opposes")
        self.assertEqual(r[1]["assessment"], "unresolved")
        self.assertAlmostEqual(r[0]["fold"], 0.1)

    def test_multisite_hypothesis_refused(self):
        with self.assertRaises(ValueError):
            self.fixture("hypothesis", anchor=["A", "D"])

    def test_historical_order(self):
        h = self.fixture("retrospective")["History"]
        self.assertEqual([r["site"] for r in h], ["R1", "not a matched step", "R1"])
        self.assertEqual(h[1]["a"], "B")
        with self.assertRaises(ValueError):
            self.fixture("retrospective", sequence=["A", "A"])

    def test_cliff_cutoffs(self):
        self.assertEqual(len(self.fixture(similarity=0, cliff_log=1)["Cliffs"]), 1)
        self.assertFalse(self.fixture(similarity=1)["Cliffs"])
        with self.assertRaises(ValueError):
            self.fixture(similarity=2)

    def test_mixed_units(self):
        d = self.data(
            "a,CCO,Ki,0.01,µM\nb,CCN,pKi,>8,\nc,CCC,Ki,1500,pM", header="id,smiles,endpoint,value,unit"
        )
        self.assertEqual(len(d["Panels"]), 1)
        self.assertEqual(
            [(r["value"], r["relation"]) for r in d["Measurements"]], [(10, "="), (10, "<"), (1.5, "=")]
        )

    def test_bounds_overlap(self):
        d = self.data("a,Oc1ccccc1,>10\nb,Fc1ccccc1,>20")
        self.assertEqual(d["Pairs"][0]["effect"], "indeterminate bound")
        self.assertEqual(d["Trends"][0]["exact"], 0)

    def test_unit_conflict_missing_and_invalid(self):
        d = self.data("a,CCC,1 mM\nb,CCO,NA\nc,COC,0\nd,CCN,inf\ne,CCCl,2")
        self.assertEqual([r["id"] for r in d["Measurements"]], ["e"])
        with self.assertRaises(ValueError):
            self.data("a,CCC,20", header="id,smiles,Ki")

    def test_repeats(self):
        d = self.data(
            "a,CCN,100,1,independent\na,CCN,1,2,independent\nb,CCC,5,1,technical",
            header="id,smiles,IC50_nM,replicate,replicate_type",
        )
        self.assertEqual(len(d["Measurements"]), 1)
        r = d["Measurements"][0]
        self.assertAlmostEqual(r["value"], 10)
        self.assertAlmostEqual(r["sd_score"], math.sqrt(2))

    def test_unmarked_repeats(self):
        d = self.data("a,CCN,100\na,CCN,1")
        self.assertEqual(d["Measurements"], [])

    def test_split_condition(self):
        for column in (
            "batch",
            "plate",
            "time",
            "dose",
            "assay",
            "cell",
            "target",
            "species",
            "protocol",
            "buffer",
        ):
            d = self.data(
                "a,Oc1ccccc1,1,X\nb,Fc1ccccc1,8,Y",
                {"condition_columns": ["buffer"]} if column == "buffer" else {},
                header="id,smiles,IC50_nM," + column,
            )
            self.assertEqual(len(d["Panels"]), 2, column)
            self.assertEqual(len(d["Unpaired"]), 1, column)
            self.assertFalse(d["Pairs"])

    def test_custom_wide_table(self):
        d = self.data(
            "01,CCC,1,10\n02,CCN,5,8",
            {
                "columns": {"id": "code"},
                "defaults": {"unit": "nM", "endpoint": "Ki"},
                "measurements": [{"column": "X", "target": "X"}, {"column": "Y", "target": "Y"}],
                "selectivity": [dict(on=dict(target="X"), off=dict(target="Y"), basis="synthetic")],
                "objectives": [
                    dict(panel=dict(target="X"), goal="lower"),
                    dict(panel=dict(target="Y"), goal="higher"),
                ],
            },
            header="code,smiles,X,Y",
        )
        self.assertEqual(d["Selectivity"][0]["off_over_on"], 10)
        self.assertEqual(d["Objectives"][1]["dominated_by"], "01")

    def test_selectivity_requires_basis(self):
        with self.assertRaises(ValueError):
            self.data(
                "a,CCC,1,X\na,CCC,10,Y",
                {"selectivity": [dict(on=dict(target="X"), off=dict(target="Y"))]},
                header="id,smiles,IC50_nM,target",
            )

    def test_linear(self):
        d = self.data(
            "a,Fc1ccccc1,inhibition,40,%,5 nM\nb,Oc1ccccc1,inhibition,55,%,5 nM\nc,CCC,inhibition,75,%,",
            header="id,smiles,endpoint,value,unit,dose",
        )
        r = d["Pairs"][0]
        self.assertEqual(abs(r["delta"]), 15)
        self.assertEqual(r["metric"], "percentage points")
        self.assertNotIn("fold", r)
        self.assertFalse(d["Cliffs"])
        self.assertEqual(len(d["Measurements"]), 2)

    def test_degrader(self):
        d = self.data(
            "a,CCCOC,CC[*:1],[*:1]C[*:2],[*:2]OC,DC50,12,nM,4 h\nb,CCCCOC,CC[*:1],[*:1]CC[*:2],[*:2]OC,DC50,3,nM,4 h\nc,CCCCN,CC[*:1],[*:1]CC[*:2],[*:2]OC,Dmax,80,%,",
            header="id,smiles,warhead,linker,e3,endpoint,value,unit,time",
        )
        self.assertEqual(d["Pairs"][0]["site"], "linker")
        self.assertEqual(d["meta"]["verified_maps"], 2)
        self.assertEqual(d["Source"][2]["status"], "missing exposure time")

    def test_identity(self):
        d = self.data("a,CCC,1\nb,CCC,10\nc,CCO,1\nc,COC,2\nd,C.CC,2\ne,C1,2\nf,CCCCl,3")
        self.assertEqual([m["id"] for m in d["Measurements"]], ["f"])
        self.assertFalse(d["Pairs"])

    def test_stereo_preserved(self):
        d = self.data("a,C[C@H](F)Cl,10\nb,C[C@@H](F)Cl,15\nc,CC(F)Cl,1")
        self.assertEqual(len({x["smiles"] for x in d["Structures"]}), 3)
        self.assertEqual([x["unspecified_stereo"] for x in d["Structures"]], [0, 0, 1])

    def test_acyclic(self):
        d = self.data("a,CCCCCl,10\nb,CCCCF,15")
        self.assertEqual(d["Pairs"][0]["method"], "single cut")
        self.assertFalse(
            self.data("a,CCCCCl,10,X\nb,CCCCF,15,Y", header="id,smiles,IC50_nM,series")["Pairs"]
        )

    def test_unmatched_core(self):
        d = self.data("a,CCCCCl,10\nb,CCCCF,15", {"cores": {"demo": "c1ccccc1[*:1]"}})
        self.assertFalse(d["Pairs"])
        self.assertIn("mapping_note", d["Structures"][0])

    def test_invalid_config(self):
        for config in (
            dict(corres={}),
            dict(mode="magic"),
            dict(cores={"a": "C(*)C"}),
            dict(sequence=["A", "B"]),
        ):
            with self.assertRaises(ValueError):
                self.data("a,CCC,1", config)

    def test_sdf(self):
        p = self.p / "source.sdf"
        m = Chem.MolFromSmiles("CCO")
        m.SetProp("_Name", "abc")
        m.SetProp("Ki_nM", "3")
        with Chem.SDWriter(str(p)) as writer:
            writer.write(m)
        self.assertEqual(sar.run(p, {})[0]["Measurements"][0]["value"], 3)
        self.assertEqual(
            self.data("abc,1", header="id,IC50_nM", structures=p)["Structures"][0]["smiles"], "CCO"
        )
        with self.assertRaises(ValueError):
            self.data("abc,CCC,1", structures=p)

    def test_cdxml(self):
        p = self.p / "sample.cdxml"
        p.write_text(
            '<CDXML BondLength="14.4"><page id="1"><fragment id="2"><n id="3" p="0 0"/><n id="4" p="14.4 0" Element="8"/><b id="5" B="3" E="4" Order="1"/></fragment></page></CDXML>'
        )
        d = self.data("a,1,15", header="id,structure_index,IC50_nM", structures=p)
        self.assertEqual(d["Structures"][0]["smiles"], "CO")
        with self.assertRaises(ValueError):
            self.data("a,2,15", header="id,structure_index,IC50_nM", structures=p)

    def test_smi_tsv(self):
        for ext, body in [("smi", "CCO a"), ("tsv", "id\tsmiles\na\tCCO")]:
            p = self.p / ("sample." + ext)
            p.write_text(body)
            d = sar.run(p, {})[0]
            self.assertEqual(d["Structures"][0]["id"], "a")
            self.assertFalse(d["Measurements"])

    def test_xlsx(self):
        b = openpyxl.Workbook()
        b.create_sheet()
        b.active.append(["id", "smiles", "IC50_nM"])
        b.active.append(["a", "CCO", 1])
        f = self.p / "example.xlsx"
        b.save(f)
        with self.assertRaises(ValueError):
            sar.run(f, {})
        self.assertEqual(len(sar.run(f, {}, sheet="Sheet")[0]["Measurements"]), 1)
        b.active["C2"] = "=1+1"
        b.save(f)
        with self.assertRaises(ValueError):
            sar.run(f, {}, sheet="Sheet")

    def test_exports(self):
        d = self.data("=1+1,CCC,2,</script><script>bad()</script>", header="id,smiles,IC50_nM,source")
        p = self.p / "table.csv"
        reports.export(self.p, *sar.run(p, {}))
        self.assertEqual(json.loads((self.p / "analysis.json").read_text(encoding="utf-8")), d)
        self.assertNotIn("<script>bad()", (self.p / "explorer.html").read_text(encoding="utf-8"))
        b = openpyxl.load_workbook(self.p / "sar.xlsx")
        self.assertEqual(b["Structures"]["A2"].data_type, "s")
        self.assertEqual(len(b["Structures"]._images), 1)
        self.assertTrue(reports.Document(self.p / "report.docx").paragraphs)
        b.close()

    def test_panel_reversal(self):
        d = self.data(
            "a,Fc1ccccc1,10,X\nb,Oc1ccccc1,100,X\na,Fc1ccccc1,50,Y\nb,Oc1ccccc1,25,Y",
            header="id,smiles,Ki_nM,target",
        )
        self.assertEqual(len(d["Reversals"]), 1)
        self.assertIn("A1 X", d["Reversals"][0]["score_down"])
        self.assertIn("A2 Y", d["Reversals"][0]["score_up"])
        self.assertTrue(any("records 2, 3" in t for _, t in reports.narrative(d)))

    def test_cli(self):
        target = self.p / "new"
        args = [
            sys.executable,
            "-B",
            str(ROOT / "scripts/sar.py"),
            str(self.assets / "example.csv"),
            "--config",
            str(self.assets / "hypothesis.json"),
            "--out",
            str(target),
        ]
        subprocess.run(args, check=True)
        self.assertEqual(len(list(target.iterdir())), 5)
        self.assertNotIn(str(self.p), (target / "analysis.json").read_text(encoding="utf8"))
        self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)
