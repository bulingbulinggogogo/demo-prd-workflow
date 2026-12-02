"""Generic window-capture evidence fixtures."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from docx_structure_contract_audit import validate_window_capture

tests=[]
def rejects(name,fn):
    try:
        fn()
    except ValueError:
        tests.append(name)
        return
    raise AssertionError(name)

with TemporaryDirectory() as temp:
    base=Path(temp)
    original=Image.new('RGB',(30,22),'purple')
    rect=[4,3,29,21]
    original.paste('white',rect)
    original.save(base/'raw.png')
    original.crop(rect).save(base/'usable.png')
    figure={'path':'usable.png','rawPath':'raw.png',
            'windowCapture':{'kind':'product_viewport','visibleRect':rect,'reason':'产品区边界完整'}}
    validate_window_capture(figure,base)
    tests.append('独立嵌图与声明区域逐像素相同')
    validate_window_capture({**figure,'windowCapture':{**figure['windowCapture'],'kind':'native_feedback'}},base)
    tests.append('可保留原生反馈区域')
    rejects('整窗原图不可用Word显示裁剪隐藏',lambda:validate_window_capture({**figure,'cropPx':rect},base))
    rejects('代表嵌图的路径不能重新指向原图',lambda:validate_window_capture({**figure,'path':'./raw.png'},base))
    rejects('空整窗证据不可用',lambda:validate_window_capture({**figure,'windowCapture':None},base))
    rejects('替代图不得使用边界外像素',lambda:validate_window_capture(
        {**figure,'windowCapture':{**figure['windowCapture'],'visibleRect':[3,3,28,21]}},base))
    Image.new('RGB',(25,18),'black').save(base/'usable.png')
    rejects('校验发现同尺寸图片替换',lambda:validate_window_capture(figure,base))
print(json.dumps({'passed':len(tests),'cases':tests},ensure_ascii=False))
