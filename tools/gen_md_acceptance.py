"""Generates tests/fixtures/md-acceptance/ and md-acceptance.sha256 from examples/.

Usage: python tools/gen_md_acceptance.py <repo root>. Copy both outputs byte for byte to any
implementation that runs the same cases."""
import copy, hashlib, json, shutil, sys
from pathlib import Path
R = Path(sys.argv[1])            # root of a material-dossier checkout
OUT = R / "tests/fixtures/md-acceptance"
IN = OUT / "inputs"
if OUT.exists(): shutil.rmtree(OUT)
IN.mkdir(parents=True)
E5 = json.loads((R / "examples/05-minimal-l1-curated.json").read_text())
E1 = json.loads((R / "examples/01-humectant-active.json").read_text())

def prop(d, pid): return next(p for p in d["properties"] if p["id"] == pid)
def put(name, doc):
    (IN / name).write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"inputs/{name}"
def clone(): return copy.deepcopy(E5)
def set_value(p, value, unit="%"):
    p["value"] = value
    if unit is None: p.pop("unit", None)
    else: p["unit"] = unit

BASE_REST = {
    "phase": ["B", "E"],
    "ph_window": {"min": 3, "max": 12, "min_exclusive": False, "max_exclusive": False},
    "temperature": {"max": 80, "max_exclusive": False},
    "guidance": ["Melt into the oil phase at 70-75 °C; add the oil phase to the water phase under high shear."],
    "checklist": ["Is a fatty alcohol co-stabilizer present alongside it?"],
}
def view(usage, **over):
    v = {"usage": usage}
    v.update(copy.deepcopy(BASE_REST)); v.update(over)
    return v
def U(min=None, max=None, typical=None, min_x=False, max_x=False):
    u = {}
    if min is not None: u.update(min=min, min_exclusive=min_x)
    if max is not None: u.update(max=max, max_exclusive=max_x)
    if typical is not None: u["typical"] = typical
    return u

cases = []
def case(**kw): cases.append(kw)

# ---- 1 / 2 / 13
d = clone(); set_value(prop(d, "use-level"), {"range": {"min": 2, "max": 5}}, "g/kg")
set_value(prop(d, "use-typical"), {"exact": 3}, "g/kg")
f1 = put("t1-gkg-range-and-typical.json", d)
case(id="1-gkg-range-and-typical", test="1", layer="reference checker, implementations", kind="view", input=f1,
     note="2-5 g/kg, typical 3 g/kg: 0.2-0.5 %, typical 0.3 %, exact decimal arithmetic (3 * 0.1 in float is 0.30000000000000004).",
     expect={"validation_errors": [], "usage_view_format2": view(U("0.2", "0.5", "0.3"))})
d = clone(); set_value(prop(d, "use-level"), {"range": {"min": 2, "max": 5}}, "g/kg")
set_value(prop(d, "use-typical"), {"exact": 0.3}, "%")
f2 = put("t2-gkg-range-typical-percent.json", d)
case(id="2-gkg-range-typical-in-percent", test="2", layer="reference checker, implementations", kind="view", input=f2,
     note="2-5 g/kg with typical 0.3 %: identical to case 1.",
     expect={"validation_errors": [], "usage_view_format2": view(U("0.2", "0.5", "0.3"))})
case(id="13-body-unchanged-after-view", test="13", layer="reference checker, implementations", kind="body_unchanged", input=f1,
     note="SPEC 7.3 no conversion: computing the view must not touch the body; unit and value stay as given.",
     expect={"body_unchanged": True,
             "kept": [{"id": "use-level", "unit": "g/kg", "value": {"range": {"min": 2, "max": 5}}},
                      {"id": "use-typical", "unit": "g/kg", "value": {"exact": 3}}]})

# ---- 3a
def limit(op, v): return {"limit": {"op": op, "value": v}}
d = clone(); set_value(prop(d, "use-level"), limit("<", 3)); set_value(prop(d, "use-typical"), {"exact": 3})
case(id="3a-strict-limit-typical-equal", test="3a", layer="reference checker", kind="validation",
     input=put("t3a-strict-typical-equal.json", d),
     note="use.level < 3 % with typical 3 %: the typical value sits on an excluded bound; must be an error.",
     expect={"validation_errors_include": ["usage.typical_on_strict_limit"]})
d = clone(); set_value(prop(d, "use-level"), limit("<=", 3)); set_value(prop(d, "use-typical"), {"exact": 3})
case(id="3a-nonstrict-limit-typical-equal", test="3a", layer="reference checker", kind="validation",
     input=put("t3a-nonstrict-typical-equal.json", d),
     note="use.level <= 3 % with typical 3 %: valid.", expect={"validation_errors": []})
d = clone(); set_value(prop(d, "use-level"), limit("<", 3)); set_value(prop(d, "use-typical"), {"exact": 2.9})
case(id="3a-strict-limit-typical-below", test="3a", layer="reference checker", kind="validation",
     input=put("t3a-strict-typical-below.json", d),
     note="Guard against over-rejection: < 3 % with typical 2.9 % is valid.", expect={"validation_errors": []})

# ---- 3b
d = clone(); set_value(prop(d, "use-level"), limit("<=", 3)); set_value(prop(d, "use-typical"), {"exact": 3})
case(id="3b-nonstrict-view", test="3b", layer="reference checker, implementations", kind="view",
     input=put("t3b-nonstrict.json", d),
     note="<= 3 %: max 3, not exclusive (same in both formats; format 1 simply has no *_exclusive keys).",
     expect={"validation_errors": [], "usage_view_format2": view(U(None, "3", "3"))})
d = clone(); set_value(prop(d, "use-level"), limit("<", 3)); d["properties"].remove(prop(d, "use-typical"))
case(id="3b-strict-view", test="3b", layer="reference checker, implementations", kind="view",
     input=put("t3b-strict.json", d),
     note="< 3 %: format 2 carries max 3 with max_exclusive true; format 1 cannot represent it and gives a withheld not_representable line (D1/D2), never a rounded value. (No typical value: with one the dossier is invalid, see 3a.)",
     expect={"validation_errors": [], "usage_view_format2": view(U(None, "3", None, max_x=True)),
             "usage_view_format1": {"withheld": {"reason": "not_representable"}}})
d = clone(); set_value(prop(d, "use-ph"), limit("<", 12), "[pH]")
case(id="3b-ph-strict-max-view", test="3a/3b (strict pH)", layer="reference checker, implementations", kind="view",
     input=put("t3b-ph-strict-max.json", d), note="pH window < 12: max 12, max_exclusive true.",
     expect={"validation_errors": [], "usage_view_format2": view(U("2", "5", "3"), ph_window={"max": 12, "max_exclusive": True}),
             "usage_view_format1": {"withheld": {"reason": "not_representable"}}})
d = clone(); set_value(prop(d, "use-ph"), limit(">", 3), "[pH]")
case(id="3b-ph-strict-min-view", test="3a/3b (strict pH)", layer="reference checker, implementations", kind="view",
     input=put("t3b-ph-strict-min.json", d), note="pH window > 3: min 3, min_exclusive true.",
     expect={"validation_errors": [], "usage_view_format2": view(U("2", "5", "3"), ph_window={"min": 3, "min_exclusive": True}),
             "usage_view_format1": {"withheld": {"reason": "not_representable"}}})
d = clone(); set_value(prop(d, "use-temp"), limit("<", 80), "Cel")
case(id="3b-temperature-strict-view", test="3a/3b (strict temperature)", layer="reference checker, implementations", kind="view",
     input=put("t3b-temperature-strict.json", d), note="process temperature < 80 Cel: max 80, max_exclusive true.",
     expect={"validation_errors": [], "usage_view_format2": view(U("2", "5", "3"), temperature={"max": 80, "max_exclusive": True}),
             "usage_view_format1": {"withheld": {"reason": "not_representable"}}})
# the plain-example values are normalised below (2/5/3 are percent already)
for c in cases:
    f2v = c["expect"].get("usage_view_format2")
    if f2v and c["id"] in ("3b-ph-strict-max-view", "3b-ph-strict-min-view", "3b-temperature-strict-view"):
        f2v["usage"] = U("2", "5", "3")

# ---- 4: duplicates, both orders
def dup(name, key, orig_id, new_value, unit, err, desc):
    for tag, before in (("a-new-first", True), ("b-new-last", False)):
        d = clone()
        o = prop(d, orig_id); n = copy.deepcopy(o); n["id"] = orig_id + "-2"; set_value(n, new_value, unit)
        i = d["properties"].index(o)
        d["properties"].insert(i if before else i + 1, n)
        yield tag, put(f"t4-{name}-{tag}.json", d)
for name, orig, nv, unit, err, desc in (
        ("typical", "use-typical", {"exact": 4}, "%", "usage.duplicate_general_typical", "a second general use.level_typical (4 %) next to 3 %"),
        ("ph-window", "use-ph", {"range": {"min": 4, "max": 9}}, "[pH]", "usage.duplicate_general_ph_window", "a second general use.ph_window (4-9) next to 3-12"),
        ("temperature-max", "use-temp", limit("<=", 70), "Cel", "usage.duplicate_general_temperature_max", "a second general use.process_temperature_max (<= 70) next to <= 80")):
    files = dict(dup(name, None, orig, nv, unit, err, desc))
    case(id=f"4-duplicate-{name}", test="4", layer="reference checker", kind="duplicate_pair", inputs=files,
         note=f"{desc}, listed once before and once after the original. Same error in both orders, and the view must not depend on the order (no arbitrary pick). More than one use.phase stays valid (example 05 has two).",
         expect={"validation_errors_include_in_both": [err], "view_independent_of_order": True})
case(id="4-multiple-phases-stay-valid", test="4 (guard)", layer="reference checker, implementations", kind="view",
     input="inputs/t4-phases-example05.json", note="Example 05 itself: two use.phase values are valid and give phase [B, E].",
     expect={"validation_errors": [], "usage_view_format2": view(U("2", "5", "3"))})
put("t4-phases-example05.json", E5)

# ---- 5
T5 = OUT / "t5"; (T5 / "pair").mkdir(parents=True); (T5 / "modified").mkdir()
for n in ("01-humectant-active.json", "01-humectant-active.restricted.json"):
    shutil.copyfile(R / "examples" / n, T5 / "pair" / n)
idx = json.loads((R / "examples/index.json").read_text())
idx["dossiers"] = [x for x in idx["dossiers"] if x["dossier_id"] == E1["dossier_id"]]
(T5 / "pair/index.json").write_text(json.dumps(idx, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
m = copy.deepcopy(E1); prop(m, "use-typical")["value"] = {"exact": 3.5}   # same dossier_id, version, representation
(T5 / "modified/01-humectant-active.json").write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
case(id="5-public-restricted-pair-and-modified-copy", test="5", layer="reference checker, implementations (an implementation that accepts only the public representation checks the public side and the modified copy)", kind="index_pair",
     pair_dir="t5/pair", public_file="01-humectant-active.json", modified_public="t5/modified/01-humectant-active.json",
     note="Same dossier_id and version, representation public and restricted: the pair is acceptable. A public copy with changed content under the same (dossier_id, version, representation) is rejected (SPEC 8.2 rule 7). The conflict key is the triple.",
     expect={"pair_errors": [], "modified_errors_include_any": ["hash does not match"]})

# ---- 6-8 data only (recipe-aware evaluation)
rec = lambda pt, dose: {"product_type": pt, "dose_percent": dose}
f01 = put("t6-8-example01.json", E1)
c8 = copy.deepcopy(E1)
n = copy.deepcopy(prop(c8, "use-level-rinse")); n["id"] = "use-level-rinse-2"; set_value(n, {"range": {"min": 1, "max": 4}}, "%")
c8["properties"].append(n)
f8 = put("t8-conflicting-specific.json", c8)
for cid, t, inp, ctx, out in (
    ("6-rinse-off-within-specific", "6", f01, rec("rinse_off", "6"), {"verdict": "within", "rule": "use-level-rinse", "range_percent": ["2", "8"]}),
    ("7-leave-on-outside-general", "7", f01, rec("leave_on", "6"), {"verdict": "outside", "rule": "use-level", "range_percent": ["1", "5"]}),
    ("8a-unknown-product-type", "8", f01, rec(None, "6"), {"verdict": "undecidable", "reason": "unknown_product_type", "alternatives": ["use-level", "use-level-rinse"]}),
    ("8b-conflicting-specific-rules", "8", f8, rec("rinse_off", "6"), {"verdict": "undecidable", "reason": "conflicting_specific_recommendations", "alternatives": ["use-level-rinse", "use-level-rinse-2"]})):
    case(id=cid, test=t, layer="recipe-aware evaluator (not part of the reference)", kind="data_only", input=inp, recipe_context=ctx, expected_outcome=out,
         note="Data only, no test yet. 6/7: example 01 has general 1-5 % and rinse_off 2-8 %. 8b adds a second, conflicting rinse_off rule 1-4 %.")
case(id="x-scoped-only-level", test="(extra)", layer="not in the acceptance table", kind="data_only",
     input=put("x-scoped-only-level.json", (lambda d: (prop(d, "use-level").update(scope={"product_type": ["rinse_off"]}), d)[1])(clone())),
     expected_outcome={"current": "usage view incomplete: no general recommended use.level with an upper bound",
                       "wanted": "the scoped data stays searchable; the general automatic check is switched off"},
     note="Data only: the wanted behaviour is an open design question.")

doc = {"format": 1,
       "base": {"material_dossier": "v1.0.0-draft.9"},
       "decimal_comparison": "Every number in a view is compared exactly: Decimal(repr(actual)) == Decimal(expected_string). Float tolerance is not used, so 3 * 0.1 = 0.30000000000000004 fails the 0.3 expectation. Booleans compare as booleans.",
       "view_normalisation": "A missing *_exclusive flag means false (D2); the harness fills it in on the actual view for every bound that is present, expected views are written out in full.",
       "scope_notes": "Case 4 also covers duplicate general ph_window and process_temperature_max, as the fix requires an error for all three. Strict pH and temperature bounds are covered as view cases (3b) only: they have no typical value that could conflict, so 3a has no validation case for them.",
       "error_ids": "Expected validation error ids are matched as a substring of an error message. The ids are those of the draft-9 reference checker; an implementation may use other wording around them, but a consumer that adopts these fixtures matches on the id.",
       "cases": cases}
(OUT / "cases.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(cases), "cases")

sums = sorted(
    (str(p.relative_to(OUT.parent)), hashlib.sha256(p.read_bytes()).hexdigest())
    for p in OUT.rglob("*") if p.is_file())
(OUT.parent / "md-acceptance.sha256").write_text(
    "".join(f"{h}  {name}\n" for name, h in sums), encoding="utf-8")
