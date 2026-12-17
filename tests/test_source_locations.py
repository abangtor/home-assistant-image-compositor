"""Syntactic file/line locations stay separate from loader/schema transformations."""

from custom_components.image_compositor.source_editor import read_sources
from custom_components.image_compositor.source_locations import source_locations


def test_include_merge_component_and_alias_locations(tmp_path):
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 100, height: 50}\n"
        "templates: !include library.yaml\nlayers: !include_dir_merge_list parts\n"
    )
    (tmp_path / "library.yaml").write_text(
        "badge:\n  parameters: {}\n  layer:\n    group:\n"
        "      width: 10\n      height: 10\n      layers: [{id: child, text: Hi}]\n"
    )
    parts = tmp_path / "parts"
    parts.mkdir()
    (parts / "one.yaml").write_text(
        "# Included fragment\n- id: room\n  template: badge\n"
    )
    result = read_sources(tmp_path, "scene.yaml")
    assert result["error"] is None
    assert result["locations"]["ids"]["room"] == [
        {
            "filename": "parts/one.yaml",
            "line": 2,
            "column": 3,
            "kind": "instance",
            "template": "badge",
        }
    ]
    assert result["locations"]["templates"]["badge"][0]["line"] == 1
    assert result["locations"]["ids"]["child"][0]["filename"] == "library.yaml"
    assert (
        "room/child" not in result["locations"]["ids"]
    )  # no fake generated provenance
    assert read_sources(tmp_path, "scene.yaml", locations=False)["locations"] == {}


def test_alias_cycles_unknown_tags_broken_yaml_and_duplicate_ids_are_safe(tmp_path):
    docs = {
        tmp_path / "aliases.yaml": (
            b"a: &a {id: repeated, child: *a}\nb: *a\nc: {id: repeated}\n"
            b"d: !python/object unsafe\n"
        ),
        tmp_path / "broken.yaml": b"[unclosed",
    }
    result = source_locations(tmp_path, docs)
    assert len(result["ids"]["repeated"]) == 2
    assert result["warnings"]


def test_location_limits_do_not_expand_aliases(tmp_path):
    raw = "x: " + "[" * 70 + "{id: deep}" + "]" * 70
    result = source_locations(tmp_path, {tmp_path / "deep.yaml": raw.encode()})
    assert result["warnings"] and not result["ids"]
    result = source_locations(
        tmp_path,
        {
            tmp_path / "many.yaml": (
                "\n".join(f"- {{id: x{i}}}" for i in range(5000))
            ).encode()
        },
    )
    assert len(result["ids"]) == 4096 and result["warnings"]


def test_template_location_budget_is_checked_inside_library_mapping(tmp_path):
    raw = "\n".join(f"x{i}: {{layer: {{text: Hi}}}}" for i in range(5000))
    result = source_locations(tmp_path, {tmp_path / "big.yaml": raw.encode()})
    assert len(result["templates"]) == 4096 and result["warnings"]
