"""Actual OOXML geometry cases using neutral raster images."""
from pathlib import Path
from tempfile import TemporaryDirectory
from docx import Document
from docx.shared import Inches
from docx.oxml import OxmlElement
from PIL import Image
from docx_image_ratio_audit import audit
import json

def run():
 cases=[]
 def check(label,ok):
  assert ok,label
  cases.append(label)
 with TemporaryDirectory() as root:
  p=Path(root);png=p/'neutral.png';Image.new('RGB',(300,100),'white').save(png)
  def save(doc,name):
   file=p/(name+'.docx');doc.save(file);return audit(file)
  doc=Document();pic=doc.add_picture(str(png),width=Inches(3))
  check('实际嵌入媒体自然比例通过',save(doc,'natural')['passed'])
  pic.width=Inches(6);pic.height=Inches(2)
  check('等比缩放通过',save(doc,'scaled')['passed'])
  pic.height=Inches(1)
  check('拉伸高度被拒绝',not save(doc,'stretched')['passed'])
  crop=OxmlElement('a:srcRect');crop.set('l','50000');pic._inline.xpath('.//pic:blipFill')[0].insert(1,crop)
  pic.width=Inches(1.5);pic.height=Inches(1)
  check('Word内裁切后的有效比例通过',save(doc,'cropped')['passed'])
  pic.width=Inches(3)
  check('裁切后沿用未裁比例被拒绝',not save(doc,'wrong_crop')['passed'])
  crop.set('l','100000')
  check('裁切有效宽度为零被拒绝',not save(doc,'empty_crop')['passed'])
  check('未检查任何图不能冒充比例通过',not save(Document(),'empty')['passed'])
 return dict(status='passed',passed=len(cases),cases=cases,limits=['仅验证真实嵌入媒体几何，不证明截图的原始浏览器视口正确。'])
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
