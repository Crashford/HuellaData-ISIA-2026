import csv
import shutil
import tempfile
import unittest
from pathlib import Path
from tools.check_specs import ROOT, check, impact

class SpecTests(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(check(), [])
    def test_impact_rn01(self):
        data = impact("RN-01")
        self.assertEqual(data["requisitos"], ["RF-01", "RF-07"])
        self.assertEqual(data["contextos"], ["BC-01", "BC-03", "BC-05"])
    def test_unknown_rule(self):
        with self.assertRaises(ValueError): impact("RN-99")
    def test_orphan_requirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "specs"; shutil.copytree(ROOT, root)
            with (root / "rtm.csv").open("a", encoding="utf-8", newline="") as f:
                csv.writer(f).writerow(["RF-99", "BC-01", "RN-01", "features/funcionales.feature", "@RF-99", "ESPECIFICADO"])
            self.assertIn("Requisito huérfano RTM: RF-99", check(root))
    def test_missing_scenario(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "specs"; shutil.copytree(ROOT, root)
            f = root / "features/funcionales.feature"
            f.write_text(f.read_text(encoding="utf-8").replace("@RF-04", "@RF-98"), encoding="utf-8")
            self.assertIn("Escenario faltante: RF-04", check(root))
    def test_mismatched_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "specs"; shutil.copytree(ROOT, root)
            f = root / "rtm.csv"
            with f.open(encoding="utf-8", newline="") as h: rows = list(csv.reader(h))
            rows[1][1] = "BC-02"
            with f.open("w", encoding="utf-8", newline="") as h: csv.writer(h).writerows(rows)
            self.assertIn("RTM difiere de SDD: RF-01", check(root))
