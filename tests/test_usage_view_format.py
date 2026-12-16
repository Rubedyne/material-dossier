# SPDX-License-Identifier: Apache-2.0
"""Usage view formats 1 and 2 (SPEC 6.1) and the draft-9 usage rules."""
import copy
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_dossier as cd  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "md-acceptance" / "inputs"
V = cd.load_vocab(ROOT / "vocab")
SCHEMA = json.loads((ROOT / "schema" / "dossier.schema.json").read_text())


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def errors_of(doc):
    return cd.check(copy.deepcopy(doc), V, SCHEMA, None)[0].errors


@pytest.mark.parametrize("name, strict", [
    ("t3b-strict.json", ["usage.max"]),
    ("t3b-ph-strict-max.json", ["ph_window.max"]),
    ("t3b-ph-strict-min.json", ["ph_window.min"]),
    ("t3b-temperature-strict.json", ["temperature.max"]),
])
def test_format_1_does_not_represent_a_strict_bound(name, strict):
    view, missing = cd.usage_view(load(name), V, 1)
    assert view == {}
    assert len(missing) == 1 and missing[0].startswith("not_representable")
    assert all(s in missing[0] for s in strict)
    # format 2 of the same dossier is complete and carries the flag
    view2, missing2 = cd.usage_view(load(name), V, 2)
    assert missing2 == [] and view2


def test_format_1_is_the_draft_8_shape_in_percent_without_flags():
    view, missing = cd.usage_view(load("t1-gkg-range-and-typical.json"), V, 1)
    assert missing == []
    assert view["usage"] == {"min": Decimal("0.2"), "max": Decimal("0.5"), "typical": Decimal("0.3")}
    assert view["ph_window"] == {"min": 3, "max": 12} and view["temperature"] == {"max": 80}


def test_non_strict_bounds_give_the_same_values_in_both_formats():
    f1, _ = cd.usage_view(load("t3b-nonstrict.json"), V, 1)
    f2, _ = cd.usage_view(load("t3b-nonstrict.json"), V, 2)
    for part in ("usage", "ph_window", "temperature"):
        assert {k: v for k, v in f2[part].items() if not k.endswith("_exclusive")} == f1[part]


def test_an_unknown_format_is_refused():
    with pytest.raises(ValueError):
        cd.usage_view(load("t1-gkg-range-and-typical.json"), V, 3)


def test_the_view_json_has_no_float_error_and_no_exponent():
    view, _ = cd.usage_view(load("t1-gkg-range-and-typical.json"), V)
    text = cd.view_json(view)
    assert '"typical": 0.3' in text and '"min": 0.2' in text and "00000" not in text
    assert "e-" not in text.lower()


def test_the_view_json_keeps_text_that_looks_like_a_marker():
    view = {"usage": {"max": Decimal("3.10"), "typical": Decimal("-0.5")},
            "guidance": ["@@5@@", "x@@1.2@@y", '"@@7@@"'], "checklist": ["0123456789abcdef:4"]}
    back = json.loads(cd.view_json(view))
    assert back["guidance"] == ["@@5@@", "x@@1.2@@y", '"@@7@@"'] and back["checklist"] == ["0123456789abcdef:4"]
    assert back["usage"] == {"max": 3.1, "typical": -0.5} and '"max": 3.10' in cd.view_json(view)


def test_the_cli_prints_format_2_and_format_1(tmp_path):
    path = FIX / "t3b-strict.json"
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "tools" / "check_dossier.py"), "--usage-view", *a, str(path)],
                                    capture_output=True, text=True)
    r2, r1 = run(), run("--view-format", "1")
    assert json.loads(r2.stdout)["usage_view"]["usage"]["max_exclusive"] is True
    out1 = json.loads(r1.stdout)
    assert out1["usage_view"] == {} and out1["missing"][0].startswith("not_representable")


def test_other_units_are_converted_by_the_vocabulary_factor():
    doc = load("t1-gkg-range-and-typical.json")
    for p in doc["properties"]:
        if p["id"] == "use-level":
            p["unit"], p["value"] = "[ppm]", {"range": {"min": 2000, "max": 5000}}
        if p["id"] == "use-typical":
            p["unit"], p["value"] = "mg/kg", {"exact": 3000}
    view, missing = cd.usage_view(doc, V)
    assert missing == [] and view["usage"]["min"] == Decimal("0.2") and view["usage"]["typical"] == Decimal("0.3")


def test_a_typical_on_an_inclusive_or_inner_bound_is_valid_and_on_the_strict_bound_an_error():
    ok = load("t3a-nonstrict-typical-equal.json")
    bad = load("t3a-strict-typical-equal.json")
    assert errors_of(ok) == []
    assert any("usage.typical_on_strict_limit" in e for e in errors_of(bad))
    above = copy.deepcopy(bad)
    next(p for p in above["properties"] if p["id"] == "use-typical")["value"] = {"exact": 3.5}
    assert any("usage.typical_outside_range" in e for e in errors_of(above))


def test_two_general_use_levels_are_an_identified_error_in_both_orders():
    doc = load("t1-gkg-range-and-typical.json")
    first = next(p for p in doc["properties"] if p["id"] == "use-level")
    second = copy.deepcopy(first)
    second["id"] = "use-level-2"
    second["value"] = {"range": {"min": 1, "max": 9}}
    views = []
    for order in ((first, second), (second, first)):
        d = copy.deepcopy(doc)
        rest = [p for p in d["properties"] if p["id"] != "use-level"]
        d["properties"] = list(order) + rest
        assert any("usage.duplicate_general_level" in e for e in errors_of(d))
        views.append(cd.usage_view(d, V))
    assert views[0] == views[1] and "usage" not in views[0][0]


def test_a_scoped_second_level_is_not_a_duplicate():
    doc = load("t1-gkg-range-and-typical.json")
    extra = copy.deepcopy(next(p for p in doc["properties"] if p["id"] == "use-level"))
    extra.update(id="use-level-rinse", scope={"product_type": ["rinse_off"]})
    doc["properties"].append(extra)
    assert errors_of(doc) == []


def test_check_info_keeps_decimal_and_offers_the_exact_json_text():
    info = cd.check(load("t1-gkg-range-and-typical.json"), V, SCHEMA, None)[1]
    assert info["usage_view"]["usage"]["typical"] == Decimal("0.3")
    assert json.loads(info["usage_view_json"])["usage"]["typical"] == 0.3
    assert '"typical": 0.3' in info["usage_view_json"]


def test_an_unconvertible_typical_unit_is_reported_not_dropped():
    doc = load("t1-gkg-range-and-typical.json")
    next(p for p in doc["properties"] if p["id"] == "use-typical")["unit"] = "bogus"
    view, missing = cd.usage_view(doc, V)
    assert "typical" not in view["usage"]
    assert any(m.startswith("use.level_typical:") for m in missing)
