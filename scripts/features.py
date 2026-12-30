"""Read one final PCB, measure it and optionally build a validated case label."""
import argparse
import bisect
import json
import math
from pathlib import Path

TYPES = "消费电子 计算机及电脑外设 通信及网络设备 智能家居及物联网 工业控制 汽车电子 医疗及健康电子 电源及能源设备 仪器仪表及测试设备 安防及监控设备 其他".split()
SIGNALS = "bus differential length_matching special_clock high_speed rf".split()
SCENES = "fpc irregular_board high_density high_voltage".split()
THRESHOLDS = ((30,60,120,250),(40,80,160,320),(100,250,500,1000),(10,25,50,100),(2,4,6,8))

def score(count, nets, pads, area, layers):
    values = (count, nets, pads, pads*100/area, layers)
    points = [1+bisect.bisect_left(t,v) for t,v in zip(THRESHOLDS,values)]
    hundredths = sum(x*y for x,y in zip(points,(20,25,20,25,10)))
    result = dict(zip("component_score net_score pad_score pad_density_score layer_score".split(),points))
    result.update(total_score=hundredths/100, level=1+bisect.bisect_left((180,260,340,420),hundredths))
    return result

def outline(a,b):
    poly = a.SHAPE_POLY_SET()
    if not b.GetBoardPolygonOutlines(poly):
        raise ValueError("板框未闭合或无法构造，请检查 Edge.Cuts")
    approx = poly.Area()/1e12
    if not math.isfinite(approx) or approx<=0:
        raise ValueError("板框面积无效")
    # For a single closed path of lines and arcs, integrate the arc segments exactly.
    # Use KiCad's polygon with holes for compound paths, rectangles and cutouts.
    shapes = [g for g in b.GetDrawings() if g.GetLayer()==a.Edge_Cuts]
    fallback = (approx,"KiCad polygon")
    if not shapes or len(shapes)>1500 or any(not hasattr(g,"GetShape") or g.GetShape() not in (a.SHAPE_T_SEGMENT,a.SHAPE_T_ARC) for g in shapes):
        return fallback
    if any(g.GetLayer()==a.Edge_Cuts for f in b.GetFootprints() for g in f.GraphicalItems()):
        return fallback
    def xy(p):
        return (p.x/1e6,p.y/1e6)
    edges=[]
    for g in shapes:
        extra=0
        if g.GetShape()==a.SHAPE_T_ARC:
            theta=math.radians(g.GetArcAngle().AsDegrees())
            extra=(g.GetRadius()/1e6)**2*(theta-math.sin(theta))
        edges.append((xy(g.GetStart()),xy(g.GetEnd()),extra))
    start=pos=edges[0][0]
    acc=0
    while edges:
        dist,k,j=min((math.dist(pos,t[j]),k,j) for k,t in enumerate(edges) for j in range(2))
        if dist>0.00001:
            return fallback
        t=edges.pop(k)
        z=t[1-j]
        acc+=pos[0]*z[1]-pos[1]*z[0]+t[2]*(1-2*j)
        pos=z
        if pos==start and edges:
            return fallback
    exact=abs(acc)/2
    if pos!=start or abs(exact-approx)>max(.2,approx*.001):
        return fallback
    return exact,"line/arc integral"

def measure(path):
    import pcbnew as a
    b=a.LoadBoard(str(path))
    area,method=outline(a,b)
    count=len(b.GetFootprints())
    nets=sum(1 for code in b.GetNetsByNetcode().keys() if int(code)!=0)
    pads=len(b.GetPads())
    layers=b.GetCopperLayerCount()
    if round(area,2)<=0:
        raise ValueError("板框过小，请人工复核")
    print("Area method",method,"mm²",area,"pad/cm²",pads*100/area)
    return (dict(component_count=count,net_count=nets,pad_count=pads,pcb_area_mm2=round(area,2),pcb_layers=layers),
            score(count,nets,pads,area,layers))

def build(name,m,c,info):
    if set(info)!={"product_type","special_signals","special_scenarios"} or info["product_type"] not in TYPES:
        raise ValueError("检查产品类型和输入结构")
    for key,keys in (("special_signals",SIGNALS),("special_scenarios",SCENES)):
        data=info[key]
        if set(data)!=set(keys) or not all(type(data[k]) is bool for k in keys):
            raise ValueError("请逐项判断 "+key+" 并使用布尔值")
    return dict(case_name=name,product_type=info["product_type"],basic_metrics=m,complexity=c,
                special_signals={k:info["special_signals"][k] for k in SIGNALS},
                special_scenarios={k:info["special_scenarios"][k] for k in SCENES})

def main():
    p=argparse.ArgumentParser()
    p.add_argument("project",type=Path)
    p.add_argument("--board",type=Path)
    p.add_argument("--labels",type=Path)
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    f=args.project.resolve(strict=True)
    if f.suffix.lower()!=".kicad_pro":
        p.error("需要 .kicad_pro")
    m,c=measure((args.board or f.with_suffix(".kicad_pcb")).resolve(strict=True))
    print(m,c)
    if not args.labels and not args.out:
        return
    if not args.labels or not args.out:
        p.error("--labels 和 --out 需同时使用")
    result=build(f.stem,m,c,json.loads(args.labels.read_text("utf-8-sig")))
    text=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
    t=c["total_score"]
    text=text.replace(f'"total_score": {t},',f'"total_score": {t:.2f},')
    dest=args.out/(f.stem+" 特征标注规范.json")
    with dest.open("x",encoding="utf8") as stream:
        stream.write(text+"\n")
    if json.loads(dest.read_text("utf8"))!=result:
        raise ValueError("JSON 回读失败")
    print(dest)

if __name__=="__main__":
    main()

