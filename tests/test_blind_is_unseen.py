"""The blind sets share no photo with the sets used to write and tune the prompts, and were written to the format."""
import glob
import json


def load(pattern):
    return [json.loads(line) for p in glob.glob(pattern) for line in open(p) if line.strip()]


def src(c):
    return json.dumps(c["source"], sort_keys=True)


def test_blind_photos_never_appear_in_dev_or_tuning_sets():
    seen = {src(c) for c in load("tests/dev/*.jsonl") + load("tests/tuning/*.jsonl")}
    blind = load("tests/blind/blind_v*.jsonl")
    assert blind and not {src(c) for c in blind} & seen


def test_dev_uses_only_the_validation_split_and_blind_never_does():
    assert all(c["source"]["split"] == "validation" for c in load("tests/dev/*.jsonl"))
    assert all(c["source"].get("split") != "validation" for c in load("tests/blind/blind_v*.jsonl"))


def test_each_blind_kind_has_at_least_25():
    for path in glob.glob("tests/blind/blind_v*.jsonl"):
        kinds = {}
        for c in load(path):
            kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
        assert set(kinds) == {"clean", "tip_line", "shared", "doesnt_add_up", "hard"}
        assert min(kinds.values()) >= 25, (path, kinds)


def test_blind_receipts_are_not_dev_or_tuning_receipts_under_another_name():
    """CORD v2 has some bills twice, photographed again in another split; fingerprints catch that."""
    from tests.check_unseen import load, name
    f = json.load(open("tests/fingerprints.json"))
    used = {name(c["source"]) for c in load("tests/*/*.jsonl")}
    assert used <= set(f), "run scripts/fingerprints.py: some receipts have no fingerprint"
    from tests.check_unseen import overlaps
    assert overlaps() == []
