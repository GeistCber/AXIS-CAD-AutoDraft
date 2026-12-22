"""Independent stepped pocket, stacked pad and round recess integration fixtures."""
import argparse
from pathlib import Path
import json
from tools.standards import box, rod, cut, merge, STEPControl_Writer, STEPControl_AsIs, IFSelect_RetDone
from engine.geometry import process
from engine.sheet import Sheet
from engine.export import export
from tools.regress import ROOT


def build():
    base=box(100,76,24)
    yield "stair-slot",cut(cut(base,box(68,24,6,16,26,19)),box(48,12,15,26,32,10))
    yield "stack",merge(merge(base,box(48,32,8,26,22,24)),box(24,16,6,38,30,32))
    yield "shallow",cut(base,rod(16,6,50,38,19))


def run(folder):
    folder.mkdir(parents=True,exist_ok=False)
    for name,shape in build():
        path=folder/(name+".step")
        writer=STEPControl_Writer()
        writer.Transfer(shape,STEPControl_AsIs)
        assert writer.Write(str(path))==IFSelect_RetDone
        data=process(str(path),folder/(name+"-geometry"),"Z")
        book=Sheet(data,name,"TEST",options={"mode":"standard"})
        export(book,folder/name)
        # Tool depths and nominal distances are taken from the input solids above.
        known={"stair-slot":("台阶槽",[5,9]),"stack":("多级凸台",[8,6]),"shallow":("圆形型腔候选",[5])}
        info=json.loads((folder/name/"engineering.json").read_bytes())
        assert len(info["relationships"])==1
        group=info["relationships"][0]
        assert (group["type"],group["levels"])==known[name]
        for ref,value in zip(group["refs"],group["levels"]):
            assert any(ref in d["refs"] and d["value"]==value and d["label"].endswith(("深","高","跨度"))
                       for d in info["dimensions"])
        assert not book.quality["summary"]["conflicts"]
        print(name,group["type"],group["levels"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    run(parser.parse_args().folder)
