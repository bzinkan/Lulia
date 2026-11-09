#!/usr/bin/env python3
"""Render worksheet content modules to editable .docx (Word + Google Docs).

Usage: python3 wsgen_docx.py [--img-art] mod1 mod2 ...
Reuses the SAME content modules as wsgen.py. SVG diagrams (art=) are rasterized to PNG
via cairosvg; image scenes (img=) embed the assets/img PNG. Output mirrors the HTML tree
but as .docx under <OUT_DIR>. US Letter, fixed widths for Google Docs compatibility.
"""
import html as _html, importlib, io, os, re, sys, base64
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import cairosvg

TOOLS=os.path.dirname(os.path.abspath(__file__)); WORKSHEETS=os.path.dirname(TOOLS)
IMG_DIR=os.path.join(WORKSHEETS,"assets","img")
CORAL="D86C52"; SAGE="6BA08A"; TEAL="4E8C96"; MUSTARD="DAB04E"; INK="3A322C"; BROWN="9C6B4A"
TYPE_LABEL={"lesson":("Lesson Worksheet",TEAL),"review":("Review Worksheet",SAGE),
            "quiz":("Quiz",CORAL),"test":("Unit Test",BROWN)}
_cache={}

def strip_html(s):
    s=re.sub(r'<[^>]+>',' ',str(s))
    s=(s.replace('&amp;','&').replace('&lt;','<').replace('&gt;','>').replace('&middot;','·')
       .replace('&rsquo;','’').replace('&lsquo;','‘').replace('&mdash;','—').replace('&ndash;','–')
       .replace('&hellip;','…').replace('&deg;','°').replace('&#176;','°').replace('&minus;','−')
       .replace('&times;','×').replace('&divide;','÷').replace('&cent;','¢').replace('&nbsp;',' ')
       .replace('&#8722;','−').replace('&#10003;','✓').replace('&#10007;','✗'))
    return re.sub(r'\s+',' ',s).strip()

def vis_stream(vis, scale=2.0):
    """Return (BytesIO_png, width_px) for an <svg> string OR an <img base64 png> string."""
    if vis is None: return None
    key=hash(vis)
    if key in _cache:
        s,w=_cache[key]; s.seek(0); return io.BytesIO(s.getvalue()),w
    m=re.search(r'width="(\d+)"',vis); w=int(m.group(1)) if m else 200
    out=io.BytesIO()
    b64=re.search(r'data:image/png;base64,([A-Za-z0-9+/=]+)',vis)
    if b64:
        out.write(base64.b64decode(b64.group(1)))
    elif '<svg' in vis:
        safe=re.sub(r'&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);)', '&amp;', vis)
        cairosvg.svg2png(bytestring=safe.encode('utf-8'),write_to=out,output_width=int(w*scale),background_color='white')
    else:
        return None
    out.seek(0); _cache[key]=(io.BytesIO(out.getvalue()),w); return out,w

def asset_png(name):
    p=os.path.join(IMG_DIR,(name if name.endswith('.png') else name+'.png'))
    return p if os.path.exists(p) else None

def shade(cell,hexcol):
    sh=OxmlElement('w:shd'); sh.set(qn('w:val'),'clear'); sh.set(qn('w:fill'),hexcol)
    cell._tc.get_or_add_tcPr().append(sh)

def _clean_inline(s):
    """Like strip_html but preserves a single leading/trailing space."""
    lead=' ' if re.match(r'^\s', s) else ''
    trail=' ' if re.search(r'\s$', s) else ''
    return lead+strip_html(s)+trail

def add_runs(p, html_text):
    """Render simple <b> bold inside a paragraph, preserving spacing around bold."""
    parts=re.split(r'(<b>.*?</b>)', str(html_text))
    for part in parts:
        if not part: continue
        if part.startswith('<b>'):
            r=p.add_run(strip_html(part)); r.bold=True
        else:
            txt=_clean_inline(part)
            if txt: p.add_run(txt)

def band(doc, title, kicker, colhex):
    t=doc.add_table(rows=1,cols=1); t.alignment=WD_TABLE_ALIGNMENT.CENTER
    t.columns[0].width=Inches(6.5); cell=t.cell(0,0); cell.width=Inches(6.5); shade(cell,colhex)
    cell.margins_top=Pt(6)
    pk=cell.paragraphs[0]; r=pk.add_run(kicker.upper()); r.bold=True; r.font.size=Pt(8); r.font.color.rgb=RGBColor(0xFF,0xFF,0xFF)
    h=cell.add_paragraph(); rh=h.add_run(title); rh.bold=True; rh.font.size=Pt(17); rh.font.color.rgb=RGBColor(0xFF,0xFF,0xFF)
    doc.add_paragraph()

def img_para(doc, stream_w, width_in=2.2):
    if not stream_w: return
    stream,w=stream_w
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(stream, width=Inches(width_in))

def render_item(doc, n, it):
    pts=it.get("pts",1)
    p=doc.add_paragraph(); p.paragraph_format.space_before=Pt(8)
    rn=p.add_run(f"{n}.  "); rn.bold=True; rn.font.color.rgb=RGBColor(0xD8,0x6C,0x52)
    add_runs(p, it["q"])
    rp=p.add_run(f"   ({pts} pt{'s' if pts!=1 else ''})"); rp.font.size=Pt(8); rp.font.color.rgb=RGBColor(0x9c,0x8f,0x7c)
    if it.get("art"):
        vs=vis_stream(it["art"])
        if vs: img_para(doc, vs, 2.4 if '<svg' in it["art"] else 2.0)
    if it.get("img"):
        ap=asset_png(it["img"])
        if ap:
            pp=doc.add_paragraph(); pp.alignment=WD_ALIGN_PARAGRAPH.CENTER
            pp.add_run().add_picture(ap, width=Inches(it.get("imgw",210)/96.0))
    t=it["type"]
    if t=="tchoice":
        cp=doc.add_paragraph(); cp.paragraph_format.left_indent=Inches(0.3)
        cp.add_run("Choices:  ").bold=True; cp.add_run("     ".join(strip_html(o) for o in it["opts"]))
    elif t=="pchoice":
        # render each option's svg/img + label in a row of cells
        opts=it["opts"]; tbl=doc.add_table(rows=2,cols=len(opts)); tbl.alignment=WD_TABLE_ALIGNMENT.CENTER
        for i,(vis,lab) in enumerate(opts):
            c=tbl.cell(0,i); cp=c.paragraphs[0]; cp.alignment=WD_ALIGN_PARAGRAPH.CENTER
            if vis:
                vs=vis_stream(vis)
                if vs: cp.add_run().add_picture(vs[0], width=Inches(1.1))
            lc=tbl.cell(1,i).paragraphs[0]; lc.alignment=WD_ALIGN_PARAGRAPH.CENTER
            rr=lc.add_run(strip_html(lab)); rr.bold=True; rr.font.size=Pt(10)
    elif t=="yesno":
        cp=doc.add_paragraph(); cp.paragraph_format.left_indent=Inches(0.3); cp.add_run("Yes        No").bold=True
    elif t=="write":
        for _ in range(it.get("lines",1)):
            lp=doc.add_paragraph(); lp.paragraph_format.left_indent=Inches(0.3)
            lp.add_run("_"*70)
    elif t=="drawbox":
        bp=doc.add_paragraph(); bp.paragraph_format.left_indent=Inches(0.3)
        bt=doc.add_table(rows=1,cols=1); bt.cell(0,0).width=Inches(5.5)
        bt.cell(0,0).paragraphs[0].add_run("\n"*max(1,int(it.get("h",110)/40)))
        for b in bt.rows[0].cells[0]._tc.get_or_add_tcPr().iterchildren(): pass
        _box_borders(bt.cell(0,0))
    elif t=="countbox":
        cp=doc.add_paragraph(); cp.paragraph_format.left_indent=Inches(0.3); cp.add_run("Answer: [        ]")
    elif t=="match":
        left=it["left"]; right=it["right"]; rows=max(len(left),len(right))
        tbl=doc.add_table(rows=rows,cols=2); tbl.alignment=WD_TABLE_ALIGNMENT.CENTER
        for i in range(rows):
            if i<len(left):
                lv,ll=left[i]; lc=tbl.cell(i,0).paragraphs[0]
                if lv:
                    vs=vis_stream(lv)
                    if vs: lc.add_run().add_picture(vs[0], width=Inches(0.7))
                lc.add_run("  "+strip_html(ll))
            if i<len(right):
                rv,rl=right[i]; rc=tbl.cell(i,1).paragraphs[0]
                if rv:
                    vs=vis_stream(rv)
                    if vs: rc.add_run().add_picture(vs[0], width=Inches(0.7))
                rc.add_run("  "+strip_html(rl))
        for row in tbl.rows:
            for c in row.cells: _box_borders(c)
    elif t=="html":
        # parse simple tables or choice rows out of raw html
        txt=strip_html(it["html"])
        hp=doc.add_paragraph(); hp.paragraph_format.left_indent=Inches(0.3); hp.add_run(txt)
    if it.get("hint"):
        hp=doc.add_paragraph(); hp.paragraph_format.left_indent=Inches(0.3)
        rh=hp.add_run("Hint: "+strip_html(it["hint"])); rh.italic=True; rh.font.size=Pt(9); rh.font.color.rgb=RGBColor(0x4E,0x8C,0x96)

def _box_borders(cell):
    tcPr=cell._tc.get_or_add_tcPr(); borders=OxmlElement('w:tcBorders')
    for edge in ('top','left','bottom','right'):
        e=OxmlElement(f'w:{edge}'); e.set(qn('w:val'),'single'); e.set(qn('w:sz'),'8'); e.set(qn('w:color'),SAGE)
        borders.append(e)
    tcPr.append(borders)

def build_doc(mod, ws, wtype, items, codes=None):
    doc=Document()
    sec=doc.sections[0]; sec.page_width=Inches(8.5); sec.page_height=Inches(11)
    for m in ('top_margin','bottom_margin','left_margin','right_margin'): setattr(sec,m,Inches(0.9))
    st=doc.styles['Normal']; st.font.name='Arial'; st.font.size=Pt(11)
    label,colhex=TYPE_LABEL[wtype]
    band(doc, ws["title"], f"{label} · {mod.GRADE_LABEL} {mod.SUBJECT}", colhex)
    meta=doc.add_paragraph(); rm=meta.add_run((" · ".join(codes) if codes else ws["code"])); rm.font.size=Pt(9); rm.font.color.rgb=RGBColor(0x9c,0x8f,0x7c)
    nb=doc.add_paragraph(); nb.add_run("Name: ______________________      Date: ____________").font.size=Pt(10)
    if wtype=="lesson" and ws.get("intro"):
        ip=doc.add_paragraph(); ri=ip.add_run("Let's learn.  "); ri.bold=True; ri.font.color.rgb=RGBColor(0xD8,0x6C,0x52); add_runs(ip, ws["intro"])
    if wtype=="review" and ws.get("intro_review"):
        ip=doc.add_paragraph(); ri=ip.add_run("Remember.  "); ri.bold=True; ri.font.color.rgb=RGBColor(0xD8,0x6C,0x52); add_runs(ip, ws["intro_review"])
    for n,it in enumerate(items,1): render_item(doc,n,it)
    total=sum(i.get("pts",1) for i in items)
    fp=doc.add_paragraph(); rf=fp.add_run(f"Standard: {' · '.join(codes) if codes else ws['code']}  ·  {total} pts  ·  Accommodation: On-level")
    rf.font.size=Pt(8); rf.font.color.rgb=RGBColor(0x9c,0x8f,0x7c)
    # answer key on new page
    doc.add_page_break()
    kp=doc.add_paragraph(); rk=kp.add_run("Answer Key — "+ws["title"]); rk.bold=True; rk.font.size=Pt(15); rk.font.color.rgb=RGBColor(0x9C,0x6B,0x4A)
    for n,it in enumerate(items,1):
        ap=doc.add_paragraph(); ap.paragraph_format.space_before=Pt(2)
        rn=ap.add_run(f"{n}. "); rn.bold=True; ap.add_run(strip_html(it.get("ans","(open response)")))
    if ws.get("notes"):
        tp=doc.add_paragraph(); tn=tp.add_run("Teacher notes. "); tn.bold=True; tn.font.color.rgb=RGBColor(0x4E,0x8C,0x96)
        tp.add_run(strip_html(ws["notes"]))
    return doc

def run(modnames, img_art=False):
    sys.path.insert(0,TOOLS)
    if img_art:
        import img_overrides; img_overrides.apply()
    written=0
    for name in modnames:
        mod=importlib.import_module(name)
        outdir=os.path.join(WORKSHEETS, mod.OUT_DIR); os.makedirs(outdir,exist_ok=True)
        for ws in mod.W:
            for wtype in ("lesson","review","quiz"):
                doc=build_doc(mod,ws,wtype,ws[f"items_{wtype}"])
                doc.save(os.path.join(outdir,f'{ws["code"]}__{wtype}.docx')); written+=1
        for t in getattr(mod,"TESTS",[]):
            tdir=os.path.join(outdir,"_unit-tests"); os.makedirs(tdir,exist_ok=True)
            wsx={"code":t["codes"][0],"domain":t["domain"],"title":t["title"],"notes":t.get("notes")}
            doc=build_doc(mod,wsx,"test",t["items"],codes=t["codes"])
            doc.save(os.path.join(tdir,f'{t["slug"]}__test.docx')); written+=1
        print(f"{name}: ok")
    print(f"wrote {written} docx files")

if __name__=="__main__":
    args=sys.argv[1:]; ia="--img-art" in args; mods=[a for a in args if not a.startswith("--")]
    if not mods: print(__doc__); sys.exit(1)
    run(mods, img_art=ia)
