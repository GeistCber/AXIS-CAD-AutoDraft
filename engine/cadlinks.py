"""Portable per-object B-Rep provenance, beside the legacy AXIS app ID.

Keep complete member sets. A failed size check must never silently truncate a
member list. The JSON payload is ASCII so DWG code page conversions are lossless.
"""
import json


def members(d):
    primary = d.get("fid")
    refs = list(d.get("refs", [primary]))
    if not primary or any(not k for k in refs) or len(refs) != len(set(refs)):
        raise ValueError(f"标注 {d['id']} 缺少明确关联或存在重复成员")
    return [primary] + [k for k in refs if k != primary]


def proof(d):
    w = d.get("witness")
    if w is None:
        return ""
    if not isinstance(w, dict) or not all(k in w for k in ("faces", "members", "issues")):
        raise ValueError(f"标注 {d['id']} 未给出完整的来源记录")
    return "|".join(("1", d["id"], d["fid"], d["kind"], ",".join(members(d)),
                     ",".join(map(str, w["faces"])), str(int(bool(d.get("reference")))),
                     json.dumps(w, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)))


def attach(entity, d):
    message = proof(d)
    if not message:
        return
    # XDATA is limited to 16 KiB including other app IDs and type codes.
    if len(message) + sum(5 + len(k) for k in members(d)) > 14500:
        raise ValueError(f"标注 {d['id']} 的面组超出 CAD 对象容量，请拆分特征组")
    entity.set_xdata("AXIS_BREP", [(1000, message[i:i+210]) for i in range(0, len(message), 210)])
