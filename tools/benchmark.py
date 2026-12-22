"""Independent nominal checks for the parameterised test set only."""
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
REFERENCES = json.loads((HERE / "reference_targets.json").read_bytes())
NOMINAL = json.loads((HERE / "truth.json").read_bytes())
FRAME = {"X": (1, 2, 0), "-Y": (0, 2, 1), "Z": (0, 1, 2)}


def trial(label, value, found):
    equal = any(v is not None and abs(value - v) < .001 for v in found)
    return dict(target=[label, value], found=found,
                status="ok" if equal else "wrong" if found else "miss")


def assess(record, legacy):
    """The first three dimension objects in the master sheet are the projected extents.
    Pre-feature records expose the pitch circle but no labelled local plan.
    Do not count coincident numbers from unrelated dimensions as a match.
    """
    facts = list(record.get("checks", []))
    result = dict(featurePrecision=None, featureRecall=None, axisJudgement=None,
                  scopeExpected=None, scopeFound=None, scopeMatched=None)
    key = record["id"]
    if not key.startswith("REF-") or not record.get("dimensions"):
        return facts, result
    name = key[4:]
    xyz, allowed, counts = REFERENCES[name]
    axis = record["axis"]
    result["axisJudgement"] = axis in allowed
    for i, j in enumerate(FRAME[axis]):
        facts.append(trial("外形 " + "XYZ"[j], xyz[j], record["values"][i:i+1]))
    if legacy:
        for t in NOMINAL[name]:
            if len(t) == 2:
                facts.append(trial(*t, record.get("pcd", []) if t[0] == "分度圆" else []))
    else:
        actual = record["features"]
        # Restricted count matching. This does not validate placement or unknown classes.
        matched = sum(min(n, actual.get(k, 0)) for k, n in counts.items())
        found = sum(actual.get(k, 0) for k in counts)
        expected = sum(counts.values())
        result.update(scopeExpected=expected, scopeFound=found, scopeMatched=matched,
                      featurePrecision=matched / found if found else None,
                      featureRecall=matched / expected if expected else None)
    return facts, result
