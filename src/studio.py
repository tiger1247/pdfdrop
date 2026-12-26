"""ConceptX PDFDrop editing actions. Changes are staged in a copy before entering undo history."""
import os
import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, colorchooser, simpledialog, ttk

import pymupdf as pdf
import core
import content_ops as ops
import pdfops


class RunDialog(simpledialog.Dialog):
    def __init__(self, editor, run):
        self.run = run
        self.rgb = run["color"]
        super().__init__(editor, "Edit existing text · ConceptX PDFDrop")

    def body(self, frame):
        r = self.run
        ttk.Label(frame, text="Edit existing text",style="Title.TLabel").pack(anchor="w",pady=6)
        ttk.Label(frame,text=f"Source font: {r['font']}    •    {r['size']:.1f} pt",style="Sub.TLabel").pack(anchor="w")
        self.value = ttk.Entry(frame,width=57,font=("Segoe UI",12))
        self.value.pack(fill="x",pady=12)
        self.value.insert(0,r["text"])
        self.value.selection_range(0,"end")
        row = ttk.Frame(frame)
        row.pack(fill="x")
        self.family = ttk.Combobox(row,values=list(ops.STYLES),state="readonly",width=12)
        self.family.set(r["family"])
        self.family.pack(side="left")
        self.size = ttk.Spinbox(row,from_=1,to=600,width=6)
        self.size.set(str(round(r["size"],2)))
        self.size.pack(side="left",padx=8)
        self.bold = tk.BooleanVar(value=r["bold"])
        self.italic = tk.BooleanVar(value=r["italic"])
        for title, v in (("Bold",self.bold),("Italic",self.italic)):
            ttk.Checkbutton(row,text=title,variable=v).pack(side="left",padx=4)
        self.color = tk.Button(row,bg=f"#{self.rgb:06x}",width=4,command=self.pick)
        self.color.pack(side="left",padx=6)
        self.extend = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame,text="Allow more width up to the next text or page edge",
                        variable=self.extend).pack(anchor="w",pady=(12,4))
        ttk.Label(frame,wraplength=475,justify="left",text=(
            "Scan: editing clears the image under this OCR word with white. Check the result before saving."
            if r["scan"] else "Edits use the selected font and shrink to fit. Clear the field to delete this text. "
            "Use Undo if the replacement needs adjustment."),style="Sub.TLabel").pack(anchor="w")
        return self.value

    def pick(self):
        c = colorchooser.askcolor(parent=self,color=f"#{self.rgb:06x}")[1]
        if c:
            self.rgb=int(c[1:],16)
            self.color.configure(bg=c)

    def validate(self):
        try:
            size=float(self.size.get())
            if not 1 <= size <= 600:
                raise ValueError()
        except ValueError:
            messagebox.showerror("Font size","Enter a number from 1 to 600.",parent=self)
            return False
        self.result = self.value.get(),dict(size=size,color=self.rgb,bold=self.bold.get(),
            italic=self.italic.get(),family=self.family.get(),extend=self.extend.get())
        return True


class Studio:
    def brand(self, parent):
        from PIL import Image, ImageTk
        with Image.open(Path(__file__).with_name("conceptx.jpg")) as im:
            self.logo = ImageTk.PhotoImage(im.crop((0,330,1024,694)).resize((int(92*self.k),int(33*self.k))))
        ttk.Label(parent,image=self.logo).pack(side="left",padx=(0,9))

    def studio_bar(self, parent):
        self.brand(parent)
        for name,choices in [
            ("Document", [("Save a copy…",lambda:self.save(ask=True)),("Document details…",self.details),
              ("Edit metadata…",self.metadata),("Compare text with another PDF…",lambda:self.export("compare")),
              ("Export to Word (text)…",lambda:self.export("docx")),("Export plain text…",lambda:self.export("txt")),
              ("Extract embedded images…",lambda:self.export("pictures"))]),
            ("Pages", [("Go to page…",self.jump),("Duplicate page",self.duplicate),
              ("Crop by dragging",lambda:self.set_tool("crop")),("Reset crop",self.uncrop),
              ("Add bookmark…",self.bookmark),("Browse bookmarks…",self.outline),("Insert pages…",self.add_from_file),
              ("Delete page",self.delete_page)]),
            ("Markup",[(title,lambda k=key:self.set_tool(k)) for key,title in [
              ("underline","Underline"),("strike","Strike through"),("box","Rectangle"),
              ("note","Sticky note"),("link","Add web link"),("picture","Replace or remove image"),
              ("black","Redact area in black")]])]:
            menu=ttk.Menubutton(parent,text=name)
            popup=tk.Menu(menu,tearoff=False)
            for title,command in choices:
                popup.add_command(label=title,command=command)
            menu.configure(menu=popup)
            menu.pack(side="left",padx=2)
        ttk.Button(parent,text="Find / replace",command=self.search).pack(side="left",padx=4)
        ttk.Button(parent,text="OCR",width=5,command=self.recognize).pack(side="left")

    def apply_change(self, fn, caption, target=None):
        self._commit_text()
        if not self.doc:
            return False
        work=None
        try:
            before=self._snapshot(True)
            work=pdf.open("pdf",before["doc"])
            fn(work)
        except Exception as exc:
            if work is not None:
                work.close()
            messagebox.showerror(core.APP_NAME,str(exc),parent=self)
            return False
        self.undo_stack.append(before)
        self.trim_history()
        self.redo_stack.clear()
        self.doc=work
        self._drag=self.sel=None
        scroll=self.cv.yview()[0]
        if target is not None:
            self.page=target
        self.mark()
        self.render_thumbs()
        self.goto(self.page)
        if target is None:
            self.cv.yview_moveto(scroll)
        self.set_status(caption+"   •   Ctrl+Z to undo")
        return True

    def page_runs(self):
        key=(self.doc,self.page)
        if getattr(self,"_runs_key",None)!=key:
            self._runs_key=key
            self._runs=ops.spans(self.doc[self.page])
        return self._runs

    def at_text(self,x,y):
        page=self.doc[self.page]
        return ops.locate(self.page_runs(),pdf.Point(x,y)*page.derotation_matrix)

    def show_run(self,run,scroll=False):
        self.cv.delete("run")
        if not run:
            return
        r=pdf.Rect(run["bbox"])*self.doc[self.page].rotation_matrix
        x,y=self.to_cv(r.x0,r.y0)
        u,v=self.to_cv(r.x1,r.y1)
        self.cv.create_rectangle(x-2,y-2,u+2,v+2,outline="#c000ad",width=2,tags="run")
        if scroll:
            w,h=self.page_size()
            self.cv.yview_moveto(max(0,(y-self.cv.winfo_height()*.36)/(h*self.zoom+40)))
            self.cv.xview_moveto(max(0,(x-self.cv.winfo_width()*.20)/(w*self.zoom+40)))

    def edit_run(self, run):
        if run is None:
            if not self.page_runs():
                if messagebox.askyesno("Scanned page","No selectable text found. Run offline English OCR on this page?",parent=self):
                    self.recognize(True)
            else:
                self.set_status("Click directly on the letters inside an outlined text area.")
            return
        self._drag=None
        self.show_run(run)
        try:
            result=RunDialog(self,run).result
            if result:
                value,opts=result
                if value==run["text"] and all(opts[k]==run[k] for k in ("color","family","bold","italic")) and abs(opts["size"]-run["size"])<.006:
                    return
                self.apply_change(lambda d:ops.change_runs(d[self.page],[(run,value,opts)]),"Updated PDF text")
        finally:
            self.cv.delete("run")

    def recognize(self, current=False):
        self._commit_text()
        if not current:
            answer=messagebox.askyesnocancel("Offline English OCR",
                "Recognize all image-only pages?\n\nYes: entire document\nNo: current page only\n\n"
                "Pages containing selectable text will be skipped. Verify OCR results before editing.",parent=self)
            if answer is None:
                return
            current=not answer
        pages=[self.page] if current else range(len(self.doc))
        count=0
        def edit(d):
            nonlocal count
            for i in pages:
                self.set_status(f"Recognizing page {i+1} of {len(d)}…")
                self.update_idletasks()
                count+=ops.ocr(d[i])
            if not count:
                raise ValueError("No new text recognized. Pages with existing text are skipped.")
        try:
            self.configure(cursor="watch")
            if self.apply_change(edit,"English OCR finished"):
                self.set_tool("edit")
                self.set_status(f"OCR added {count} words. Click a word to correct it. Check the scan before saving.")
        finally:
            self.configure(cursor="")

    def search(self):
        self._commit_text()
        win=tk.Toplevel(self)
        win.title("Find and replace · ConceptX PDFDrop")
        win.transient(self.app.root)
        win.grab_set()
        win.geometry(f"+{self.winfo_rootx()+15}+{self.winfo_rooty()+100}")
        f=ttk.Frame(win,padding=15)
        f.pack(fill="both",expand=True)
        def field(label):
            ttk.Label(f,text=label).pack(anchor="w")
            entry=ttk.Entry(f,width=42)
            entry.pack(fill="x",pady=(3,8))
            return entry
        q=field("Find within PDF text")
        rep=field("Replace with")
        case=tk.BooleanVar()
        ttk.Checkbutton(f,text="Match case",variable=case).pack(anchor="w")
        status=ttk.Label(f,text="Search within a single text style at a time.",wraplength=340)
        status.pack(anchor="w",pady=10)
        state={"key":None,"i":-1}
        def hits():
            if not q.get():
                status.configure(text="Enter some text to find.")
                return []
            key=(q.get(),case.get(),self.doc)
            if key!=state["key"]:
                rx=re.compile(re.escape(q.get()),0 if case.get() else re.I)
                found=[(i,r) for i,p in enumerate(self.doc) for r in ops.spans(p) if rx.search(r["text"])]
                state.update(key=key,items=found,i=-1,rx=rx)
                if not found:
                    status.configure(text="No matches. Scanned pages may need OCR.")
            return state["items"]
        def next_one():
            found=hits()
            if not found:
                return
            state["i"]=(state["i"]+1)%len(found)
            i,r=found[state["i"]]
            self.goto(i)
            self.show_run(r,True)
            status.configure(text=f"Text area {state['i']+1} of {len(found)} on page {i+1}\n{r['text'][:90]}")
        def replace(all_pages=False):
            found=hits()
            if not found:
                return
            if not all_pages:
                if state["i"]<0:
                    next_one()
                found=[found[state["i"]]]
            warn=" OCR words will clear the underlying image area." if any(r["scan"] for i,r in found) else ""
            if not messagebox.askokcancel("Confirm replacement",
                f"Replace all occurrences in {len(found)} text area(s)?{warn}"+(" A blank replacement deletes matches." if not rep.get() else ""),parent=win):
                return
            grouped={}
            for i,r in found:
                value=state["rx"].sub(lambda m:rep.get(),r["text"])
                grouped.setdefault(i,[]).append((r,value,{}))
            def update(d):
                for i,changes in grouped.items():
                    ops.change_runs(d[i],changes)
            if self.apply_change(update,f"Changed {len(found)} text areas",found[0][0]):
                status.configure(text=f"Updated {len(found)} text areas.")
                state["key"]=None
        def close():
            self.cv.delete("run")
            win.destroy()
        row=ttk.Frame(f)
        row.pack(fill="x")
        for title,cmd in (("Find next",next_one),("Replace area",replace),("Replace all",lambda:replace(True)),("Close",close)):
            ttk.Button(row,text=title,width=12,command=cmd).pack(side="left",padx=1)
        win.protocol("WM_DELETE_WINDOW",close)
        win.bind("<Escape>",lambda e:close())
        win.bind("<Return>",lambda e:next_one())
        q.focus_set()
        self.wait_window(win)

    def jump(self):
        n=simpledialog.askinteger("Go to page",f"Page (1–{len(self.doc)})",parent=self,minvalue=1,maxvalue=len(self.doc))
        if n:
            self.goto(n-1)

    def duplicate(self):
        i=self.page
        import copy
        self._commit_text()
        def duplicate_page(doc):
            doc.fullcopy_page(i,to=i+1 if i+1<len(doc) else -1)
            self.objs.insert(i+1,copy.deepcopy(self.objs[i]))
        self.apply_change(duplicate_page,"Page duplicated",i+1)

    def bookmark(self):
        name=simpledialog.askstring("Bookmark","Name this page",parent=self)
        if name:
            self.apply_change(lambda d:d.set_toc(d.get_toc(False)+[[1,name,self.page+1]]),"Bookmark added")

    def outline(self):
        toc=self.doc.get_toc()
        if not toc:
            return self.set_status("No bookmarks yet. Choose Pages → Add bookmark.")
        m=tk.Menu(self,tearoff=False)
        for level,name,num in toc:
            if 0<num<=len(self.doc):
                m.add_command(label=f"{'  '*(level-1)}{name[:55]}    ·    {num}",command=lambda n=num:self.goto(n-1))
        m.tk_popup(self.winfo_pointerx(),self.winfo_pointery())

    def details(self):
        d=self.doc
        messagebox.showinfo("Document details",f"{os.path.basename(self.path)}\n{len(d)} pages  •  PDF\n"
            f"Current page: {d[self.page].rect.width:.0f} × {d[self.page].rect.height:.0f} pt\n\n"+
            "\n".join(f"{k.title()}: {d.metadata.get(k) or '—'}" for k in ["title","author","subject","keywords","creator","producer"]),parent=self)

    def metadata(self):
        class Metadata(simpledialog.Dialog):
            def body(s,w):
                s.fields={}
                for i,key in enumerate(("title","author","subject","keywords")):
                    ttk.Label(w,text=key.title()).grid(row=i,column=0,sticky="w",padx=6)
                    v=ttk.Entry(w,width=48)
                    v.insert(0,self.doc.metadata.get(key) or "")
                    v.grid(row=i,column=1,pady=5)
                    s.fields[key]=v
                return s.fields["title"]
            def apply(s):
                s.result={k:v.get() for k,v in s.fields.items()}
        fields=Metadata(self,"Document metadata").result
        if fields:
            self.apply_change(lambda d:d.set_metadata({**d.metadata,**fields}),"Document metadata changed")

    def uncrop(self):
        def reset(d):
            p=d[self.page]
            p.set_cropbox(pdf.Rect(p.mediabox.x0,0,p.mediabox.x1,p.mediabox.height))
        if self.objs[self.page]:
            return self.set_status("Save and reopen before cropping a page with pending additions.")
        self.apply_change(reset,"Full page restored")

    def mark_area(self,tool,rect):
        page=self.doc[self.page]
        r=(pdf.Rect(rect)&page.rect)*page.derotation_matrix
        if r.is_empty:
            return
        if tool=="crop" and self.objs[self.page]:
            return self.set_status("Save and reopen before cropping a page with pending additions.")
        if tool=="link":
            url=simpledialog.askstring("Web link","Enter an https:// web address",parent=self)
            if not url:
                return
            if not re.fullmatch(r'https?://[^/\s]+(?:/[^\s]*)?',url,re.I):
                return self.set_status("Enter a full HTTP or HTTPS address.")
        def change(d):
            p=d[self.page]
            if tool=="crop":
                offset=p.cropbox_position
                p.set_cropbox(r+(offset.x,offset.y,offset.x,offset.y))
            elif tool=="link":
                p.insert_link(dict(kind=pdf.LINK_URI,uri=url,**{"from":r}))
            else:
                annotation={"underline":p.add_underline_annot,"strike":p.add_strikeout_annot,
                            "box":p.add_rect_annot}[tool](r)
                annotation.set_colors(stroke=core.hex_to_rgb(self.settings["pen_color"]))
                annotation.update()
        self.apply_change(change,"Page cropped (hidden margins remain in the PDF)" if tool=="crop" else "Markup added")
        self.set_tool("select")

    def open_note(self,x,y):
        page=self.doc[self.page]
        pt=pdf.Point(x,y)*page.derotation_matrix
        for annot in page.annots(types=[pdf.PDF_ANNOT_TEXT]):
            if pt not in annot.rect:
                continue
            ref=annot.xref
            value=simpledialog.askstring("Sticky note","Edit comment or clear it to delete",
                initialvalue=annot.info.get("content",""),parent=self)
            if value is None:
                return
            def change(doc):
                p=doc[self.page]
                note=p.load_annot(ref)
                if value:
                    note.set_info(content=value)
                    note.update()
                else:
                    p.delete_annot(note)
            self.apply_change(change,"Note updated" if value else "Note removed")
            return

    def picture(self,x,y):
        page=self.doc[self.page]
        pt=pdf.Point(x,y)*page.derotation_matrix
        hits=[im for im in page.get_image_info(xrefs=True) if im["xref"] and pt in pdf.Rect(im["bbox"])]
        if not hits:
            return self.set_status("Click an embedded picture. Vector artwork is not a picture.")
        ref=min(hits,key=lambda im:pdf.Rect(im["bbox"]).get_area())["xref"]
        action=messagebox.askyesnocancel("Embedded picture",
            "This affects every use of this image, including other pages.\n\nYes: replace it\nNo: delete it\nCancel: keep it",parent=self)
        if action is None:
            return
        if action:
            path=filedialog.askopenfilename(parent=self,filetypes=[("Pictures","*.jpg *.jpeg *.png *.bmp")])
            if path:
                self.apply_change(lambda d:d[self.page].replace_image(ref,filename=path),"Image replaced")
        else:
            self.apply_change(lambda d:d[self.page].delete_image(ref),"Image removed")

    def export(self, kind):
        self._commit_text()
        try:
            other=None
            if kind=="pictures":
                folder=filedialog.askdirectory(parent=self,title="Choose an image folder")
                if not folder:
                    return
            else:
                if kind=="compare":
                    second=filedialog.askopenfilename(parent=self,filetypes=[("Compare with","*.pdf")])
                    if not second:
                        return
                    try:
                        other=pdfops.open_pdf(second)
                    except pdfops.PasswordNeeded:
                        pw=simpledialog.askstring("Password","Enter the second PDF password",show="•",parent=self)
                        if not pw:
                            return
                        other=pdfops.open_pdf(second,pw)
                ext="html" if other else kind
                out=filedialog.asksaveasfilename(parent=self,defaultextension="."+ext,
                    initialfile=Path(self.path).stem+"."+ext,filetypes=[(ext.upper(),"*."+ext)])
                if not out:
                    return
                if Path(out).suffix.lower()!="."+ext:
                    raise ValueError("Choose a file ending in ."+ext)
            with self.build_output() as doc:
                if kind=="pictures":
                    refs=set()
                    for page in doc:
                        for ref,*_ in page.get_images():
                            if ref in refs:
                                continue
                            obj=doc.extract_image(ref)
                            if obj and obj["ext"].isalnum():
                                name=pdfops.unique_path(str(Path(folder)/f"page-{page.number+1}-{ref}.{obj['ext']}"))
                                Path(name).write_bytes(obj["image"])
                                refs.add(ref)
                    msg=f"Extracted {len(refs)} embedded images."
                elif other:
                    with other:
                        ops.compare(doc,other,out)
                    msg="Text comparison saved. Open the HTML report in your browser."
                else:
                    ops.text_export(doc,out)
                    msg=f"Saved {os.path.basename(out)}"
            self.set_status(msg)
        except Exception as exc:
            messagebox.showerror(core.APP_NAME,str(exc) or "Unable to export the PDF.",parent=self)
