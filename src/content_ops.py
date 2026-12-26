"""Offline text and image operations in unrotated PDF coordinates."""
import difflib
import math
import os
import re
import zipfile
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

import pymupdf as pdf

HERE = Path(__file__).resolve().parent
STYLES = {"Helvetica": ("helv", "hebo", "heit", "hebi"),
          "Times": ("tiro", "tibo", "tiit", "tibi"),
          "Courier": ("cour", "cobo", "coit", "cobi")}


def spans(page):
    result = []
    for block in page.get_text("dict", flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            for s in line["spans"]:
                if not s["text"].strip():
                    continue
                s["scan"] = s["font"].lower().startswith("glyphless") or s.get("alpha")==0
                s["direction"] = line["dir"]
                s["family"] = ("Helvetica" if s["scan"] else "Courier" if s["flags"] & 8
                               else "Times" if s["flags"] & 4 else "Helvetica")
                s["bold"] = bool(s["flags"] & 16)
                s["italic"] = bool(s["flags"] & 2)
                result.append(s)
    return result


def locate(items, point):
    candidates = [s for s in items if point in pdf.Rect(s["bbox"])]
    return min(candidates, key=lambda s: abs(pdf.Rect(s["bbox"]).y0+pdf.Rect(s["bbox"]).y1-2*point.y),
               default=None)


def font_for(text, family, bold, italic):
    i = int(bold) + 2*int(italic)
    if all(32 <= ord(c) <= 255 for c in text):
        code = STYLES[family][i]
        return pdf.Font(code), {"fontname": code}
    filename = ("arial", "arialbd", "ariali", "arialbi")[i] + ".ttf"
    fonts = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts"
    for file in [filename, "Nirmala.ttf", "seguisym.ttf"]:
        path = fonts / file
        if path.exists():
            font = pdf.Font(fontfile=str(path))
            if all(font.has_glyph(ord(c)) for c in text):
                return font, {"fontname": "CX"+path.stem, "fontfile": str(path)}
    raise ValueError("This text needs a font that is unavailable. The document has not been changed.")


def put_text(page, point, text, size, color, family="Helvetica", bold=False, italic=False,
             width=None, rotation=0):
    if not text.strip():
        return
    if not math.isfinite(size) or not 1 <= size <= 600:
        raise ValueError("Choose a font size from 1 to 600 pt.")
    if any(c in text for c in '\n\r\t'):
        raise ValueError("Edit one line at a time.")
    font, options = font_for(text, family, bold, italic)
    if width is not None:
        natural = font.text_length(text, fontsize=size)
        size *= min(1, width / max(0.1, natural))
        if size < 2:
            raise ValueError("Text does not fit. Shorten it or use Add text.")
    page.insert_text(point, text, fontsize=size, color=color, rotate=rotation, **options)


def check_page(page):
    if next(page.annots(types=[pdf.PDF_ANNOT_REDACT]), None) is not None:
        raise ValueError("This page has pending redactions. Resolve them before editing its contents.")


def change_runs(page, updates):
    """Remove only targeted text and reinsert once per run. Caller owns a disposable working copy."""
    check_page(page)
    old = spans(page)
    edits = []
    for s, value, opts in updates:
        if s["direction"][0] < .9999:
            raise ValueError("This line is angled or vertical. Only horizontal text can be replaced.")
        r = pdf.Rect(s["bbox"])
        if r.is_empty:
            raise ValueError("The text area has no width.")
        mid = (r.y0 + r.y1) / 2
        mask = pdf.Rect(r.x0+.01, mid-r.height*.08, r.x1-.01, mid+r.height*.08)
        if s["scan"]:
            mask = r + (-.35,-.35,.35,.35)
        if any(w.rect.intersects(mask) for w in page.widgets()):
            raise ValueError("Use Select and click the form field to fill it.")
        for other in old:
            if other["bbox"] != s["bbox"] and mask.intersects(pdf.Rect(other["bbox"])):
                raise ValueError("This text overlaps another text layer. The edit was cancelled to avoid removing it.")
        page.add_redact_annot(mask, fill=(1,1,1) if s["scan"] else False, cross_out=False)
        point = pdf.Point(s["origin"])
        width = r.x1-point.x
        if opts.get("extend"):
            width = min([pdf.Rect(o["bbox"]).x0-1 for o in old if o["bbox"][0]>=r.x1-.1
                         and o["bbox"][1]<mid<o["bbox"][3]]+[page.cropbox.width-2])-point.x
        edits.append((s, value, opts, point, width))
    links = page.get_links()
    page.apply_redactions(images=2 if any(s["scan"] for s,_,_ in updates) else 0, graphics=0)
    if len(page.get_links()) != len(links):
        raise ValueError("This edit would remove a link. No changes were made.")
    expected = Counter("".join(s["text"] for s in old if s["bbox"] not in {e[0]["bbox"] for e in edits}))
    actual = Counter("".join(s["text"] for s in spans(page)))
    if {k:v for k,v in expected.items() if not k.isspace()} != {k:v for k,v in actual.items() if not k.isspace()}:
        raise ValueError("The original text could not be isolated without changing nearby characters.")
    for s,value,opts,point,width in edits:
        rgb = pdf.sRGB_to_rgb(opts.get("color", s["color"]))
        put_text(page,point,value,opts.get("size",s["size"]),tuple(c/255 for c in rgb),
                 opts.get("family",s["family"]),opts.get("bold",s["bold"]),
                 opts.get("italic",s["italic"]),width)


def ocr(page):
    """Keep the scan and add a searchable, invisible English text layer."""
    if page.get_text().strip():
        return 0
    dpi = min(240, int(72*(16_000_000/max(1,page.rect.get_area()))**.5))
    if dpi < 60:
        raise ValueError("The scan is too large. Crop or reduce the page before OCR.")
    tp = page.get_textpage_ocr(full=True, dpi=dpi, language="eng", tessdata=str(HERE))
    words = page.get_text("words", textpage=tp)
    for x0,y0,x1,y1,word,*_ in words:
        size = max(1,(y1-y0)/1.3)
        w = pdf.get_text_length(word,fontsize=size)
        pt = pdf.Point(x0,y1-size*.24)
        if w>0 and x1>x0:
            page.insert_text(pt,word,fontsize=size,render_mode=3,
                             morph=(pt,pdf.Matrix((x1-x0)/w,1)))
    return len(words)


def text_export(doc, path):
    pages = [page.get_text(sort=True) for page in doc]
    if not any(x.strip() for x in pages):
        raise ValueError("No text found. Run OCR on the scanned pages first.")
    if str(path).lower().endswith(".txt"):
        Path(path).write_text("\n\f\n".join(pages),encoding="utf-8")
        return
    paras = []
    for i,text in enumerate(pages):
        if i:
            paras.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        for ln in text.splitlines():
            safe = escape(re.sub(r'[\x00-\x1f]', ' ', ln))
            paras.append('<w:p><w:r><w:t xml:space="preserve">'+safe+'</w:t></w:r></w:p>')
    with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels",'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml",'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+''.join(paras)+'</w:body></w:document>')


def compare(doc, other, path):
    def lines(d):
        return [s for p in d for s in [f"--- Page {p.number+1} ---"]+p.get_text(sort=True).splitlines()]
    if not all(any(p.get_text().strip() for p in d) for d in (doc,other)):
        raise ValueError("Both documents need readable text. Try OCR first.")
    a,b = lines(doc),lines(other)
    report = difflib.HtmlDiff(wrapcolumn=66).make_file(a,b,"Current PDF","Compared PDF",context=True,numlines=3)
    report = report.replace('<body>', '<body><h2>ConceptX PDFDrop · Text comparison</h2><p>'+
                            ('No text differences.' if a==b else 'Changed text and surrounding lines.')+
                            ' Images and layout are not compared.</p>')
    Path(path).write_text(report, encoding="utf-8")
