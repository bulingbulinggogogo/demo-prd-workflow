"""Compare actual Word paragraphs with text extracted from its rendered PDF."""
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as ET
import argparse,json,re,unicodedata
from hashlib import sha256
from pypdf import PdfReader

def normalize(text):
 return re.sub(r"\s+","",unicodedata.normalize('NFKC',text)).replace('\u00ad','')
def compare(paragraphs, rendered):
 corpus=normalize(rendered);required=list(dict.fromkeys(p for p in paragraphs if len(normalize(p))>=4))
 missing=[p for p in required if normalize(p) not in corpus]
 return dict(status='passed' if not missing else 'failed',paragraphs=len(required),missing=missing)
def audit(docx,pdf):
 ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
 with ZipFile(docx) as z:tree=ET.fromstring(z.read('word/document.xml'))
 paragraphs=[''.join(p.xpath('.//w:t/text()',namespaces=ns)) for p in tree.xpath('//w:p',namespaces=ns)]
 reader=PdfReader(pdf)
 report=compare(paragraphs,'\n'.join(p.extract_text() or '' for p in reader.pages))
 # Text extraction often interleaves independent columns after physical page breaks.
 # Check the same paragraph in its column, retaining the actual document text.
 from rendered_table_columns import table_columns
 columns=table_columns(docx)
 if columns and report['missing']:
  missing=set(report['missing'])
  groups={}
  for paragraph,text in zip(tree.xpath('//w:p',namespaces=ns),paragraphs):
   if text not in missing:continue
   cell=paragraph.xpath('ancestor::w:tc[1]',namespaces=ns)
   if cell:
    index=int(cell[0].xpath('count(preceding-sibling::w:tc)',namespaces=ns))
    if index in (0,1,2):groups.setdefault(index,set()).add(text)
  try:
   import pdfplumber
  except ImportError:
   import fitz
   with fitz.open(pdf) as rendered:
    for index,texts in groups.items():
     left,right=columns[index]
     parts=[]
     for page in rendered:
      chars=[]
      for block in page.get_text('rawdict')['blocks']:
       if block['type']!=0:continue
       for line in block['lines']:
        for span in line['spans']:
         for char in span['chars']:
          box=char['bbox']
          if left <= (box[0]+box[2])/2 <= right:chars.append(char)
      lines=[]
      for char in sorted(chars,key=lambda c:(c['bbox'][1]+c['bbox'][3])/2):
       box=char['bbox'];y=(box[1]+box[3])/2
       near=next((row for row in lines if abs(row[0]-y)<6.5),None)
       if near is None:near=[y,[]];lines.append(near)
       near[1].append(char)
      for _,line_chars in lines:
       value=''.join(char['c'] for char in sorted(line_chars,key=lambda c:c['bbox'][0]))
       if normalize(value) not in ('模块','示意图','需求详情'):parts.append(value)
     missing-=set(texts)-set(compare(texts,'\n'.join(parts))['missing'])
  else:
   with pdfplumber.open(pdf) as rendered:
    for index,texts in groups.items():
     left,right=columns[index]
     parts=[]
     for page in rendered.pages:
      section=page.crop((left,page.bbox[1],right,page.bbox[3]))
      parts.extend(line for line in (section.extract_text() or '').splitlines() if line.strip() not in ('模块','示意图','需求详情'))
     missing-=set(texts)-set(compare(texts,'\n'.join(parts))['missing'])
  report['missing']=[value for value in report['missing'] if value in missing]
  report['status']='failed' if missing else 'passed'
 # Section headings and the repeating table header live outside the three
 # body columns. Recover those by actual glyph positions as well.
 if report['missing']:
  import fitz
  rows=[]
  with fitz.open(pdf) as rendered:
   for page in rendered:
    chars=[char for block in page.get_text('rawdict')['blocks'] if block['type']==0
           for line in block['lines'] for span in line['spans'] for char in span['chars']]
    page_rows=[]
    for char in sorted(chars,key=lambda c:(c['bbox'][1]+c['bbox'][3])/2):
     box=char['bbox'];y=(box[1]+box[3])/2
     near=next((row for row in page_rows if abs(row[0]-y)<6.5),None)
     if near is None:near=[y,[]];page_rows.append(near)
     near[1].append(char)
    rows.extend(''.join(c['c'] for c in sorted(line_chars,key=lambda c:c['bbox'][0])) for _,line_chars in page_rows)
  remaining=set(compare(report['missing'],'\n'.join(rows))['missing'])
  report['missing']=[value for value in report['missing'] if value in remaining]
  report['status']='failed' if remaining else 'passed'
 report.update(pages=len(reader.pages),docxSha256=sha256(Path(docx).read_bytes()).hexdigest(),pdfSha256=sha256(Path(pdf).read_bytes()).hexdigest(),limit='文字比对不能替代像素目视；文字重复映射、遗漏或截断须停止交付并排查字体及排版。')
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('docx',type=Path);p.add_argument('pdf',type=Path);p.add_argument('--output',type=Path);a=p.parse_args();r=audit(a.docx,a.pdf);s=json.dumps(r,ensure_ascii=False,indent=2)
 if a.output:a.output.write_text(s)
 print(s);raise SystemExit(0 if r['status']=='passed' else 1)
