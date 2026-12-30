"""KiCad 9 PCB -> three independent millimetre DXF migration targets."""
import argparse
import hashlib
import json
import math
import tempfile
from pathlib import Path

import ezdxf
from ezdxf import bbox
import pcbnew as k
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

COLORS = dict(EdgeCuts=7, Top=1, Bottom=5, Via=2, TopPlaceBan=3,
              BottomPlaceBan=6, TopRouteBan=30, BottomRouteBan=140,
              TopHeightLimit=90, BottomHeightLimit=200)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def xy(p):
    return p.x / 1e6, -p.y / 1e6


def points(chain):
    return [xy(chain.CPoint(i)) for i in range(chain.PointCount())]


def bounds(item):
    r = item.GetBoundingBox(False, False) if isinstance(item, k.FOOTPRINT) else item.GetBoundingBox()
    return box(*xy(r.GetPosition()), *xy(r.GetEnd()))


def circle_or_slot(p):
    x, y = xy(p.GetPosition())
    w, h = p.GetDrillSizeX()/1e6, p.GetDrillSizeY()/1e6
    radius = min(w, h)/2
    check(radius > 0, "Invalid mechanical drill")
    if w == h:
        return Point(x, y).buffer(radius, 64), ((x, y), radius)
    d = abs(w-h)/2
    angle = math.radians(p.GetOrientationDegrees() + (90 if h > w else 0))
    dx, dy = d*math.cos(angle), d*math.sin(angle)
    slot = LineString([(x-dx,y-dy),(x+dx,y+dy)]).buffer(radius, 64)
    return slot, None


def silk(t):
    layer = k.B_SilkS if t.IsFlipped() else k.F_SilkS
    paths = []
    for g in t.GraphicalItems():
        if g.GetLayer() != layer or g.GetClass() in ("PCB_TEXT", "PCB_FIELD"):
            continue
        if not isinstance(g, k.PCB_SHAPE):
            return []
        kind = g.GetShape()
        if kind == k.SHAPE_T_SEGMENT:
            paths.append(([xy(g.GetStart()),xy(g.GetEnd())], False))
        elif kind == k.SHAPE_T_RECT:
            paths.append(([xy(p) for p in g.GetRectCorners()], True))
        elif kind == k.SHAPE_T_POLY:
            q = g.GetPolyShape()
            for i in range(q.OutlineCount()):
                paths.append((points(q.Outline(i)), True))
                paths.extend((points(q.Hole(i,j)), True) for j in range(q.HoleCount(i)))
        elif kind in (k.SHAPE_T_CIRCLE, k.SHAPE_T_ARC):
            x,y = xy(g.GetCenter())
            r = g.GetRadius()/1e6
            if r <= 0:
                return []
            full = kind == k.SHAPE_T_CIRCLE
            u,v = xy(g.GetStart())
            start = 0 if full else math.atan2(v-y,u-x)
            sweep = 2*math.pi if full else -math.radians(g.GetArcAngle().AsDegrees())
            n = max(12, math.ceil(abs(sweep)/min(.13,math.sqrt(.04/r))))
            line = [(x+r*math.cos(start+sweep*i/n),y+r*math.sin(start+sweep*i/n))
                    for i in range(n if full else n+1)]
            if not full:
                line[0],line[-1] = xy(g.GetStart()),xy(g.GetEnd())
            paths.append((line,full))
        else:
            return []
    return paths


def connected(paths):
    if not paths:
        return False
    lines = [LineString(ps+[ps[0]] if closed else ps) for ps,closed in paths]
    return all(g.length > 0 for g in lines) and unary_union([g.buffer(.00001) for g in lines]).geom_type == "Polygon"


def outline(b):
    q = k.SHAPE_POLY_SET()
    check(b.GetBoardPolygonOutlines(q) and q.OutlineCount()==1,
          "Need a single closed PCB, inspect Edge.Cuts")
    outer = Polygon(points(q.Outline(0)))
    holes = [Polygon(points(q.Hole(0,j))) for j in range(q.HoleCount(0))]
    check(outer.is_valid and outer.area>0, "Invalid outline")
    return outer,holes


def poly(ms, layer, pts, closed=True):
    if layer not in ms.doc.layers:
        ms.doc.layers.add(layer,color=COLORS[layer])
    ms.add_lwpolyline(pts, close=closed, dxfattribs={"layer": layer})


def target(b, outer, cutouts, plan, number, filename):
    check(not set(plan)-{"edge","fixed","move","zones"}, "Unknown plan fields")
    x,y,X,Y = outer.bounds
    step = max(.5,min(3,min(X-x,Y-y)*.05))
    if "edge" in plan:
        edge = Polygon(plan["edge"])
    elif number == 1:
        edge = outer
    else:
        edge = outer.buffer(step*(number-1),16,join_style="round" if number==2 else "bevel")
    check(edge.geom_type=="Polygon" and edge.is_valid and edge.area>0 and not edge.interiors,
          "Invalid target edge or additional internal loops")
    doc = ezdxf.new("R2018", units=4)
    ms = doc.modelspace()
    poly(ms,"EdgeCuts",list(edge.exterior.coords)[:-1])
    components = list(b.GetFootprints())
    refs = [t.GetReference() for t in components]
    move = plan.get("move",{})
    fixed = plan.get("fixed")
    check(isinstance(move,dict),"Invalid move map")
    if fixed is not None:
        check(isinstance(fixed,list) and len(set(fixed))==len(fixed), "Invalid fixed list")
    for ref in set(move)|set(fixed or []):
        check(refs.count(ref)==1, f"Missing/ambiguous reference {ref}")
    check(fixed is None or set(move)<=set(fixed), "Moved parts must be fixed")
    holes = [(h,None) for h in cutouts]
    owners = []
    candidates = []
    for index,t in enumerate(components):
        ref = t.GetReference()
        side = "Bottom" if t.IsFlipped() else "Top"
        dx,dy = move.get(ref,(0,0))
        rect = affinity.translate(bounds(t),dx,dy)
        pads = list(t.Pads())
        for p in pads:
            # A plated mounting pad and its stitching vias are electrical pads.
            if p.GetAttribute()==k.PAD_ATTRIB_NPTH:
                h,c = circle_or_slot(p)
                if c:
                    c = ((c[0][0]+dx,c[0][1]+dy),c[1])
                owners.append((affinity.translate(h,dx,dy),index))
                holes.append((affinity.translate(h,dx,dy),c))
        explicit = ref in move or (fixed is not None and ref in fixed)
        if not explicit and (fixed is not None or not pads or not any(
                p.GetAttribute()!=k.PAD_ATTRIB_NPTH for p in pads)):
            continue
        paths = silk(t)
        eligible = connected(paths) and edge.covers(rect) and not any(
            rect.intersects(h) for h in cutouts)
        if explicit:
            check(eligible,f"{ref}: check connected silk, board edge or cutout")
        if eligible:
            through = any(p.HasDrilledHole() for p in pads)
            candidates.append((explicit,rect.area,index,ref,side,rect,paths,dx,dy,through))
    drawn = []
    for h,c in holes:
        check(h.is_valid and edge.contains_properly(h),"Hole outside or touching edge")
        if any(h.equals_exact(other,1e-5) or h.equals(other) for other in drawn):
            continue
        check(not any(h.intersects(other) for other in drawn),"Overlapping holes")
        drawn.append(h)
        if c:
            if "Via" not in doc.layers:
                doc.layers.add("Via",color=COLORS["Via"])
            ms.add_circle(*c,dxfattribs={"layer":"Via"})
        else:
            poly(ms,"Via",list(h.exterior.coords)[:-1])
    bans = []
    for zone in plan.get("zones",[]):
        layer = zone["layer"]
        check(layer in COLORS and layer.endswith(("Ban","Limit")), "Invalid zone layer")
        limit = layer.endswith("Limit")
        check(set(zone) in ({"layer","rect","refs"},) if limit else
              set(zone) in ({"layer","rect"},{"layer","circle"}), "Invalid zone fields")
        if "rect" in zone:
            x1,y1,x2,y2 = zone["rect"]
            check(x1<x2 and y1<y2, "Invalid rectangle")
            region = box(x1,y1,x2,y2)
            poly(ms,layer,list(region.exterior.coords)[:-1])
        else:
            cx,cy,r = zone["circle"]
            check(r>0,"Invalid circle")
            region = Point(cx,cy).buffer(r,64)
            if layer not in doc.layers:
                doc.layers.add(layer,color=COLORS[layer])
            ms.add_circle((cx,cy),r,dxfattribs={"layer":layer})
        check(edge.covers(region) and not any(region.intersects(h) for h in drawn),
              "Zone outside board or intersects a hole")
        banned = zone.get("refs",[])
        if limit:
            check(isinstance(banned,list) and banned and len(set(banned))==len(banned)
                  and all(refs.count(v)==1 and v and not any(ch in v for ch in ";\n\r") for v in banned),
                  "Invalid height refs")
            check(not any(region.intersects(z) for l,z,_ in bans if l==layer),"Height limits overlap")
            text = ";".join(banned)
            height = min(1.5,(y2-y1)*.35,(x2-x1)/((len(text)+1)*2))
            e = ms.add_text(text,height=height,dxfattribs={"layer":layer})
            e.set_placement(((x1+x2)/2,(y1+y2)/2),align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
            ext = bbox.extents([e])
            check(region.contains_properly(box(ext.extmin.x,ext.extmin.y,ext.extmax.x,ext.extmax.y)), "Height text overflow")
        bans.append((layer,region,banned))
    selected = []
    for explicit,area,index,ref,side,rect,paths,dx,dy,through in sorted(
            candidates,key=lambda item:(not item[0],-item[1],item[2])):
        if not explicit and len(selected)>=5:
            continue
        blocked = any((side==s or through or th) and rect.intersects(g)
                      for _,s,g,th in selected)
        blocked |= any(rect.intersects(z) and (
            (layer.endswith("PlaceBan") and (layer.startswith(side) or through)) or
            (layer==side+"HeightLimit" and ref in banned)) for layer,z,banned in bans)
        blocked |= any(rect.intersects(h) and owner!=index for h,owner in owners)
        if blocked:
            check(not explicit, f"Fixed placement conflict: {ref}")
            continue
        for ps,closed in paths:
            poly(ms,side,[(u+dx,v+dy) for u,v in ps],closed)
        selected.append((ref,side,rect,through))
    doc.saveas(filename)
    test = ezdxf.readfile(filename)
    audit = test.audit()
    check(not audit.errors and not audit.fixes and test.units==4, "DXF audit failed")
    entities = list(test.modelspace())
    check(all(e.dxf.layer in COLORS for e in entities),"Unexpected layer")
    boundaries = [e for e in entities if e.dxf.layer=="EdgeCuts"]
    check(len(boundaries)==1 and boundaries[0].closed,"Unclosed edge")
    actual = Polygon(boundaries[0].get_points("xy"))
    check(actual.is_valid and actual.equals_exact(edge,.000001),"Edge roundtrip failed")
    for layer,zone,banned in bans:
        if banned:
            matches = [e.dxf.text for e in entities if e.dxf.layer==layer and e.dxftype()=="TEXT"
                       and zone.contains(Point(e.dxf.insert.x,e.dxf.insert.y))]
            check(matches==[";".join(banned)],"Invalid limit text")
    print(filename.name, round(actual.area,3), "mm2", len(drawn),"holes",
          [(ref,s) for ref,s,_,_ in selected] or "WARNING: no connected fixed silk",
          sorted({e.dxf.layer for e in entities}))
    return actual, [(r,s,g.bounds) for r,s,g,_ in selected], bans


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pcb",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--plans",type=Path)
    args = parser.parse_args()
    src = args.pcb.resolve(strict=True)
    check(src.suffix.lower()==".kicad_pcb", "Expected .kicad_pcb")
    digest = hashlib.sha256(src.read_bytes()).digest()
    b = k.LoadBoard(str(src))
    outer,holes = outline(b)
    plans = json.loads(args.plans.read_text("utf-8-sig")) if args.plans else [{},{},{}]
    check(isinstance(plans,list) and len(plans)==3 and all(isinstance(p,dict) for p in plans),
          "Expected a list of three plans")
    args.out.mkdir(parents=True,exist_ok=True)
    targets = [args.out/(src.stem+str(i)+".dxf") for i in range(1,4)]
    check(not any(t.exists() for t in targets),"Use an empty staging directory")
    with tempfile.TemporaryDirectory() as folder:
        seen = []
        for i,(plan,t) in enumerate(zip(plans,targets),1):
            shape,parts,bans = target(b,outer,holes,plan,i,Path(folder)/t.name)
            for old,prior,regions in seen:
                check(not (old.equals(shape) and sorted(prior)==sorted(parts) and regions==bans),
                      "Duplicate migration target")
            seen.append((shape,parts,bans))
        check(hashlib.sha256(src.read_bytes()).digest()==digest,"Source changed")
        for t in targets:
            with t.open("xb") as fp:
                fp.write((Path(folder)/t.name).read_bytes())


if __name__=="__main__":
    main()

