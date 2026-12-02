"""Stable requirement text, index and implementation-map consistency."""
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
import json,shutil
from requirements_contract import load_manifest

def run():
 cases=[]
 def check(label,ok):
  assert ok,label
  cases.append(label)
 root=Path(__file__).resolve().parents[1]/'references'
 manifest,document=load_manifest()
 check('稳定原文恰有R01至R37且索引内容完全相同',[r['id'] for r in manifest['requirements']]==['R%02d'%i for i in range(1,38)])
 mapping=json.loads((root/'requirements-implementation.json').read_text())
 check('37条均有旧位置新位置测试和人工边界',len(mapping['requirements'])==37 and [r['id'] for r in mapping['requirements']]==[r['id'] for r in manifest['requirements']] and all(r['oldRuleFiles'] and r['newRuleFiles'] and r['regressions'] and r['manualAcceptance'] for r in mapping['requirements']))
 check('映射的全部规则与测试文件存在',all((root.parent/f).is_file() for r in mapping['requirements'] for f in r['oldRuleFiles']+r['newRuleFiles']+r['regressions']))
 with TemporaryDirectory() as tmp:
  p=Path(tmp);shutil.copy2(document,p/document.name)
  def reject(label,change):
   trial=deepcopy(manifest);change(trial);(p/'requirements-manifest.json').write_text(json.dumps(trial,ensure_ascii=False))
   refused=False
   try:load_manifest(p)
   except ValueError:refused=True
   check(label,refused)
  reject('manifest悄悄删一条不能降低分母',lambda m:m['requirements'].pop())
  reject('manifest重复一条不能通过',lambda m:m['requirements'].append(m['requirements'][0]))
  reject('manifest改要求不能替代原文',lambda m:m['requirements'][0].update(requirement='弱化'))
  reject('manifest改通过标准不能静默通过',lambda m:m['requirements'][0].update(acceptance='只要自称通过'))
  (p/'requirements-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False));(p/document.name).write_text(document.read_text()+'\nchanged')
  refused=False
  try:load_manifest(p)
  except ValueError:refused=True
  check('要求原文被改必须重新治理版本',refused)
 return dict(status='passed',passed=len(cases),cases=cases,limits=['证明文字、映射与测试文件保留，不证明任意改写的语义等价或真实PRD内容全量。'])
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
