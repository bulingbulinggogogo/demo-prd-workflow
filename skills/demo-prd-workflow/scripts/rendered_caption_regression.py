from rendered_caption_audit import page_findings
import json

def text(value,box):return dict(type=0,lines=[dict(bbox=box,spans=[dict(text=value)])])
def image(box):return dict(type=1,bbox=box)
tests=[]
def case(name,blocks,code=None):
 errors,captions=page_findings(blocks,2,600,800)
 assert (any(e['code']==code for e in errors) if code else not errors),(name,errors)
 tests.append(name)
case('图注与图片同页邻接',[image([100,100,400,400]),text('图 F001 预约确认',[150,406,300,416])])
case('图注跨页且当前页无图',[text('图 F001 预约确认',[150,30,300,40])],'caption_without_adjacent_image_on_same_page')
case('不能借用图注后方的其他图片',[text('图 F001 预约确认',[150,30,300,40]),image([100,60,400,400])],'caption_without_adjacent_image_on_same_page')
case('不能借用其他栏的无关图片',[image([400,100,590,400]),text('图 F001 预约确认',[100,406,300,416])],'caption_without_adjacent_image_on_same_page')
case('距离过远需人工修复',[image([100,100,400,400]),text('图 F001 预约确认',[150,480,300,490])],'caption_without_adjacent_image_on_same_page')
case('定位说明跨页不能通过',[text('图 F001 定位：预约时间',[150,30,300,40])],'locator_without_own_caption_on_same_page')
case('定位说明与自己的图注同页',[image([100,100,400,400]),text('图 F001 预约确认',[150,406,300,416]),text('图 F001 定位：预约时间',[150,420,300,430])])
case('定位说明不能借用其他图的图注',[image([100,100,400,400]),text('图 F002 其他内容',[150,406,300,416]),text('图 F001 定位：预约时间',[150,420,300,430])],'locator_without_own_caption_on_same_page')
case('文字越界不能通过',[text('预约说明',[590,30,650,40])],'text_outside_page')
print(json.dumps(dict(passed=len(tests),cases=tests),ensure_ascii=False))
