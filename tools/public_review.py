"""Check a completed public_step.py batch against external reference values.

Run with Python 3.10+ from the project root. --pdf uses PyMuPDF. Test artefacts
stay in the isolated batch folder. Nothing connects to a live AutoCAD document.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/"out"/"public-step-20261222"
BASE = ROOT/"out"/"public-step-r2"
CACHE = ROOT/".cache"/"public-models"
SIZES = {
    "PLATE": (80, 50, 10), "FLANGE": (100, 100, 10), "ANGLE": (60, 40, 50),
    "SHAFT": (25, 25, 120), "BUSH": (45, 45, 30), "CASE": (80, 60, 30),
    "CHANNEL": (50, 40, 30), "WELD": (100, 60, 80),
}
HOLES = {
    "PLATE": [(16, 2)], "FLANGE": [(9, 4), (40, 1)], "BUSH": [(20, 1)],
    "ANGLE-Z": [(6.6, 2)], "ANGLE-X": [(6.6, 2)], "CASE": [(2.5, 4)],
    "CHANNEL": [(5.5, 2)], "CHANNEL-X": [(8.5, 2)],  # two separate walls
    "WELD-Z": [(9, 4)], "WELD-X": [(14, 1)],
}


def copy_references():
    folder = SOURCE/"references"
    folder.mkdir(exist_ok=True)
    for name in ("nist-pmi-step-files", "nist-d2mi-modelszip"):
        archive = CACHE/(name+".zip")
        if not archive.exists():
            continue
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                f = member.rsplit("/", 1)[-1]
                match = re.fullmatch(r"nist_(ctc|ftc)_(\d\d)_asme1_r[a-z]\.pdf", f)
                box = re.fullmatch(r"827-9999-(90[4-8])(?: rev c)?\.pdf", f)
                if not match and not box:
                    continue
                code = match[1].upper()+match[2] if match else "BOX"+box[1]
                dest = folder/(code+".pdf")
                buf = z.read(member)
                assert buf.startswith(b"%PDF")
                if not dest.exists():
                    dest.write_bytes(buf)
                assert dest.read_bytes() == buf


def compare(samples):
    for k, dims in SIZES.items():
        assert sorted(samples[k]["size"]) == sorted(dims), k
    for k, expected in HOLES.items():
        with (BASE/"cases"/k/"holes.csv").open(encoding="utf-8-sig", newline="") as f:
            observed = Counter(float(row["直径/mm"]) for row in csv.DictReader(f))
        assert observed == dict(expected), (k, observed)
    with (BASE/"cases/FLANGE/holes.csv").open(encoding="utf-8-sig", newline="") as f:
        holes = {(float(row["X/mm"]), float(row["Y/mm"])): float(row["直径/mm"]) for row in csv.DictReader(f)}
    assert holes.pop((0, 0)) == 40 and holes == {(x, y): 9 for x in (-38, 38) for y in (-38, 38)}
    assert abs(samples["PLATE"]["volume"]-35978.8) < .1
    assert samples["PLATE"]["sha256"] == "73881b97eb7ad4c35129a9b3777341d20e7c084c2ba0022e6c5b8be22c45bf18"
    # CTC04 Rev D gives 30 x 14 mm. FTC09 Rev D, view D, gives .750 inch.
    for k in ("CTC04-A", "CTC04-P", "CTC04-B"):
        assert (14, 30) in {(h["dia"], h["count"]) for h in samples[k]["groups"]}
    for k in ("FTC09-A", "FTC09-B", "STC09-B"):
        g = samples[k]["groups"]
        assert any(abs(h["dia"]-.750*25.4)<1e-6 for h in g)
        if not any(abs(h["dia"]-19.05)<1e-6 for h in g[:samples[k]["included"]]):
            print(k, "Ø19.05 missing from the drawing and CSV")
    for k, v in samples.items():
        if not k.endswith("-A"):
            continue
        w = samples[k[:-1]+"B"]
        d = max(abs(x-y) for x, y in zip(v["size"], w["size"]))
        print(k[:-2], "AP203/AP242 | max outer delta mm", round(d, 6),
              "| groups", v["identified"], w["identified"], "| dims", v["dimensions"], w["dimensions"])


def inspect(v, pdf):
    case = BASE/"cases"/v["id"]
    src = SOURCE/"sources"/(v["source"]+".step")
    assert hashlib.sha256(src.read_bytes()).hexdigest() == v["sha256"]
    if v["state"] != "passed":
        assert v["id"]=="FTC08-T"
        print(v["id"], v["state"], v.get("message"))
        return
    assert v["included"]==v["identified"]==len(v["groups"])
    assert not v["cross"] and not v["host_cross"]
    assert len({e[0] for e in v["edges"]})==v["leaders"]
    with (case/"holes.csv").open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    assert Counter(r["孔段组"] for r in rows)=={g["label"]:g["count"] for g in v["groups"]}
    if v["id"] in ("FTC09-A","FTC09-B","STC09-B"):
        assert 19.05 in v["measured"] and any(float(r["直径/mm"])==19.05 for r in rows)
    if v["id"]=="CTC02-B-X":
        assert v["included"]==8 and v["rows"]==26
    if v["id"] in ("HS01","WELD","ANGLE","BOX905","BOX907"):
        assert v["axis"]=="Z" and v["included"]>0
    n = v["dimensions"]
    assert len(v["values"]) == len(v["measured"]) == n
    assert max(abs(x-y) for x,y in zip(sorted(v["values"]), sorted(v["measured"]))) < .00011
    assert f"AXIS_GRAPHICS ready={n}/{n}" in v["log"]
    assert any(x.startswith(f"AXIS_DWG_REOPENED dimensions={n} mm") for x in v["log"])
    assert (case/"sheet.dwg").read_bytes()[:6] == b"AC1032"
    if pdf:
        import fitz
        with fitz.open(case/"sheet.pdf") as doc:
            assert len(doc) == v["pages"]
            for page in doc:
                assert abs(page.rect.width*25.4/72-420)<.05 and abs(page.rect.height*25.4/72-297)<.05
                pix = page.get_pixmap(matrix=fitz.Matrix(.5, .5))
                assert pix.width>580 and min(pix.samples)<128


def main():
    global BASE
    p = argparse.ArgumentParser()
    p.add_argument("--batch",choices=["public-step-r2","public-step-r3"],default=BASE.name)
    p.add_argument("--pdf", action="store_true")
    p.add_argument("--references", action="store_true")
    args = p.parse_args()
    BASE=ROOT/"out"/args.batch
    if not __debug__:
        raise RuntimeError("Validation requires assertions")
    if args.references:
        copy_references()
    samples = {f.parent.name: json.loads(f.read_bytes()) for f in sorted(BASE.glob("cases/*/test.json"))}
    primary = {k for k,v in samples.items() if v["request"]=="auto"}
    assert primary == {f.stem for f in SOURCE.glob("sources/*.step")}
    assert len(primary)==49 and len(samples)==61
    for f in SOURCE.glob("cases/*/test.json"):
        old=json.loads(f.read_bytes())
        new=samples[old["id"]]
        assert (old["request"],old["sha256"])==(new["request"],new["sha256"])
    assert len({samples[k]["sha256"] for k in primary}) == len(primary)
    for v in samples.values():
        inspect(v, args.pdf)
    for auto in (True, False):
        jobs = [v for v in samples.values() if (v["request"]=="auto")==auto]
        ok = [v for v in jobs if v["state"]=="passed"]
        print("Auto" if auto else "Additional", len(jobs), "files", len(ok), "passed")
        print({name:sum(v[name] for v in ok) for name in ("dimensions","identified","included","rows","cross","host_cross")})
        print("Max readback delta mm", max((v["max_error"] for v in ok), default=None))
        print(Counter(f for v in ok for f in v["flags"]))
    compare(samples)


if __name__ == "__main__":
    main()
