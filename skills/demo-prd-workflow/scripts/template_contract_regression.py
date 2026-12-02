"""The advertised fresh template cannot silently downgrade the active contract."""
from pathlib import Path
import json
from docx_structure_contract_audit import validate_model
p=Path(__file__).resolve().parents[1]/'templates/prd-model.example.json'
m=json.loads(p.read_text())
assert m['schemaVersion']=='0.3.12'
assert all(k in m for k in ('coverageInventory','freshRun','freshRuleBindings','interfaceOverview'))
try: validate_model(m)
except (ValueError,KeyError,AssertionError): pass
else: raise AssertionError('Empty template must not pass as a complete PRD')
print(json.dumps({'passed':3,'cases':['current_schema','fresh_evidence_required','empty_template_rejected']}))
