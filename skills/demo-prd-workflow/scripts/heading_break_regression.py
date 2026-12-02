from pathlib import Path
import tempfile
from docx import Document
from build_prd_docx import Builder
from docx.oxml.ns import qn
# Exercise real heading generation for a page and independently numbered subpage.
b=object.__new__(Builder);b.doc=Document();b.model={'schemaVersion':'0.3.12','chapters':[{'id':'c','title':'Main','chapterType':'product','pages':[{'id':'p','title':'Page','modules':[{'id':'m','title':'Sub','outlineSection':True}]}]}]};b.heading_id=1;b.mark=lambda *a,**k:None
for node,level in [(b.model['chapters'][0]['pages'][0],1),(b.model['chapters'][0]['pages'][0]['modules'][0],2)]:
 node['breakBefore']=True;b.heading(node,level);p=b.doc.paragraphs[-1];assert p.paragraph_format.page_break_before is True;assert p.paragraph_format.keep_with_next is True
 node['breakBefore']=False;b.heading(node,level);assert b.doc.paragraphs[-1].paragraph_format.page_break_before is False
print({'status':'passed','assertions':6,'cases':['real page break before heading','real subpage break before heading','heading remains with content','false flag does not break']})
