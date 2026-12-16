"""settle(): what code decides from the two models' copies, with scripted copies (no key)."""
from bill_split import split
from bill_split.people import habits

R = {"currency": "USD", "lines": [{"item": "Pasta", "price": "14.00"}, {"item": "Pizza", "price": "18.00"},
                                  {"item": "Soda", "price": "3.00"}],
     "subtotal": "35.00", "charges": [{"label": "Tax", "kind": "tax", "amount": "3.06"}], "total": "38.06"}
WHO = {"people": ["ana", "ben", "you"], "lines": [{"line": 1, "who": ["ana"]}, {"line": 2, "who": ["Ben", "I"]},
                                                  {"line": 3, "who": ["me"]}]}


def shares(r):
    return {s["person"]: s["amount"] for s in r["shares"]}


def test_split_with_tip_adds_up_and_names_items():
    r = split.settle(R, {**WHO, "tip": {"percent": "20"}})
    assert r["status"] == "split" and r["total"] == 3806 + 700 and sum(shares(r).values()) == r["total"]
    assert shares(r) == {"ana": 1802, "ben": 1159, "you": 1545}
    assert "Ana $18.02 (Pasta)" in r["message"] and "1/2 Pizza" in r["message"]


def test_unassigned_line_is_asked_not_guessed():
    r = split.settle(R, {**WHO, "lines": WHO["lines"][:2]})
    assert r["status"] == "ask" and r["message"] == "Who had Soda?"


def test_split_the_rest():
    r = split.settle(R, {"people": ["ana", "you"], "lines": [{"line": 1, "who": ["ana"]}], "rest": ["ana", "you"]})
    assert r["status"] == "split" and sum(shares(r).values()) == 3806


def test_uneven_parts():
    r = split.settle(R, {**WHO, "lines": [WHO["lines"][0], {"line": 2, "who": ["ben", "you"], "parts": [2, 1]}, WHO["lines"][2]]})
    assert r["who"][1] == {"ben": "2/3", "you": "1/3"}


def test_misread_line_is_flagged_with_the_line():
    bad = {**R, "lines": [dict(R["lines"][0], price="19.00")] + R["lines"][1:]}
    r = split.settle(bad, WHO)
    assert r["status"] == "flag" and "won't split" in r["message"]


def test_user_correction_fixes_the_reading():
    bad = {**R, "total": "88.06"}
    assert split.settle(bad, WHO)["status"] == "flag"
    assert split.settle(bad, {**WHO, "fixes": [{"what": "total", "amount": "38.06"}]})["status"] == "split"


def test_usual_tip_only_without_a_tip_or_service_line():
    assert split.settle(R, WHO, usual_tip="20%")["tip"] == 700
    svc = {**R, "charges": R["charges"] + [{"label": "Service", "kind": "service", "amount": "3.50"}], "total": "41.56"}
    assert split.settle(svc, WHO, usual_tip="20%")["tip"] == 0


def test_tip_on_top_of_service_is_added_but_a_second_tip_is_asked():
    svc = {**R, "charges": R["charges"] + [{"label": "Service", "kind": "service", "amount": "3.50"}], "total": "41.56"}
    assert split.settle(svc, {**WHO, "tip": {"percent": "10"}})["status"] == "split"
    tipped = {**R, "charges": R["charges"] + [{"label": "Gratuity", "kind": "tip", "amount": "5.00"}], "total": "43.06"}
    assert split.settle(tipped, {**WHO, "tip": {"percent": "10"}})["reason"] == "double_tip"


def test_no_total_line_uses_the_subtotal_when_nothing_is_added():
    r = split.settle({**R, "charges": [], "total": None}, WHO)
    assert r["status"] == "split" and r["total"] == 3500
    assert split.settle({**R, "total": None}, WHO)["reason"] == "missing_total"


def test_item_discount_goes_with_its_item():
    rec = {"lines": [{"item": "Tea", "price": "10,000"}, {"item": "Disc 100%", "price": "-10,000"},
                     {"item": "Cake", "price": "20,000"}], "subtotal": "20,000", "charges": [], "total": "20,000"}
    folded = split.fold_item_discounts(rec)
    r = split.settle(folded, {"people": ["a", "b"], "lines": [{"line": 1, "who": ["a"]}, {"line": 2, "who": ["b"]}]})
    assert shares(r) == {"a": 0, "b": 20000}


def test_free_lines_need_no_owner():
    rec = {**R, "lines": R["lines"] + [{"item": "Bag", "price": "0.00"}]}
    assert split.settle(rec, WHO)["status"] == "split"


def test_habit_needs_the_users_own_words():
    msg = "Ana had the pasta. We always tip 20%."
    assert habits(msg, {"remember": {"usual_tip": "20%", "evidence": "we always tip 20%"}}) == {"usual_tip": "20%"}
    assert habits(msg, {"remember": {"usual_tip": "25%", "evidence": "we always tip 25%"}}) == {}
    assert habits(msg, {"remember": None}) == {}


def test_one_unreadable_digit_is_filled_only_when_one_digit_adds_up():
    r = split.settle({**R, "total": "3?.06"}, WHO)
    assert r["status"] == "split" and r["receipt_total"] == 3806 and "only reading that adds up" in r["message"]
    two = split.settle({**R, "total": "3?.?6"}, WHO)        # two unreadable digits: ask
    assert two["status"] == "ask"
    none = split.settle({**R, "lines": [dict(R["lines"][0], price="1?.00")] + R["lines"][1:], "total": "48.06"}, WHO)
    assert none["status"] != "split"                       # no digit makes it add up


def test_a_discount_printed_above_the_subtotal_still_adds_up():
    rec = {"lines": [{"item": "A", "price": "89,000"}, {"item": "B", "price": "38,000"}], "subtotal": "114,300",
           "charges": [{"label": "Card 10%", "kind": "discount", "amount": "(12,700)"},
                       {"label": "Service", "kind": "service", "amount": "9,525"}], "total": "123,825"}
    r = split.settle(rec, {"people": ["a", "b"], "lines": [{"line": 1, "who": ["a"]}, {"line": 2, "who": ["b"]}]})
    assert r["status"] == "split" and sum(s["amount"] for s in r["shares"]) == 123825
    bad = {**rec, "total": "124,825"}
    assert split.settle(bad, {"people": ["a", "b"], "lines": [{"line": 1, "who": ["a"]}, {"line": 2, "who": ["b"]}]})["status"] == "flag"


def test_a_yes_lets_a_confirmed_tip_through():
    tipped = {**R, "charges": R["charges"] + [{"label": "Gratuity", "kind": "tip", "amount": "5.00"}], "total": "43.06"}
    assert split.settle(tipped, {**WHO, "tip": {"percent": "10"}, "tip_confirmed": True})["status"] == "split"
    assert split.settle(R, {**WHO, "tip": {"percent": "60"}})["reason"] == "big_tip"
    assert split.settle(R, {**WHO, "tip": {"percent": "60"}, "tip_confirmed": True})["status"] == "split"
    assert split.settle(R, {**WHO, "tip": {"percent": "60"}, "tip_confirmed": "yes"})["reason"] == "big_tip"   # only a real true


def test_the_user_can_correct_a_charge():
    bad = {**R, "charges": [{"label": "Tax", "kind": "tax", "amount": "8.06"}]}
    assert split.settle(bad, WHO)["status"] == "flag"
    assert split.settle(bad, {**WHO, "fixes": [{"what": "charge: tax", "amount": "3.06"}]})["status"] == "split"
    assert split.settle(bad, {**WHO, "fixes": [{"what": "charge: delivery", "amount": "3.06"}]})["status"] == "flag"


def test_negative_and_ambiguous_percentages_are_not_added_as_tips():
    for pct in ("-20", "10 or 20", "15-25"):
        assert split.settle(R, {**WHO, "tip": {"percent": pct}, "tip_confirmed": True})["status"] == "ask"
    assert split.settle(R, {**WHO, "tip": {"percent": "0%"}})["total"] == 3806


def test_multiple_amounts_on_one_line_request_clarification():
    receipt = {**R, "lines": [{"item": "Pasta", "price": "2x7.00"}, *R["lines"][1:]]}
    assert split.settle(receipt, WHO)["reason"] == "unreadable"
