from yaml_param_tuner.tuner_state import TunerState
from yaml_param_tuner.yaml_store import ParamEntry


class StubBackend:
    def __init__(self, ok=True):
        self.ok = ok
        self.pushed = []

    def set_and_reload(self, ns, updates):
        self.pushed.append((ns, dict(updates)))
        return (self.ok, "Reloaded" if self.ok else "Failed")


def _sample_entries():
    return [
        ParamEntry(("clustering", "eps"), "clustering/eps", "eps", "clustering", 0.06, 0.06, "float"),
        ParamEntry(("clustering", "min_pts"), "clustering/min_pts", "min_pts", "clustering", 3, 3, "int"),
        ParamEntry(("clustering", "tags"), "clustering/tags", "tags", "clustering", [1, 2], [1, 2], "other", readonly=True),
        ParamEntry(("pose", "flip_normal"), "pose/flip_normal", "flip_normal", "pose", False, False, "bool"),
    ]


def test_adjust_float_avoids_ieee754_drift():
    backend = StubBackend()
    state = TunerState("/earthblock_detection", "/tmp/a.yaml", _sample_entries(), backend)
    # Row 0 is group "clustering", Row 1 is "clustering/eps"
    state.selected_index = 1
    state.set_step_index(1)  # 0.01

    assert state.adjust_current(+1) is True
    assert state.entries[0].value == 0.07
    assert backend.pushed[-1] == ("/earthblock_detection", {"clustering/eps": 0.07})
    assert state.has_unsaved_changes() is True


def test_toggle_bool_and_fold_group():
    backend = StubBackend()
    state = TunerState("/earthblock_detection", "/tmp/a.yaml", _sample_entries(), backend)
    # Collapse "clustering" group at row 0
    state.selected_index = 0
    state.toggle_current_or_group()
    rows = state.visible_rows()
    assert [r.kind for r in rows] == ["group", "group", "param"]

    # Toggle bool at row 2 ("pose/flip_normal")
    state.selected_index = 2
    assert state.toggle_current_or_group() is True
    assert state.entries[3].value is True


def test_invalid_text_input_preserves_value_and_sets_error():
    backend = StubBackend()
    state = TunerState("/earthblock_detection", "/tmp/a.yaml", _sample_entries(), backend)
    state.selected_index = 1  # clustering/eps (float)

    assert state.set_current_from_text("not_a_number") is False
    assert state.entries[0].value == 0.06
    assert "Invalid" in state.status_message
    assert backend.pushed == []


def test_revert_and_save_workflow(tmp_path):
    cfg = tmp_path / "c.yaml"
    cfg.write_text("clustering:\n  eps: 0.06\n", encoding="utf-8")
    backend = StubBackend()
    entries = [ParamEntry(("clustering", "eps"), "clustering/eps", "eps", "clustering", 0.06, 0.06, "float")]
    state = TunerState("/earthblock_detection", str(cfg), entries, backend)

    state.selected_index = 1
    state.adjust_current(+1)
    assert state.has_unsaved_changes() is True

    state.revert_to_file()
    assert state.entries[0].value == 0.06
    assert state.has_unsaved_changes() is False

    state.adjust_current(+1)
    state.save_to_file()
    assert state.has_unsaved_changes() is False
    assert "0.07" in cfg.read_text(encoding="utf-8")


def test_adjust_float_preserves_finer_existing_precision():
    backend = StubBackend()
    entries = [
        ParamEntry(("classifier", "max_line_rmse"), "classifier/max_line_rmse", "max_line_rmse", "classifier", 0.025, 0.025, "float"),
    ]
    state = TunerState("/earthblock_detection", "/tmp/a.yaml", entries, backend)
    state.selected_index = 1
    state.set_step_index(1)  # 0.01

    assert state.adjust_current(+1) is True
    assert state.entries[0].value == 0.035

    state.set_step_index(2)  # 0.1
    assert state.adjust_current(+1) is True
    assert state.entries[0].value == 0.135
