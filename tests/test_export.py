"""Tests for CSV/TXT/JSON export helpers, including singleton metadata."""

from megapack.export import build_json_export, tickets_to_csv, tickets_to_txt

TICKETS = [[6, 10, 20, 30, 40, 50], [1, 2, 3, 4, 5, 23], [7, 8, 9, 11, 12, 27]]


def test_csv_without_singletons_has_no_extra_column():
    content = tickets_to_csv(TICKETS)
    header = content.splitlines()[0]
    assert header == "bilhete,d1,d2,d3,d4,d5,d6"


def test_csv_with_singletons_marks_matching_rows():
    content = tickets_to_csv(TICKETS, singletons=[6, 23, 27])
    lines = content.splitlines()
    assert lines[0] == "bilhete,d1,d2,d3,d4,d5,d6,singleton"
    assert lines[1].endswith(",06")
    assert lines[2].endswith(",23")
    assert lines[3].endswith(",27")


def test_csv_singleton_column_empty_for_non_matching_rows():
    tickets = [[1, 2, 3, 4, 5, 6], [10, 11, 12, 13, 14, 15]]
    content = tickets_to_csv(tickets, singletons=[6])
    lines = content.splitlines()
    assert lines[1].endswith(",06")
    assert lines[2].endswith(",")


def test_txt_without_singletons_is_unchanged():
    content = tickets_to_txt(TICKETS)
    lines = content.strip().splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("Jogo 01: ")
    assert "singleton" not in content.lower()


def test_txt_with_singletons_has_header_and_markers():
    content = tickets_to_txt(TICKETS, singletons=[6, 23, 27], singletons_mode="distribuido")
    lines = content.strip().splitlines()
    assert lines[0].startswith("# Dezenas únicas")
    assert "06" in lines[0] and "23" in lines[0] and "27" in lines[0]
    assert "distribuído" in lines[0]
    game_lines = [l for l in lines if l.startswith("Jogo ")]
    assert len(game_lines) == 3
    assert "singleton 06" in game_lines[0]
    assert "singleton 23" in game_lines[1]
    assert "singleton 27" in game_lines[2]


def test_txt_concentrado_mode_label():
    content = tickets_to_txt([[1, 6, 23, 27, 40, 50]], singletons=[6, 23, 27], singletons_mode="concentrado")
    assert "modo: concentrado" in content


def test_json_export_passes_through_meta_singletons():
    meta = {"singletons_placed": [6, 23, 27], "singletons_mode": "distribuido"}
    payload = build_json_export(TICKETS, audit={"valid": True}, meta=meta)
    assert payload["metadata"]["singletons_placed"] == [6, 23, 27]
    assert payload["metadata"]["singletons_mode"] == "distribuido"


def test_csv_with_owners_annotates_shared_and_string_keys():
    tickets = [[1, 9, 25, 42, 50, 60], [10, 11, 12, 13, 14, 15]]
    owners = {"1": ["Alice"], "42": ["Alice", "Esau"]}
    content = tickets_to_csv(tickets, singletons=[1, 42], owners=owners)
    lines = content.splitlines()
    assert lines[0] == "bilhete,d1,d2,d3,d4,d5,d6,singleton"
    assert lines[1].endswith(",01 (Alice); 42 (Alice+Esau)")
    assert lines[2].endswith(",")


def test_txt_with_owners_header_and_suffix():
    tickets = [[1, 9, 25, 42, 50, 60], [10, 11, 12, 13, 14, 15]]
    owners = {1: ["Alice"], 42: ["Alice", "Esau"]}
    content = tickets_to_txt(tickets, singletons=[1, 42], owners=owners)
    lines = content.strip().splitlines()
    assert lines[0].startswith("# Dezenas priorizadas (bolão):")
    assert "01 (Alice)" in lines[0]
    assert "42 (Alice+Esau)" in lines[0]
    assert "<- 01 (Alice), 42 (Alice+Esau)" in lines[2]
    assert "<-" not in lines[3]
