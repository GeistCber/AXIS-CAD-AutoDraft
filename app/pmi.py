"""Read semantic STEP attributes in a disposable OCCT process. No inference from geometry."""
import json
import math
import sys
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDF import TDF_AttributeIterator, TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_Dimension, XCAFDoc_GeomTolerance


def number(n):
    if not math.isfinite(n):
        raise ValueError("Invalid PMI number")
    return round(n,8)


def extract(path):
    doc=TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    reader=STEPCAFControl_Reader()
    reader.SetGDTMode(True)
    if reader.ReadFile(str(path))!=IFSelect_RetDone or not reader.Transfer(doc):
        raise ValueError("STEP XCAF transfer failed")
    tool=XCAFDoc_DocumentTool.DimTolTool_s(doc.Main())
    rows=[]
    skipped=0
    for prefix,cls,get in (("D",XCAFDoc_Dimension,tool.GetDimensionLabels),
                           ("G",XCAFDoc_GeomTolerance,tool.GetGeomToleranceLabels)):
        refs=TDF_LabelSequence()
        get(refs)
        for i in range(1,refs.Length()+1):
            # The Python FindAttribute output handle may be detached. Read the label directly.
            it=TDF_AttributeIterator(refs.Value(i))
            while it.More() and not isinstance(it.Value(),cls):
                it.Next()
            if not it.More() or len(rows)>=1000:
                skipped+=1
                continue
            try:
                item=it.Value().GetObject()
                name=item.GetType().name.split("Type_")[-1]
                if name in ("None","None_","Unknown","DimensionPresentation") or "Angular" in name:
                    skipped+=1
                    continue
                value=number(item.GetValue())
                row=dict(id=f"{prefix}{i:03}",kind=name,value=value)
                if prefix=="D":
                    if item.IsDimWithRange():
                        row["range"]=[number(item.GetLowerBound()),number(item.GetUpperBound())]
                    if item.IsDimWithPlusMinusTolerance():
                        # The reader can store a positive magnitude for the lower deviation.
                        # Keep both numbers unchanged. Their signs cannot be inferred here.
                        row["tolerance"]=[number(item.GetLowerTolValue()),number(item.GetUpperTolValue())]
                rows.append(row)
            except Exception:
                skipped+=1
    return dict(rows=rows,skipped=skipped)


if __name__=="__main__":
    print("AXIS_PMI "+json.dumps(extract(sys.argv[1]),allow_nan=False))
