"""Checks for the field census of a generic membership form."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from full_writing_review import audit_field_receipts

with TemporaryDirectory() as folder:
    path=Path(folder)/"member.html"
    path.write_text("<label>昵称</label><label>通知方式</label>")
    proof=dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest(), kind="active_source")
    receipt=dict(status="reviewed", evidence=proof, labels=["昵称","通知方式"])
    record=dict(ownerKey="member", fieldTreatment="enumerated", fieldReview=receipt)
    plan=dict(authoringMode="fresh",fullWritingReview=dict(records=[record]),
              writtenStructure=dict(surfaces=[dict(ownerKey="member",parts=[dict(label="昵称"),dict(label="通知方式")])]))
    assert audit_field_receipts(plan)=={"errors":[],"pending":[]}
    missing=deepcopy(plan)
    del missing["fullWritingReview"]["records"][0]["fieldReview"]
    assert audit_field_receipts(missing)["errors"][0]["code"]=="full_field_review_required"
    mismatch=deepcopy(plan)
    mismatch["fullWritingReview"]["records"][0]["fieldReview"]["labels"].pop()
    assert audit_field_receipts(mismatch)["errors"][0]["code"]=="full_field_review_matches_independent_labels"
    pending=deepcopy(plan)
    pending["fullWritingReview"]["records"][0]["fieldReview"]=dict(status="pending",reason="通知方式在另一权限的状态未核实。")
    result=audit_field_receipts(pending)
    assert not result["errors"] and len(result["pending"])==1
    unsupported=deepcopy(plan)
    unsupported["fullWritingReview"]["records"][0]["fieldReview"]["evidence"]["sha256"]="0"*64
    assert audit_field_receipts(unsupported)["errors"][0]["code"]=="full_field_review_evidence"
    independent=deepcopy(plan)
    independent['writtenStructure']['surfaces'][0]['parts'].append({'label':'保存成功'})
    independent['fieldCensus']=[{'ownerKey':'member','labels':['昵称','通知方式'],'evidence':dict(proof,locator='member form labels'),'reason':'两个独立表单字段；保存结果为行为规则。'}]
    assert audit_field_receipts(independent)=={'errors':[],'pending':[]}
    incomplete=deepcopy(independent);incomplete['fieldCensus']=[]
    assert audit_field_receipts(incomplete)['errors']
    missing_field=deepcopy(independent);missing_field['fieldCensus'][0]['labels'].append('联系地址')
    assert audit_field_receipts(missing_field)['errors']
print("8 independent field receipt regressions passed")
