"""python -m bill_split demo | attack | serve [--local] | split PHOTO "who had what"."""
import json
import sys


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "demo"
    if cmd == "demo":
        from .demo import replay
        replay()
    elif cmd == "attack":
        from tests.attacks import main as attacks
        attacks()
    elif cmd == "serve":
        from .agent import build
        build(local="--local" in argv).run()
    elif cmd == "split" and len(argv) >= 4:
        from .bill import split_bill
        r = split_bill(open(argv[2], "rb").read(), argv[3])
        print(r["message"])
        print(json.dumps({k: r[k] for k in ("status", "shares", "total") if k in r}, indent=1))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
