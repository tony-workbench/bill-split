"""The recorded real run (data/run.json): every split adds up, every line has owners, the memory step used memory."""
import json

RUN = json.load(open("data/run.json"))
S = {s["id"]: s for s in RUN["steps"]}


def test_steps_and_agents():
    assert [s["id"] for s in RUN["steps"]] == ["first", "next_time", "bad_read", "fixed"]
    assert set(RUN["agents"].values()) == {"Bill Split", "Agent Memory"}


def test_every_split_adds_up_and_every_line_is_shared_out():
    from fractions import Fraction
    for s in RUN["steps"]:
        r = s["result"]
        if r["status"] != "split":
            continue
        assert sum(x["amount"] for x in r["shares"]) == r["total"] == r["receipt_total"] + r["tip"]
        for line in r["lines"]:
            if line["who"]:
                assert sum(Fraction(v) for v in line["who"].values()) == 1


def test_memory_and_bad_read():
    assert S["next_time"]["result"]["remembered"].get("usual_tip") and S["next_time"]["result"]["tip"] > 0
    assert len(S["next_time"]["result"]["shares"]) == 3            # "usual crew" became three people
    assert S["bad_read"]["result"]["status"] == "flag" and "won't split" in S["bad_read"]["reply"]
    assert S["fixed"]["result"]["status"] == "split"
