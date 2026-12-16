# SPDX-License-Identifier: Apache-2.0
"""MD-01 baseline: the known usage-view bugs as shared fixtures (tests/fixtures/md-acceptance/).

The same fixture files and cases.json are run by the reference checker here and, byte for byte, by
implementations that adopt them (tools/gen_md_acceptance.py regenerates both). A case whose expected result the
draft.8 reference does not meet is `xfail(strict=True)`: MD-02 must make it pass, and strict
makes the suite fail until the marker is removed."""
import copy
import hashlib
import json
import shutil
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_dossier as cd  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "md-acceptance"
CASES = json.loads((FIX / "cases.json").read_text(encoding="utf-8"))["cases"]
BY_KIND = {}
for _c in CASES:
    BY_KIND.setdefault(_c["kind"], []).append(_c)

V = cd.load_vocab(ROOT / "vocab")
SCHEMA = json.loads((ROOT / "schema" / "dossier.schema.json").read_text())
INDEX_SCHEMA = json.loads((ROOT / "schema" / "index.schema.json").read_text())

# case id -> reason; every entry is a bug the draft.8 reference reproduces today (checked with --runxfail)
XFAIL_VIEW = {
    "1-gkg-range-and-typical": "g/kg is copied as if it were %: min 2, max 5, typical 3 instead of 0.2/0.5/0.3 (SPEC 4.3)",
    "2-gkg-range-typical-in-percent": "g/kg range is copied raw, so the typical 0.3 % is not converted into the same scale",
    "3b-strict-view": "the projection drops the strictness of '< 3 %' (no max_exclusive)",
    "3b-ph-strict-max-view": "the projection drops the strictness of pH '< 12' (no max_exclusive)",
    "3b-ph-strict-min-view": "the projection drops the strictness of pH '> 3' (no min_exclusive)",
    "3b-temperature-strict-view": "the projection drops the strictness of temperature '< 80' (no max_exclusive)",
}
XFAIL_VALIDATION = {
    "2-gkg-range-typical-in-percent": "typical 0.3 % is rejected as outside the unconverted range 2-5",
    "3a-strict-limit-typical-equal": "a typical value equal to a strict '<' bound is accepted",
}
XFAIL_DUPLICATES = {
    "4-duplicate-typical": "a second general use.level_typical gives no error and the first one wins",
    "4-duplicate-ph-window": "a second general use.ph_window gives no error and the first one wins",
    "4-duplicate-temperature-max": "a second general use.process_temperature_max gives no error and the first one wins",
}


def marked(cases, xfail):
    return [pytest.param(c, id=c["id"], marks=[pytest.mark.xfail(strict=True, reason="MD-01 baseline: " + xfail[c["id"]])]
                         if c["id"] in xfail else []) for c in cases]


def load(rel):
    return json.loads((FIX / rel).read_text(encoding="utf-8"))


def errors_of(doc):
    R, _ = cd.check(copy.deepcopy(doc), V, SCHEMA, None)
    return R.errors


def number(x):
    return x if isinstance(x, Decimal) else Decimal(repr(x))


def normalised(view):
    """The view with every missing *_exclusive flag filled in as false (D2)."""
    out = copy.deepcopy(view)
    for part, bounds in (("usage", ("min", "max")), ("ph_window", ("min", "max")), ("temperature", ("max",))):
        for b in bounds:
            if b in out.get(part, {}):
                out[part].setdefault(b + "_exclusive", False)
    return out


def same(actual, expected, where="view"):
    """Exact comparison: numbers as Decimal(repr(actual)) == Decimal(expected); no float tolerance."""
    if isinstance(expected, bool) or isinstance(actual, bool):
        assert actual is expected, f"{where}: {actual!r} != {expected!r}"
    elif isinstance(expected, dict):
        assert isinstance(actual, dict) and sorted(actual) == sorted(expected), f"{where}: keys {sorted(actual)} != {sorted(expected)}"
        for k in expected:
            same(actual[k], expected[k], f"{where}.{k}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), f"{where}: {actual!r} != {expected!r}"
        for i, (a, e) in enumerate(zip(actual, expected)):
            same(a, e, f"{where}[{i}]")
    elif isinstance(expected, (int, float, str)) and isinstance(actual, (int, float, Decimal)):
        assert number(actual) == Decimal(str(expected)), f"{where}: {actual!r} != {expected!r}"
    else:
        assert actual == expected, f"{where}: {actual!r} != {expected!r}"


def test_the_fixture_files_are_byte_identical_to_the_checked_in_list():
    """tests/fixtures/md-acceptance.sha256 lists every fixture file; drift fails here."""
    sums = FIX.parent / "md-acceptance.sha256"
    listed = dict(reversed(line.split("  ", 1)) for line in sums.read_text().splitlines())
    found = {str(p.relative_to(FIX.parent)): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(FIX.rglob("*")) if p.is_file()}
    assert found == listed


@pytest.mark.parametrize("case", marked(BY_KIND["view"], XFAIL_VIEW))
def test_usage_view_format2(case):
    view, missing = cd.usage_view(load(case["input"]), V)
    assert missing == []
    same(normalised(view), case["expect"]["usage_view_format2"])


@pytest.mark.parametrize("case", marked(BY_KIND["view"] + BY_KIND["validation"], XFAIL_VALIDATION))
def test_validation_errors(case):
    errors = errors_of(load(case["input"]))
    want = case["expect"]
    if "validation_errors" in want:
        assert errors == want["validation_errors"]
    else:
        for eid in want["validation_errors_include"]:
            assert any(eid in e for e in errors), f"no error with id {eid}: {errors}"


@pytest.mark.parametrize("case", marked(BY_KIND["duplicate_pair"], XFAIL_DUPLICATES))
def test_duplicates_give_the_same_error_in_both_orders_and_no_arbitrary_view(case):
    (tag_a, file_a), (tag_b, file_b) = sorted(case["inputs"].items())
    a, b = load(file_a), load(file_b)
    for doc in (a, b):
        errors = errors_of(doc)
        for eid in case["expect"]["validation_errors_include_in_both"]:
            assert any(eid in e for e in errors), f"no error with id {eid}: {errors}"
    assert cd.usage_view(a, V) == cd.usage_view(b, V), "the view depends on the order of the duplicates"


@pytest.mark.parametrize("case", BY_KIND["body_unchanged"], ids=lambda c: c["id"])
def test_body_is_not_converted_by_the_view(case):
    doc = load(case["input"])
    before = copy.deepcopy(doc)
    cd.usage_view(doc, V)
    cd.check(doc, V, SCHEMA, None)
    assert doc == before
    for kept in case["expect"]["kept"]:
        p = next(p for p in doc["properties"] if p["id"] == kept["id"])
        assert (p["unit"], p["value"]) == (kept["unit"], kept["value"])


def _pair(tmp_path, case):
    d = tmp_path / "pair"
    shutil.copytree(FIX / case["pair_dir"], d)
    return d


@pytest.mark.parametrize("case", BY_KIND["index_pair"], ids=lambda c: c["id"])
def test_public_and_restricted_of_the_same_version_are_accepted(tmp_path, case):
    d = _pair(tmp_path, case)
    pub, res = (json.loads((d / n).read_text()) for n in (case["public_file"], "01-humectant-active.restricted.json"))
    assert (pub["dossier_id"], pub["version"]) == (res["dossier_id"], res["version"])
    assert (pub["representation"], res["representation"]) == ("public", "restricted")
    R = cd.check_index(d / "index.json", INDEX_SCHEMA)
    assert R.errors == case["expect"]["pair_errors"] and R.warnings == []


@pytest.mark.parametrize("case", BY_KIND["index_pair"], ids=lambda c: c["id"])
def test_a_modified_copy_of_the_same_version_and_representation_is_rejected(tmp_path, case):
    d = _pair(tmp_path, case)
    shutil.copyfile(FIX / case["modified_public"], d / case["public_file"])
    R = cd.check_index(d / "index.json", INDEX_SCHEMA)
    assert any(frag in e for e in R.errors for frag in case["expect"]["modified_errors_include_any"]), R.errors


def test_data_only_cases_are_well_formed():
    for c in BY_KIND["data_only"]:
        assert (FIX / c["input"]).is_file() and json.loads((FIX / c["input"]).read_text())
        assert "expected_outcome" in c
        if c["test"] in ("6", "7", "8"):
            assert c["layer"] == "evaluator (MD-04d)" and "recipe_context" in c
