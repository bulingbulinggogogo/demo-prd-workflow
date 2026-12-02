from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
from copy import deepcopy
from literal_options_audit import audit
import json
with TemporaryDirectory() as tmp:
 p=Path(tmp)/'app.js';p.write_text("const options=['待安排','已安排','已撤销'];")
 source=dict(path=str(p),sha256=sha256(p.read_bytes()).hexdigest(),contains="['待安排','已安排','已撤销']")
 inv=dict(literalOptionDomains=[dict(id='STATUS',source=source,values=['待安排','已安排','已撤销'])])
 m=dict(chapters=[dict(id='CH',pages=[dict(id='PAGE',modules=[dict(id='M1',groups=[dict(items=[dict(itemId='R1',text='状态依次为待安排、已安排、已撤销。')])])])])],literalOptionBindings=[dict(domainId='STATUS',ownerId='M1',itemIds=['R1'])])
 assert not audit(inv,m)
 b=deepcopy(m);b['chapters'][0]['pages'][0]['modules'][0]['groups'][0]['items'][0]['text']='状态为待安排、已安排、取消。'
 assert 'literal_option_values_missing_in_word' in {e['code'] for e in audit(inv,b)}
 i=deepcopy(inv);i['literalOptionDomains'][0]['values']=['待安排','已安排','取消']
 assert 'literal_option_source_array_mismatch' in {e['code'] for e in audit(i,m)}
 print(json.dumps(dict(passed=3,cases=['源码独立枚举与正文对应','正文同义改写被拒绝','反向篡改期望值仍被源码阻止']),ensure_ascii=False))
