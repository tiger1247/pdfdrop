import os,sys,types
from pathlib import Path
import tempfile
root_dir=Path(__file__).resolve().parents[1]
os.chdir(root_dir)
sys.path.insert(0,str(root_dir/"src"))
sandbox=tempfile.TemporaryDirectory()
out=Path(sandbox.name)
os.environ["PD_DATA_DIR"]=str(out/"testprefs")
import pymupdf as pdf
import content_ops as ops
import main, editor, studio, tools, pdfops
from tkinter import messagebox,simpledialog,filedialog
from PIL import Image
def err(*args,**kwargs):
    raise RuntimeError(str(args))
messagebox.showerror=err
messagebox.askokcancel=lambda *a,**k:True
messagebox.askyesnocancel=lambda *a,**k:True
simpledialog.askstring=lambda *a,**k:"Sample"
def file(s):return str(out/s)
d=pdf.open()
p=d.new_page(width=560,height=580)
p.draw_rect((0,0,560,97),fill=(.13,.08,.18),color=None)
p.insert_text((35,60),'Quarterly project report',fontsize=26,fontname='hebo',color=(1,1,1))
p.insert_text((35,128),'Prepared for the product team.',fontsize=14)
p.insert_text((35,145),'This line should remain unchanged.',fontsize=14)
p.insert_text((35,208),'Delete me',fontsize=11)
p.insert_text((35,270),'Redaction target',fontsize=16)
p.insert_text((35,350),'Department',fontsize=12)
widget=pdf.Widget()
widget.field_name='department'
widget.field_type=pdf.PDF_WIDGET_TYPE_TEXT
widget.rect=pdf.Rect(130,330,280,357)
p.add_widget(widget)
p.insert_image(pdf.Rect(375,380,515,520),filename='src/conceptx.jpg')
p=d.new_page(width=560,height=580)
p.insert_text((35,95),'Rotated example',fontsize=14)
p.set_rotation(90)
p=d.new_page(width=560,height=580)
p.insert_text((42,90),'Review the payment date',fontsize=24)
pix=p.get_pixmap(matrix=pdf.Matrix(2,2))
d.delete_page(2)
p=d.new_page(width=560,height=580)
p.insert_image(p.rect,stream=pix.tobytes())
d.save(file('input.pdf'))
d.close()
app=main.App([])
root=app.root
root.withdraw()
e=app.editor
assert e.load(file('input.pdf'))
app.show_editor()
root.update_idletasks()
e.set_tool('edit')
print('Loaded',e.page_label['text'])
def click(x,y):
 u,v=e.to_cv(x,y)
 return types.SimpleNamespace(x=u-e.cv.canvasx(0),y=v-e.cv.canvasy(0))
print('Bar widths', [w.winfo_reqwidth() for w in e.winfo_children()[:3]], app.k)
def fill():
 dialog=next(w for w in e.winfo_children() if isinstance(w,studio.RunDialog))
 dialog.value.delete(0,'end')
 dialog.value.insert(0,'Revised')
 dialog.ok()
root.after(150,fill)
e._down(click(65,54))
assert 'Revised' in e.doc[0].get_text()
e.undo()
Image.new('RGB',(36,36),'blue').save(file('blue.png'))
filedialog.askopenfilename=lambda **kw:file('blue.png')
e.picture(400,460)
assert e.doc[0].get_pixmap().pixel(400,460)==(0,0,255)
e.undo()
e.set_tool("note")
e._down(click(320,330))
e.set_tool("select")
simpledialog.askstring=lambda *a,**k:"Revised comment"
e._down(click(327,338))
p=e.doc[0]
assert next(p.annots()).info["content"]=="Revised comment"
e.undo()
e.undo()
simpledialog.askstring=lambda *a,**k:"Sample"
def search_test():
 win=next(w for w in e.winfo_children() if isinstance(w,studio.tk.Toplevel))
 children=win.winfo_children()[0].winfo_children()
 fields=[v for v in children if isinstance(v,studio.ttk.Entry)]
 fields[0].insert(0,"project")
 fields[1].insert(0,"team")
 for button in children[-1].winfo_children():
  if button["text"]=="Replace all":button.invoke()
 win.destroy()
root.after(100,search_test)
e.search()
assert 'Quarterly team report' in e.doc[0].get_text()
e.undo()
e.set_tool("edit")
def patch_dialog(text):
 def run(parent,r):
  print('Editing',r['text'])
  return types.SimpleNamespace(result=(text,dict(family=r['family'],bold=r['bold'],italic=r['italic'],size=r['size'],color=r['color'],extend=True)))
 studio.RunDialog=run
patch_dialog("ConceptX project report")
e._down(click(65,54))
assert "ConceptX" in e.doc[0].get_text()
e.undo()
assert 'Quarterly' in e.doc[0].get_text()
e.redo()
assert 'Quarterly' not in e.doc[0].get_text()
e.set_tool("select")
patch_dialog('For the engineering team.')
e._double(click(46,123))
patch_dialog('')
e._double(click(44,205))
assert 'Delete me' not in e.doc[0].get_text()
e._down(click(146,340))
assert next(e.doc[0].widgets()).field_value=='Sample'
e.set_tool('black')
e._down(click(26,247));e._up(click(215,278))
e.set_tool('text')
e._down(click(42,420))
e._edit_widget[0].insert('1.0','Added text')
e._commit_text()
e.mark_area('underline',(36,134,240,149))
e.mark_area('strike',(40,162,218,178))
e.mark_area('box',(36,385,240,395))
e.bookmark()
e.goto(1)
patch_dialog('Rotated proof')
u,v=pdf.Point(62,88)*e.doc[1].rotation_matrix
e._double(click(u,v))
assert 'Rotated proof' in e.doc[1].get_text()
e.goto(2)
e.recognize(True)
assert 'payment' in e.doc[2].get_text()
patch_dialog('Check')
e.edit_run(ops.spans(e.doc[2])[0])
e.duplicate()
assert len(e.doc)==4 and len(e.objs)==4
e.undo()
assert len(e.doc)==3
e.mark_area("crop",(12,12,540,540))
assert round(e.doc[2].rect.width)==528
e.uncrop()
assert round(e.doc[2].rect.width)==560
filedialog.asksaveasfilename=lambda **kw:file('roundtrip.pdf')
assert e.save()
d=pdf.open(file('roundtrip.pdf'))
s=d[0].get_text()
print(s,d[2].get_text())
assert 'Quarterly' not in s and 'Redaction' not in s and 'Added text' in s and 'unchanged' in s and 'Prepared' not in s and 'ConceptX' in s
assert 'Review' not in d[2].get_text() and 'Check' in d[2].get_text()
assert next(d[0].widgets()).field_value=='Sample' and d.get_toc()
ops.compare(d,pdf.open(file('input.pdf')),file('comparison.html'))
ops.text_export(d,file('report.docx'))
ops.text_export(d,file('report.txt'))
d.close()
print('Editor OK')
for key in ['numbers','merge','img2pdf','split','pdf2img','compress','rotate','watermark','protect','unlock']:
 name=file(key+'.pdf')
 files=[file('input.pdf')]
 if key=='merge':files.append(file('roundtrip.pdf'))
 if key=='img2pdf':files=['src/conceptx.jpg']
 if key=='unlock':files=[file('protect.pdf')]
 w=tools.ToolDialog(app,key,files)
 w.withdraw()
 assert callable(w.start)
 w._ask_save=lambda path:name
 if key in ('protect','unlock'):
  w.pw1.set('sample')
  if key=='protect':w.pw2.set('sample')
 job,kind=w._plan(key,None)
 w.destroy()
 val=job(lambda f:None)
 if kind!='folder':
  with pdfops.open_pdf(val,'sample') as result:
   if key=='numbers':assert 'Page 1 of 3' in result[0].get_text()
   if key=='merge':assert len(result)==6
 else:assert len(val)>0
 print(key,'OK')
assert e.load(file('protect.pdf'),'sample')
patch_dialog("Updated title")
e.set_tool('edit')
e._down(click(62,51))
filedialog.asksaveasfilename=lambda **kw:file("safe-copy.pdf")
assert e.save()
with pdf.open(file("safe-copy.pdf")) as locked:
 assert locked.needs_pass and locked.authenticate("sample")
 assert "Updated title" in locked[0].get_text()
print("Complete")
root.destroy()
sandbox.cleanup()
