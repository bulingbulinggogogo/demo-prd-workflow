from tempfile import TemporaryDirectory
from pathlib import Path
from returned_feedback_audit import discover
import json

def run():
 with TemporaryDirectory() as d:
  p=Path(d)/'form.js';p.write_text('function validate(x){if(!x)return "Required field";throw Error(`Invalid ${x}`)}\nfunction mode(){return "DRAFT"}\n// return "Ignored"\n')
  x=discover(d,['form.js']);assert len(x)==3 and x[0]['kind']=='returned' and x[1]['dynamic'] and x[2]['requiresCallerReview']
  return dict(passed=3,cases=['返回校验原文进入候选','动态异常进入候选','普通状态字符串保留待调用链判断，不自动声称为界面反馈'])
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False))
