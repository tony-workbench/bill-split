#!/usr/bin/env bash
# One command checks what a reader can check without a key:
# the tests, the recorded real run, the attack table, every published number, and no keys in the repo.
#   ./verify.sh     (after: pip install -r requirements.txt)
set -uo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
passed=0; failed=0
check() {
  local what="$1"; shift
  if out="$("$@" 2>&1)"; then echo "ok    $what"; passed=$((passed + 1))
  else echo "FAIL  $what"; echo "$out" | tail -15 | sed 's/^/      /'; failed=$((failed + 1)); fi
}

check "tests: money, splitting, blind set is unseen, attacks, recorded run, agent" "$PY" -m pytest -q
check "replay of the recorded real run" bash -c "'$PY' -m bill_split demo | grep -q 'check: shares add up to 6205 = total 6205: yes'"
check "attack table matches docs/attacks.md" "$PY" - <<'PYEOF'
import re, subprocess, sys
out = subprocess.run([sys.executable, "-m", "bill_split", "attack"], check=True, capture_output=True, text=True).stdout
doc = open("docs/attacks.md").read()
rows = [l for l in out.splitlines() if l.startswith(("blocked", "NOT blocked"))]
assert rows, "no attack output"
for line in rows:
    m = re.match(r"(NOT blocked|blocked)  (.+?)  \((.*)\)$", line)
    assert m, line
    row = f"| {m[2]} | {'blocked' if m[1] == 'blocked' else '**not blocked**'} | {m[3]} |"
    assert row in doc, f"docs/attacks.md lacks: {row}"
assert doc.count("\n| ") - 1 == len(rows), "docs/attacks.md has rows the attack run does not"
PYEOF
check "published numbers match a fresh count" "$PY" - <<'PYEOF'
import json, subprocess, sys
before = json.load(open("data/proof.json"))
subprocess.run([sys.executable, "scripts/build_proof.py"], check=True, capture_output=True)
after = json.load(open("data/proof.json"))
assert before == after, "data/proof.json is out of date"
p = after
# recount the blind result from the saved per-case rows, not from the summary
rows = json.load(open(f"data/eval/{p['blind_set'].split('/')[-1].replace('.jsonl', '')}.json"))["rows"]
assert len(rows) == p["blind_cases"] and sum(bool(r.get("pass")) for r in rows) == p["blind_passed"]
assert sum(r.get("status") == "split" for r in rows) == p["splits"] == sum(bool(r.get("adds_up")) for r in rows) == p["splits_adding_up"]
assert sum(bool(r.get("caught")) for r in rows) == p["bad_reads_caught"] and sum(bool(r.get("bad_read")) for r in rows) == p["bad_reads"]
readme = open("README.md").read()
for text in (f"{p['bad_reads_caught']} of {p['bad_reads']} bad reads caught", f"{p['splits_adding_up']} of {p['splits']}",
             f"{p['blind_lowest_kind_pct']:g}%", f"{p['blind_passed']}/{p['blind_cases']}", f"{p['attacks_blocked']} of {p['attacks']}",
             f"{p['dev_passed']}/{p['dev_cases']}"):
    assert text in readme, f"README does not show {text}"
import re
n_random = int(re.search(r"for _ in range\((\d+)\)", open("tests/test_money.py").read())[1])
assert f"{n_random:,} of {n_random:,}" in readme, "README random-receipt count differs from tests/test_money.py"
kinds = {"5": "five"}.get(str(len(p["blind_per_kind"])), str(len(p["blind_per_kind"])))
assert f"{kinds} kinds" in readme, "README number of kinds differs from the unseen set"
mapped = p.get("mapped_by") or {}
assert all(m in readme for m in mapped), f"README does not name the model that mapped people in the unseen test: {mapped}"
for kind, k in p["blind_per_kind"].items():
    assert f"{k['pass']}/{k['total']}" in open("docs/testing.md").read(), f"docs/testing.md lacks {kind} {k['pass']}/{k['total']}"
PYEOF
check "page uses the same run, numbers and photos" bash -c "cmp -s data/run.json web/data/run.json && cmp -s data/proof.json web/data/proof.json && for f in data/receipts/*.jpg; do cmp -s \$f web/img/receipts/\$(basename \$f) || exit 1; done"
check "no keys or seeds in the repo" bash -c "! git grep --untracked -nIE '(sk[-_][A-Za-z0-9]{20,}|[0-9a-f]{64}|SEED=[^\$ .]+|Key [A-Za-z0-9]{20,})' -- . ':!verify.sh' ':!tests/fingerprints.json'"
check "no file over 1500 lines, repo under 20 MB" bash -c "! git ls-files --others --cached --exclude-standard | xargs wc -l 2>/dev/null | grep -v ' total$' | awk '\$1 > 1500' | grep -q . && [ \$(git ls-files --others --cached --exclude-standard | xargs du -ck 2>/dev/null | tail -1 | cut -f1) -lt 20000 ]"

echo
if [ "$failed" -eq 0 ]; then echo "ALL CHECKS PASSED ($passed)"; else echo "$failed FAILED, $passed passed"; exit 1; fi
