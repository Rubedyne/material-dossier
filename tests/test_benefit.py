# SPDX-License-Identifier: Apache-2.0
"""profile.benefit: a declared benefit coded by endpoint."""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_dossier as cd  # noqa: E402

V = cd.load_vocab(ROOT / "vocab")
SCHEMA = json.loads((ROOT / "schema" / "dossier.schema.json").read_text())


def test_valid_benefit_passes():
    d = json.loads((ROOT / "examples" / "01-humectant-active.json").read_text())
    d = copy.deepcopy(d)
    d["properties"].append({"id": "ben-hyd", "as_of": "2026-11-01", "key": "profile.benefit",
                            "basis": "declared", "subject": {"kind": "neat"}, "value": {"nominal": "hydration"}})
    R, _ = cd.check(d, V, SCHEMA, ROOT / "examples" / "sources")
    assert not R.errors, R.errors


def _brochure_doc():
    d = copy.deepcopy(json.loads((ROOT / "examples" / "01-humectant-active.json").read_text()))
    d["conformance_level"] = "L2"
    p = next(p for p in d["properties"] if p["id"] == "eff-hydration")
    p["subject"] = {"kind": "not_reported", "material_conc": "not_reported"}
    p["comparison"] = {"vs": "not_reported"}
    p["statistics"] = {"significant": "not_reported"}
    return d, p


def test_brochure_result_passes():
    d, _ = _brochure_doc()
    R, info = cd.check(d, V, SCHEMA, ROOT / "examples" / "sources")
    assert not R.errors, R.errors
    assert info["computed_level"] == "L2"


def test_not_reported_result_blocks_l3():
    d, _ = _brochure_doc()
    _, why = cd.conformance(d, V, [])
    assert "a result does not report its tested system, concentration or comparator" in why["L3"]


def test_each_not_reported_member_alone_blocks_l3():
    reason = "a result does not report its tested system, concentration or comparator"
    d, p = _brochure_doc()
    p["subject"] = {"kind": "formulation", "formulation": "f-test"}
    p["comparison"] = {"vs": "not_reported"}
    assert reason in cd.conformance(d, V, [])[1]["L3"]
    d, p = _brochure_doc()
    p["subject"] = {"kind": "neat", "material_conc": "not_reported"}
    p["comparison"] = {"vs": "placebo", "ref": "f-placebo"}
    assert reason in cd.conformance(d, V, [])[1]["L3"]


def test_complete_efficacy_result_does_not_block_l3_on_this_reason():
    d = json.loads((ROOT / "examples" / "01-humectant-active.json").read_text())
    assert "a result does not report its tested system, concentration or comparator" not in cd.conformance(d, V, [])[1]["L3"]
