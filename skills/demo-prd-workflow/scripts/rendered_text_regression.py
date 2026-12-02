from rendered_text_audit import compare
import json
assert compare(['中文正文核验：页面、模块。'],'中文正文核验：\n页面、模块。')['status']=='passed'
assert compare(['中文正文核验：页面、模块。'],'中中中中中中：中中、中中。')['status']=='failed'
assert compare(['确认后进入下一个页面。'],'确认后进入')['status']=='failed'
print(json.dumps(dict(passed=3,cases=['换行后仍能核正文','缺字重复映射不可冒充中文已渲染','正文被截断被拒绝']),ensure_ascii=False))
