from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
import json
from returned_feedback_audit import discover,audit

def run():
 passed=[]
 with TemporaryDirectory() as tmp:
  p=Path(tmp)/'schedule.js';p.write_text("function validate(v){if(!v)return '填写预约主题';return ''}\nfunction save(){const issue=validate(value);if(issue)toast(issue)}")
  hit=discover(tmp,[p.name])[0]
  row={**hit,'classification':'normal','reason':'保存校验由当前点击事件显示','callerEvidence':{'path':p.name,'sha256':hit['sha256'],'contains':'if(issue)toast(issue)'},'ownerKey':'FORM','caseIds':['EMPTY'],'verbatim':['填写预约主题']}
  inv={'returnedFeedback':{'sources':{'root':tmp,'files':[p.name]},'reviews':[row]},'interfaceVariants':{'cases':[{'id':'EMPTY','status':'observed','requiredText':['填写预约主题'],'visualReview':{'method':'原图核对'}}]}}
  model={'interfaceVariantBindings':[{'caseId':'EMPTY','ownerId':'FORM','itemIds':['RULE'],'figureIds':['PHOTO']}]}
  assert not audit(inv,model)['errors'];passed.append('有效返回校验绑定')
  def bad(label,code,change):
   a,b=deepcopy(inv),deepcopy(model);change(a,b);assert any(x['code']==code for x in audit(a,b)['errors']);passed.append(label)
  bad('漏审候选','returned_review_covers_source',lambda a,b:a['returnedFeedback']['reviews'].clear())
  bad('重复候选','returned_unique_review',lambda a,b:a['returnedFeedback']['reviews'].append(deepcopy(row)))
  bad('源码变化','returned_source_changed',lambda a,b:a['returnedFeedback']['reviews'][0].update(sha256='wrong'))
  bad('调用凭据不匹配','returned_current_caller_evidence',lambda a,b:a['returnedFeedback']['reviews'][0]['callerEvidence'].update(contains='not in source'))
  bad('没有截图','returned_normal_has_visible_capture',lambda a,b:b['interfaceVariantBindings'][0].update(figureIds=[]))
  bad('错误归属','returned_local_word_owner',lambda a,b:b['interfaceVariantBindings'][0].update(ownerId='OTHER'))
  bad('改写提示','returned_verbatim',lambda a,b:a['returnedFeedback']['reviews'][0].update(verbatim=['换个标题']))
  bad('异常未披露','returned_fault_limit',lambda a,b:a['returnedFeedback']['reviews'][0].update(classification='fault'))
 return {'passed':len(passed),'cases':passed}
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False))
