"""Reproduce the two development sets and the separate validation set."""
from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "skills/soulware/scripts"))
import assist  # noqa: E402


def evaluate(cases, detector=assist.delta):
    results = {"all": [0, 0], "priority": [0, 0]}
    counts = [0, 0]
    for language, a, b, changed in cases:
        assert language in assist.LANG and isinstance(changed, bool)
        assert a and b and a != b
        index = 0 if changed else 1
        counts[index] += 1
        diff = detector(a, b)
        results["all"][index] += bool(diff)
        results["priority"][index] += bool(assist.triage(diff)["priority"])
    return {"changed/control": counts, **results}


if __name__ == "__main__":
    for name in ("contracts", "workplace", "validation"):
        data = json.loads((root / "tests" / f"{name}.json").read_text("utf8"))
        print(name, evaluate(data))
