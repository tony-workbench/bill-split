"""The arithmetic: parsing printed amounts, the add-up check, and splitting to the exact total."""
import random
from fractions import Fraction

import pytest

from bill_split import money


@pytest.mark.parametrize("text,dec,units", [
    ("45.000", 0, 45000), ("45,000", 0, 45000), ("Rp 3.600", 0, 3600), ("18 000", 0, 18000),
    ("12.50", 2, 1250), ("$1,250.00", 2, 125000), ("12.5", 2, 1250), ("(2.00)", 2, -200), ("-5.000", 0, -5000),
    ("70000.00", 2, 7000000), ("1.234.567", 0, 1234567)])
def test_parse(text, dec, units):
    assert money.parse(text, dec) == units


@pytest.mark.parametrize("text", ["abc", "", "1.2.3", None])
def test_parse_refuses(text):
    with pytest.raises(money.ReadError):
        money.parse(text, 2)


def test_decimals_follow_the_receipt():
    assert money.decimals_of(["45.000", "3.600"]) == 0
    assert money.decimals_of(["12.50", "1,250"]) == 2


def test_check_names_the_misread_line():
    # 35.000 misread as 38.000: one digit off, and the only line that one digit explains
    c = money.check([20000, 38000, 10000], 65000, [6500], 71500)
    assert c == {"ok": False, "where": "items", "gap": -3000, "suspect": ("line", 1)}
    assert money.check([20000, 35000, 10000], 65000, [6500], 71500) == {"ok": True}


def test_check_total_and_missing_total():
    assert money.check([1000], None, [80], 1180)["where"] == "total"
    assert money.check([1000], None, [], None)["where"] == "missing_total"


def test_one_digit_slips():
    assert money._one_slip(35000, 38000) and money._one_slip(3500, 35000) and money._one_slip(1250, 1520)
    assert not money._one_slip(35000, 47000)


def test_shares_always_add_up_exactly():
    rng = random.Random(7)
    for _ in range(3000):
        n = rng.randint(1, 9)
        lines = [rng.randint(0, 50000) for _ in range(n)] + [rng.randint(1, 50000)]
        people = [f"p{i}" for i in range(rng.randint(1, 6))]
        who = []
        for _ in lines:
            got = rng.sample(people, rng.randint(1, len(people)))
            ws = [rng.randint(1, 4) for _ in got]
            who.append({p: Fraction(w, sum(ws)) for p, w in zip(got, ws)})
        total = sum(lines) + rng.randint(-sum(lines) // 5, sum(lines) // 3)
        out = money.split(lines, who, total)["shares"]
        assert sum(out.values()) == total
        exact = money.split(lines, who, total)["exact"]
        assert all(abs(out[p] - exact[p]) < 1 for p in out)      # never more than one unit from the exact share


def test_tax_and_tip_follow_each_persons_items():
    out = money.split([1400, 1800, 300], [{"ana": 1}, {"ben": Fraction(1, 2), "you": Fraction(1, 2)}, {"you": 1}], 4506)
    assert out["shares"] == {"ana": 1802, "ben": 1159, "you": 1545}


def test_signed_currency_and_ambiguous_prices():
    assert money.parse("$-4.00", 2) == -400
    assert money.parse("\u22124.00", 2) == -400
    for text in ("2x3.00", "2-3", "--3.00"):
        with pytest.raises(money.ReadError):
            money.parse(text, 2)


def test_invalid_line_allocations_are_never_silently_rounded():
    for parts in ([{"a": 1}], [{"a": 1}, {"a": -1, "b": 2}], [{"a": 1}, {}]):
        with pytest.raises(ValueError):
            money.split([100, 1], parts, 101)
