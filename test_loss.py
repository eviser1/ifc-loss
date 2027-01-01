import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ifcopenshell
import ifc_loss as qa


class Checks(unittest.TestCase):
    def setUp(self):
        self.old = ifcopenshell.open("examples/before.ifc")
        self.new = ifcopenshell.open("examples/after.ifc")
        self.keys = ["Pset_WallCommon.FireRating"]

    def test_loss(self):
        rows = qa.compare(self.old, self.new, self.keys)["rows"]
        self.assertEqual([r["finding"] for r in rows], ["changed", "lost", "lost"])

    def test_duplicate(self):
        self.new.create_entity("IfcWall", GlobalId=self.new[1].GlobalId)
        rows = qa.compare(self.old, self.new, [])["rows"]
        self.assertEqual([r["finding"] for r in rows], ["duplicate"])

    def test_persistent(self):
        self.assertEqual(
            qa.compare(self.new, self.new, [])["rows"][0]["finding"], "persistent"
        )

    def test_unknown(self):
        with patch.object(qa, "get_pset", return_value={"FireRating": [1]}):
            self.assertEqual(
                qa.compare(self.old, self.old, self.keys)["rows"][0]["level"], "unknown"
            )

    def test_zero(self):
        self.old[4].NominalValue = self.old.create_entity("IfcInteger", 0)
        self.assertEqual(qa.read_value(self.old[1], self.keys[0]), "0")

    def test_changed_guid(self):
        self.new[1].GlobalId = "0" * 22
        findings = {r["finding"] for r in qa.compare(self.old, self.new, [])["rows"]}
        self.assertEqual(findings, {"added", "removed", "missing on addition"})

    def test_escape(self):
        self.new[1].Name = "<script>"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "reports"
            qa.report(qa.compare(self.old, self.new, []), folder)
            self.assertIn("&lt;script&gt;", (folder / "report.html").read_text())
            self.assertTrue(qa.safe_cell(" =1").startswith("'"))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "result"
            cmd = [
                "ifc-loss",
                "examples/before.ifc",
                "examples/after.ifc",
                "--require",
                self.keys[0],
                "--out",
                str(folder),
            ]
            self.assertEqual(subprocess.call(cmd), 1)
            self.assertEqual(
                len(json.loads((folder / "report.json").read_text())["rows"]), 3
            )
            self.assertTrue((folder / "report.csv").exists())
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)

    def test_pass(self):
        self.assertEqual(qa.compare(self.old, self.old, self.keys)["status"], "PASS")

    def test_warn(self):
        result = qa.compare(self.new, self.new, [], {"IfcDoor": ["Material"]})
        self.assertEqual(result["status"], "WARN")

    def test_rules(self):
        rules = json.loads(Path("examples/rules.json").read_text())
        result = qa.compare(self.old, self.new, [], rules)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["summary"]["changed"], 1)
        self.assertEqual(len(result["rows"]), 3)

    def test_waiver(self):
        items = json.loads(Path("examples/exceptions.json").read_text())
        result = qa.compare(self.new, self.new, [], exceptions=items)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["rows"][0]["reason"], items[0]["reason"])
        self.assertEqual(
            qa.compare(self.old, self.new, [], exceptions=items)["status"], "FAIL"
        )
        self.assertEqual(
            qa.compare(self.old, self.old, [], exceptions=items)["status"], "WARN"
        )
        items[0]["reason"] = " "
        with self.assertRaises(ValueError):
            qa.compare(self.new, self.new, [], exceptions=items)
