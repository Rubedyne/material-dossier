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
