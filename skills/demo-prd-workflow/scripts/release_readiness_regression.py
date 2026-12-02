"""Exercise data setup, capture truthfulness and local writing in a neutral fixture."""
import hashlib
import tempfile
from pathlib import Path

from release_readiness import audit


def check_fixture():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "component.txt"
        source.write_text("Sample table: Name")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        proof = {"path": str(source), "sha256": digest, "contains": "Name", "locator": "line 1"}
        item = dict(itemId="NAME_RULE", parentId="FIELDS", level=1, text="Name describes this record.", label="Name")
        owner = dict(id="TABLE", interfaceKey="T", title="Sample table", figures=["F1","F2"],
                     groups=[dict(id="FIELDS", items=[item])])
        model = dict(chapters=[dict(id="C",pages=[owner])],
                     figures=[dict(figureId="F1", captureId="R1", path=str(source),caption="saved"),
                              dict(figureId="F2", captureId="R2", path=str(source),caption="pending 源码呈现")],
                     coverageBindings=dict(surfaces=[dict(surfaceId="T", entityId="TABLE")]))
        record = dict(ownerKey="T", fieldTreatment="enumerated")
        field = dict(key="N", itemId="NAME_RULE", role="field", nameKind="ui", label="Name", source=proof)
        part = dict(ownerKey="T", parts=[field])
        inventory = dict(fullWritingReview=dict(records=[record]),
                         writtenStructure=dict(basis="visible prototype", surfaces=[part]),
                         fieldCensus=[dict(ownerKey="T", labels=["Name"], reason="actual field", evidence=proof)],
                         states=[dict(id="S1", surfaceId="T", disposition="included", visibleChange=True, setupRequired=True, distinctFrom=["S2"]),
                                 dict(id="S2", surfaceId="T", disposition="included", visibleChange=True)])
        evidence = [dict(id=id, **proof, stateReview=dict(visible=True,basis="image_pixels",observed="row exists"))
                    for id in ("R1","R2")]
        first = dict(stateId="S1",ownerId="TABLE",figureId="F1",evidenceId="R1",method="normal_ui",
                     visibleMarker="saved row",path=["Open table"],observedResult="Saved.")
        second = dict(stateId="S2",ownerId="TABLE",figureId="F2",evidenceId="R2",method="source_render",visibleMarker="pending row",
                      setup=dict(isolated=True,reason="waiting becomes too short",fixture=proof,renderer=proof))
        run = dict(releaseVisual=dict(cases=[first,second]), runtimeEvidence=evidence)
        kinds = lambda: {e["code"] for e in audit(run, model, inventory, root)}
        assert "release_ui_fixture_setup_required" in kinds()
        assert "release_mutually_exclusive_capture_reused" in kinds()
        first.update(setupSteps=["Create sample"], setupResult="Visible in table")
        inventory["states"][0]["distinctFrom"] = []
        assert not kinds(), kinds()
        model["figures"][1]["caption"] = "pending"
        assert "release_source_render_explicit_caption" in kinds()
        model["figures"][1]["caption"] = "pending 源码呈现"
        part["parts"] = []
        assert "release_independent_fields_as_list" in kinds()
        part["parts"] = [field]
        item.pop("label")
        assert "release_required_label_missing" in kinds()
        item["label"] = "Name"
        item["parentId"] = "WRONG_GROUP"
        assert "written_structure_direct_parent" in kinds()
        print("PASS: isolated fixture, missing setup, repeated evidence, label, grouping, and source-render caption")


if __name__ == "__main__":
    check_fixture()
