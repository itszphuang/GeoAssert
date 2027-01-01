import json
from copy import deepcopy

import cadquery as cq
import numpy as np
import pytest
import trimesh
from jsonschema import ValidationError
from geoassert.agent import mock_run
from geoassert.contracts import validate
from geoassert.exporter import FRAME, mesh_files


def test_asymmetric_frame_and_edges(tmp_path):
    shape = cq.Workplane().box(10, 30, 4).translate((12, 3, 8)).val()
    files = mesh_files(shape, tmp_path, "part")
    mesh = trimesh.load(tmp_path / files["mesh_url"], force="mesh")
    edges = json.loads((tmp_path / files["edges_url"]).read_text())
    assert len(edges) == 12
    assert np.allclose(mesh.bounds, [[7, -12, 6], [17, 18, 10]])
    transform = np.array(FRAME["cad_to_viewer"]).reshape(4, 4, order="F")
    mesh.apply_transform(transform)
    pts = trimesh.transform_points(np.vstack(edges), transform)
    assert np.allclose(mesh.bounds, [pts.min(axis=0), pts.max(axis=0)])
    assert np.allclose(mesh.extents, [10, 4, 30])


def test_export_reopens_and_events_are_persisted(tmp_path):
    def on_event(e):
        assert (tmp_path / "events" / f"{e['seq']:04}.json").is_file()
        if e["type"] == "step_executed":
            assert (tmp_path / e["data"]["step"]["mesh_url"]).exists()

    trace = mock_run(directory=tmp_path, in_process=True, on_event=on_event)
    assert validate(trace, tmp_path)
    step = cq.importers.importStep(str(tmp_path / "selected.step"))
    assert step.val().Volume() == pytest.approx(
        trace["rounds"][1]["terminal"]["props"]["volume"]
    )
    for unsafe in ("../x.glb", "/etc/x.glb", "file:///x.glb", "x%2Fy.glb"):
        bad = deepcopy(trace)
        bad["rounds"][0]["terminal"]["mesh_url"] = unsafe
        with pytest.raises(ValidationError):
            validate(bad, tmp_path)
