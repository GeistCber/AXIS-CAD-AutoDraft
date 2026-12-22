"""Prepare an offline review next to the vector comparison and audit CSVs."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def pair(dest, prior, current):
    """Fallback for rebuilding a vector comparison without local editorial captions."""
    import fitz
    with fitz.open() as pdf:
        for case in ("gt", "gt-small"):
            files = [root / "cases" / case for root in (prior, current)]
            assert len({json.loads((p / "test.json").read_bytes())["sha256"] for p in files}) == 1
            with fitz.open(files[0] / "sheet.pdf") as left, fitz.open(files[1] / "sheet.pdf") as right:
                assert len(left) == len(right) > 0
                for page in range(len(left)):
                    w = max(left[page].rect.width, right[page].rect.width)
                    h = max(left[page].rect.height, right[page].rect.height)
                    out = pdf.new_page(width=2*w+12, height=h+38)
                    for source, x, title in ((left, 0, "Before"), (right, w+12, "After")):
                        out.insert_text((x+15, 24), f"AXIS   /   {case}   /   {title}   /   {page+1} of {len(left)}")
                        out.show_pdf_page(fitz.Rect(x, 38, x+w, h+38), source, page)
        assert not dest.exists()
        pdf.save(dest, garbage=4, deflate=True)


def build(dest, verified, prior=None, current=None):
    assert __debug__
    data = json.loads(verified.read_bytes())
    ledger = dest / "ledger"
    comparison = dest / "AXIS-P0-R2.pdf"
    if not comparison.exists() and prior and current:
        pair(comparison, prior, current)
    assert comparison.is_file()
    rows = {}
    for name in ("candidates", "manual", "native", "merges"):
        with (ledger / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
            rows[name] = list(csv.DictReader(f))
    delta = json.loads((ledger / "delta.json").read_bytes())
    role = {"附加原生":"native", "表列测量":"measured", "已有记录":"covered",
            "待排或待核":"pending", "手动隐藏":"hidden"}
    offset = 0
    numbers = {}
    for case, name in (("gt", "gt.step"), ("gt-small", "gt (1).step")):
        v = data[case]
        assert v["desktopDWG"] and v["quality"]["manufacturingCoverage"] is None
        dimensions = [d for d in rows["native"] if d["样件"] == name]
        candidates = [d for d in rows["candidates"] if d["样件"] == name]
        merges = [d for d in rows["merges"] if d["样件"] == name]
        ids = {d["本轮编号"] for d in candidates}
        assert len(ids) == len(candidates) == v["quality"]["candidateTotal"]
        assert len(dimensions) == len({d["尺寸"] for d in dimensions}) == v["dimensions"]
        assert len(merges) == v["quality"]["merged"]
        assert all(d["保留编号"] in ids for d in merges)
        assert Counter(role[r["本轮载体"]] for r in candidates) == Counter(v["inventory"])
        pages = {r["本轮编号"]:int(r["页号"]) for r in candidates if r["页号"]}
        for d in dimensions:
            d["页号"] = pages[d["尺寸"]] if d["尺寸"] in ids else 1
        for d in merges:
            d["页号"] = pages.get(d["保留编号"])
        numbers[name] = dict(offset=offset, pages=v["pages"], versions=delta[case]["nativeByVersion"])
        for group in rows.values():
            assert all(1 <= int(d["页号"]) <= v["pages"] for d in group if d["样件"] == name and d["页号"])
        offset += v["pages"]
    payload = json.dumps(dict(rows=rows, numbers=numbers), ensure_ascii=False, separators=(",", ":"))
    template = Path(__file__).with_name("review_ledger.html").read_text(encoding="utf-8")
    assert template.count("@@LEDGER@@") == 1
    with (dest / "index.html").open("x", encoding="utf-8") as f:
        f.write(template.replace("@@LEDGER@@", payload.replace("<", r"\u003c")))
    print({k:len(v) for k, v in rows.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dest", type=Path)
    parser.add_argument("verified", type=Path)
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--current", type=Path)
    args = parser.parse_args()
    build(**vars(args))
