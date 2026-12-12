# SPDX-License-Identifier: Apache-2.0
"""SPEC 7.3 rules 1 to 4 on single quotes: normalisation and hyphenation, how numbers are read (sign, decimal mark,
thousands, the plausible range, the page's decimal mark), unit spellings and limit wordings."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_dossier as cd  # noqa: E402

V = cd.load_vocab(ROOT / "vocab")


# ---- rule 1 ----

@pytest.mark.parametrize("quote, page", [
    ("anti-aging", "for anti-\naging care"),
    ("antiaging", "for anti-\naging care"),
    ("1 - 20 %", "use 1 -\n20 %"),
    ("Does it contain heavy metals? -", "Does it contain heavy metals? -\nDoes it contain"),
    ("pH 5–7", "pH 5−7"),
    ("“natural” origin", '"natural" origin'),
    ("zero width", "zero​ width"),
    ("20 ºC", "20 °C"),
])
def test_quote_on_page(quote, page):
    assert cd.on_page(quote, page)


def test_digits_split_by_a_line_end_hyphen_are_not_joined():
    assert not cd.on_page("120 %", "use 1 -\n20 %")


# ---- rule 2 ----

@pytest.mark.parametrize("quote, expected", [
    ("-5 - 5 °C", [-5, 5]),
    ("Melting range: > -5°C", [-5]),
    ("<-15°C", [-15]),
    ("log Pow -1,06 (22 °C)", [-1.06, 22]),
    ("Optical rotation: −0.01° – +0.01°", [-0.01, 0.01]),
    ("PEG-40", [40]),
    ("5-10 %", [5, 10]),
    ("10 -20 %", [10, 20]),
    ("0,945 g/cm³", [0.945]),
    ("2.5 %", [2.5]),
    ("1,500,000 Da", [1500000]),
    ("1.500.000 Da", [1500000]),
    ("1.234,56", [1234.56]),
    ("1,234.56", [1234.56]),
    ("2.500 mPa·s", [2.5]),   # no range, no page: a point is decimal
    ("2,500 mPa·s", []),      # ... and a comma proves nothing
])
def test_number_readings(quote, expected):
    assert cd.number_readings(quote) == pytest.approx(expected)


def test_groups_of_three_after_a_space_are_one_number_too():
    assert 15000 in cd.number_readings("approx. 15 000 mPa.s")
    assert 1500000 in cd.number_readings("1 500 000 Da")
    assert 3500 in cd.number_readings("LD50 (rat): > 3 500 mg/kg")


def test_the_plausible_range_picks_the_reading():
    ri = cd.plausible_range(V, {"key": "physchem.refractive_index", "unit": "1"})
    assert cd.number_readings("Brechungsindex (20 °C): 1,461 - 1,472", plausible=ri)[-2:] == [1.461, 1.472]
    density = cd.plausible_range(V, {"key": "physchem.density", "unit": "g/cm3"})
    assert cd.number_readings("Dichte 0,998 - 1,012 g/cm³", plausible=density) == [0.998, 1.012]


def test_the_page_decimal_mark_decides_when_the_range_does_not():
    comma_page = "Dichte 0,95 g/cm3\nLD50 > 5.000 mg/kg"
    point_page = "pH 5.5\nLD50 > 2,000 mg/kg"
    assert cd.number_readings("LD50 > 5.000 mg/kg", page=comma_page) == [50, 5000]
    assert cd.number_readings("LD50 > 2,000 mg/kg", page=point_page) == [50, 2000]
    assert cd.number_readings("LD50 > 2,000 mg/kg", page="pH 5.5 and 0,5 %") == [50]  # mixed page
    assert cd.decimal_mark(None) is None


def test_the_range_overrides_the_page():
    ri = cd.plausible_range(V, {"key": "physchem.refractive_index", "unit": "1"})
    assert cd.number_readings("1,461", page="pH 5.5", plausible=ri) == [1.461]


@pytest.mark.parametrize("quote, n", [
    ("Shelf life: TWO years after manufacturing", 2), ("Shelf life : Three years", 3), ("drei Monate", 3),
    ("deux ans", 2), ("két év", 2), ("dodici mesi", 12), ("one year", 1),
])
def test_number_words_prove_their_number(quote, n):
    assert cd.number_in_quote(n, quote)


@pytest.mark.parametrize("quote, n", [
    ("ein Jahr", 1), ("un an", 1), ("egy év", 1), ("due to its structure", 2), ("Sept 2023", 7),
    ("network", 1), ("someone", 1), ("twofold", 2), ("4 hét", 7), ("produit neuf", 9),
])
def test_articles_other_meanings_and_parts_of_words_are_no_number(quote, n):
    assert not cd.number_in_quote(n, quote)


def test_a_key_without_a_range_gives_no_plausible_test():
    assert cd.plausible_range(V, {"key": "use.phase"}) is None


# ---- rules 3 and 4 in the checker ----

def _el(quote, **member):
    return {"id": "p", "evidence": [{"source": "doc", "page": 1, "quote": quote,
                                     "supports": ["/value", "/unit"]}], **member}


def _errors(el):
    R = cd.Report()
    cd.check_evidence("/properties/0(p)", el, V, {"doc": {"kind": "source_document"}}, None, R)
    return R.errors


@pytest.mark.parametrize("unit, quote", [
    ("Cel", "Dissolve at 85℃"), ("Cel", "Kezdeti forráspont 100 ˚C"), ("Cel", "törésmutató 20C° 1,475"),
    ("[CFU]/g", "Total Plate Count ufc/g ≤ 100"), ("mg{KOH}/g", "ACID VALUE <= 0.20 mgKOH/g"),
    ("meq{O2}/kg", "peroxidszám (Meq O2/kg) 2,62"), ("uS/cm", "CONDUCTIVITY TEST <= 300 µS/cm"),
    ("d", "Haltbarkeit: 365 Tage"), ("deg", "Optical Rotation 70 - 100°"),
])
def test_unit_spellings(unit, quote):
    assert not [e for e in _errors(_el(quote, unit=unit, value={"exact": 1})) if "unit" in e]


@pytest.mark.parametrize("unit, quote", [
    ("[CFU]/g", "Total mesophilic aerobic germs MOP-0314 < 100 germs/g"), ("[CFU]/mL", "< 10 germes/ml"),
    ("Cel", "Melting Point: 66-72 C"), ("Cel", "Flashpoint >70 oC (> 158 oF)"), ("Cel", "store below 25C."),
])
def test_unit_spellings_of_draft_7(unit, quote):
    assert not [e for e in _errors(_el(quote, unit=unit, value={"exact": 1})) if "unit" in e]


@pytest.mark.parametrize("quote", ["Vitamin C 10 %", "process at 70", "Protocol 12", "C14-C16 alkyl, 25 %",
                                   "70 cP", "20 Cal"])
def test_a_bare_c_or_oc_is_a_degree_only_directly_after_a_number(quote):
    assert [e for e in _errors(_el(quote, unit="Cel", value={"exact": 1})) if "unit" in e]


def test_the_unit_1_needs_no_covering_quote():
    el = {"id": "p", "unit": "1", "value": {"exact": 1.4},
          "evidence": [{"source": "doc", "page": 1, "quote": "Refractive index 1.4", "supports": ["/value"]}]}
    assert _errors(el) == []


@pytest.mark.parametrize("op, quote", [
    ("<", "Tárolás: 25C° alatt"), ("<=", "höchstens 5 %"), ("<=", "legfeljebb 5 %"), ("<=", "x ＜ 5"),
    ("<=", "temperatures not exceeding 32 °C"), (">", "higher than 80 %"), (">=", "mindestens 2 %"),
])
def test_limit_wordings(op, quote):
    assert cd.has_word(quote, next(w for w in cd.LIMIT_WORDS[op] if cd.has_word(quote, w)))


def test_a_limit_word_stands_alone():
    assert not cd.has_word("10 minutes", "min") and cd.has_word("10 min", "min")
    assert not cd.has_word("ungeöffnet", "unter") and not cd.has_word("Überblick", "über")


# ---- not_reported members and decrease wordings ----

def _eff(quote, supports, **member):
    return {"id": "p", "key": "efficacy.pore_size", "evidence": [{"source": "doc", "page": 1, "quote": quote,
                                                                     "supports": supports}], **member}


def test_not_reported_needs_no_quote():
    el = _eff("reduces pore size by 23 %", ["/value", "/unit"],
              subject={"kind": "not_reported", "material_conc": "not_reported"},
              comparison={"vs": "not_reported"}, value={"exact": -23}, unit="%")
    assert _errors(el) == []


def test_a_numeric_concentration_absent_from_the_quote_still_fails():
    el = _eff("reduces pore size by 23 %", ["/value", "/unit", "/subject"],
              subject={"kind": "dilution", "material_conc": {"value": 3, "unit": "%", "basis": "as_supplied"}},
              value={"exact": -23}, unit="%")
    assert any("the number 3 at /subject/material_conc/value" in e for e in _errors(el))


def test_not_reported_is_exempt_only_at_its_three_leaves():
    # the exemption is by leaf and value: a not_reported string elsewhere still needs a covering quote
    el = _eff("reduces pore size by 23 %", ["/value", "/unit"], value={"exact": -23}, unit="%",
              method={"name": "not_reported"})
    assert any("no evidence covers /method/name" in e for e in _errors(el))


@pytest.mark.parametrize("quote, proves", [
    ("reduces visible pore size by 23 % after 28 days", True),
    ("Pore size reduction of 23 %", True),
    ("csökkenti a pórusméretet 23 %-kal", True),
    ("réduit la taille des pores de 23 %", True),
    ("Increases hydration by 23 %", False),
    # inflections, per language
    ("Sebum lowered by 23 %", True),
    ("Pores decreased by 23 %", True),
    ("Reducing pore size by 23 %", True),
    ("Das Produkt verringert die Poren um 23 %", True),
    ("Reduktion der Poren um 23 %", True),
    ("Die Poren sind um 23 % vermindert", True),
    ("Abnahme der Poren: 23 %", True),
    ("diminution de 23 % de la taille des pores", True),
    ("riduzione dei pori del 23 %", True),
    ("riduce i pori del 23 %", True),
    ("A pórusméretet 23 %-kal csökkentette", True),
    ("23 %-os csökkenés a pórusméretben", True),
    # the decrease word after the number, in the same sentence
    ("23 % reduction in pore size", True),
    ("up to 23 % less sebum", True),
    ("23 %-kal csökkenti a pórusméretet", True),
    ("um 23 % reduziert", True),
    ("23 % de pores en moins, réduit", True),
    ("Hydration up by 23 %. Pore size reduction", False),   # the decrease word is in the next sentence
    ("Pore size reduced. Hydration up by 23 %", False),
    ("Increases hydration by 23 % in 28 days", False),
    ("23 %", False),
    ("Reduces redness. Hydration up by 23 %", False),   # the decrease word is in another sentence
    ("Predicted pore size 23 %", False),                 # "reduce" must stand alone, not inside "Predicted"
])
def test_decrease_words_prove_a_negative_number(quote, proves):
    assert cd.number_in_quote(-23, quote) is proves


def test_decrease_word_keeps_the_plain_reading():
    assert cd.number_in_quote(23, "reduces pore size by 23 %")


@pytest.mark.parametrize("quote", ["23 % reduction in pore size", "up to 23 % less sebum", "um 23 % reduziert"])
def test_decrease_word_after_the_number_keeps_the_plain_reading(quote):
    assert cd.number_in_quote(23, quote)


@pytest.mark.parametrize("quote", ["+23 % hydration, while it reduces TEWL",
                                   "Reduces redness and gives +23 % hydration",
                                   "+15 000 cells, fewer lost: a reduction"])
def test_a_plus_sign_blocks_the_negative_reading(quote):
    """A "+" directly before the number states its sign: a decrease word elsewhere in the sentence does not prove
    the negative (SPEC 7.3 rule 2)."""
    n = 15000 if "15 000" in quote else 23
    assert cd.number_in_quote(n, quote)
    assert not cd.number_in_quote(-n, quote)
