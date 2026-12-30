"""Generate a one-project editable Chinese PRD from three authored sections."""
import argparse
import json
from pathlib import Path
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH

def main():
    p=argparse.ArgumentParser()
    p.add_argument("project",type=Path)
    p.add_argument("text",type=Path)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    f=args.project.resolve(strict=True)
    if f.suffix.lower()!=".kicad_pro":
        p.error("需要 .kicad_pro")
    data=json.loads(args.text.read_text("utf-8-sig"))
    headings=["方案简述","工作原理","应用场景"]
    if set(data)!=set(headings) or any(not isinstance(t,str) or not t.strip() for t in data.values()):
        p.error("请提供完整的三段正文")
    title=f.stem+" 产品需求"
    dest=args.out/(title+".docx")
    doc=Document()
    doc.core_properties.title=title
    doc.core_properties.author=""
    doc.core_properties.subject=f.stem
    expected=[]
    def add(text,style,pt,bold,above,below):
        expected.append(text)
        para=doc.add_paragraph(style=style)
        para.alignment=WD_ALIGN_PARAGRAPH.CENTER if style=="Title" else WD_ALIGN_PARAGRAPH.LEFT
        pf=para.paragraph_format
        pf.space_before=Pt(above)
        pf.space_after=Pt(below)
        pf.keep_with_next=bold
        pf.line_spacing=1.35
        run=para.add_run(text)
        run.font.name="Times New Roman"
        run.font.size=Pt(pt)
        run.bold=bold
        from docx.shared import RGBColor
        run.font.color.rgb=RGBColor(0,0,0)
        run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"),"黑体" if bold else "宋体")
    add(title,"Normal",16,True,0,12)
    doc.paragraphs[0].alignment=WD_ALIGN_PARAGRAPH.CENTER
    for heading in headings:
        add("【"+heading+"】","Normal",11,True,10,2)
        add(data[heading].strip(),"Normal",10.5,False,0,0)
    with dest.open("xb") as stream:
        doc.save(stream)
    if [p.text for p in Document(dest).paragraphs]!=expected:
        raise ValueError("Word 回读失败")
    print(dest)

if __name__=="__main__":
    main()

