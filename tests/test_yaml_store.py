import yaml
from yaml_param_tuner.yaml_store import (
    infer_value_type,
    load_yaml_entries,
    save_yaml_preserving_comments,
)


def test_infer_value_type_distinguishes_bool_from_int():
    assert infer_value_type(True) == "bool"
    assert infer_value_type(False) == "bool"
    assert infer_value_type(3) == "int"
    assert infer_value_type(0.06) == "float"
    assert infer_value_type("/scan") == "str"


def test_load_yaml_entries_flattens_nested_groups_and_marks_lists_readonly(tmp_path):
    cfg = tmp_path / "sample.yaml"
    cfg.write_text(
        'pose_topic: "/earthblock_pose"\n'
        "preprocess:\n"
        "  min_range: 0.05\n"
        "  upside_down: false\n"
        "clustering:\n"
        "  min_pts: 3\n"
        "  tags: [1, 2]\n",
        encoding="utf-8",
    )
    entries = load_yaml_entries(str(cfg))
    by_key = {e.dotted_key: e for e in entries}

    assert by_key["pose_topic"].group == "(root)"
    assert by_key["pose_topic"].value_type == "str"
    assert by_key["preprocess/min_range"].group == "preprocess"
    assert by_key["preprocess/min_range"].value == 0.05
    assert by_key["preprocess/upside_down"].value_type == "bool"
    assert by_key["clustering/min_pts"].value_type == "int"
    assert by_key["clustering/tags"].readonly is True


def test_save_yaml_preserves_comments_order_and_ignores_extra_params(tmp_path):
    cfg = tmp_path / "earthblock.yaml"
    cfg.write_text(
        "# Top header comment\n"
        'pose_topic: "/earthblock_pose" # inline # hash\n'
        "\n"
        "classifier:\n"
        "  min_length: 0.14   # Calibrate against physical field dimensions\n"
        "  reject_curved: true\n"
        '  note: "keep # hash"\n',
        encoding="utf-8",
    )
    entries = load_yaml_entries(str(cfg))
    for entry in entries:
        if entry.dotted_key == "classifier/min_length":
            entry.value = 0.18
        elif entry.dotted_key == "classifier/reject_curved":
            entry.value = False

    save_yaml_preserving_comments(str(cfg), entries)
    saved_text = cfg.read_text(encoding="utf-8")
    parsed = yaml.safe_load(saved_text)

    assert "# Top header comment" in saved_text
    assert "# inline # hash" in saved_text
    assert "0.18   # Calibrate against physical field dimensions" in saved_text
    assert "reject_curved: false" in saved_text
    assert parsed["classifier"]["min_length"] == 0.18
    assert parsed["classifier"]["reject_curved"] is False
    assert parsed["classifier"]["note"] == "keep # hash"
    assert "scan_topic" not in parsed
    assert "config_file" not in parsed


def test_format_yaml_scalar_scientific_float_roundtrips_as_float():
    from yaml_param_tuner.yaml_store import format_yaml_scalar

    rendered = format_yaml_scalar(1e-5, "float")
    parsed = yaml.safe_load("x: {}".format(rendered))
    assert isinstance(parsed["x"], float)
    assert parsed["x"] == 1e-5


def test_save_yaml_leaves_unmodified_float_formatting_untouched(tmp_path):
    cfg = tmp_path / "keep_format.yaml"
    cfg.write_text(
        "preprocess:\n"
        "  max_range: 3.00\n"
        "  area_min_y: 0.00\n"
        "clustering:\n"
        "  eps: 0.06\n",
        encoding="utf-8",
    )
    entries = load_yaml_entries(str(cfg))
    for entry in entries:
        if entry.dotted_key == "clustering/eps":
            entry.value = 0.08

    save_yaml_preserving_comments(str(cfg), entries)
    saved_text = cfg.read_text(encoding="utf-8")

    assert "  max_range: 3.00\n" in saved_text
    assert "  area_min_y: 0.00\n" in saved_text
    assert "  eps: 0.08\n" in saved_text
