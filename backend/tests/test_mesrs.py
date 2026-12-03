import csv
import json
from datetime import date
from pathlib import Path

import pytest

from app.catalog.importer import import_catalog
from app.catalog.mesrs import SOURCE_URL, ConvertError, convert, main

VERIFIED = date(2026, 12, 3)

INSTITUTIONS = ("code,name_fr,name_ar,city,website,contact_phone,contact_email,source_url,verified_on,status,basis\n"
                "TA,Institut Test A,,,,,,,,draft,\n")
PROGRAMS = ("code,institution_code,name_fr,name_ar,degree_level,duration_years,teaching_language,annual_fee_mru,"
            "places,description_fr,description_ar,source_url,verified_on,status,basis\n"
            "TA-INFO,TA,Informatique,معلوماتية,licence,,,,,,,,,draft,\n"
            "TA-ESP,TA,Ingénieur,مهندس,ingenieur,,,,,,,,,draft,\n")
RULES_HEADER = ("program_code,accepted_series,selection_method,exam_info_fr,exam_info_ar,application_deadline,"
                "source_url,verified_on,status,basis\n")
EXAM_RULE = "TA-ESP,M;SN,exam,Concours,,,https://ta.example.test,2026-12-01,draft,concours\n"


def rank(series, capacity, is_full, first, last, n):
    return {"bac_serie": series, "capacity": capacity, "is_full": is_full, "first_rank": first,
            "last_rank": last, "total_affected_students": n, "feeding_label_fr": "x", "feeding_label_ar": "x"}


def degree(code, academic_year, ranks, university="TU", label="Informatique"):
    return {"academic_year": academic_year, "degree_code": code, "degree_label_fr": label,
            "degree_label_ar": "معلوماتية", "institution_code": "TA", "institution_name_fr": "Institut A",
            "institution_name_ar": "", "university_code": university, "total_affected_students": 0,
            "ranks": ranks}


@pytest.fixture
def setup(tmp_path):
    json_dir, out = tmp_path / "json", tmp_path / "out"
    json_dir.mkdir()
    out.mkdir()
    (json_dir / "lic_2025.json").write_text(json.dumps([
        degree("TU-INFO", "2025-2026", [rank("M", 0, True, 12, 480, 33), rank("SN", 20, False, 5, 900, 18)]),
    ]), encoding="utf-8")
    (json_dir / "lic_2026.json").write_text(json.dumps([
        degree("TU-INFO", "2026-2027", [rank("M", 30, True, 126, 430, 30), rank("TM", 2, True, 11, 12, 2)]),
        degree("TU-DROIT", "2026-2027", [rank("LO", 100, True, 1, 1500, 100)], label="Droit (en arabe)"),
        degree("XX-OTHER", "2026-2027", [rank("SN", 10, True, 1, 50, 10)], university="OTHER"),
    ]), encoding="utf-8")
    (out / "institutions.csv").write_text(INSTITUTIONS, encoding="utf-8")
    (out / "programs.csv").write_text(PROGRAMS, encoding="utf-8")
    (out / "admission_rules.csv").write_text(RULES_HEADER + EXAM_RULE, encoding="utf-8")
    map_path = tmp_path / "map.csv"
    map_path.write_text("program_code,mesrs_degree_code,match_basis\nTA-INFO,TU-INFO,noms identiques\n",
                        encoding="utf-8")
    return json_dir, map_path, out


def run(setup):
    json_dir, map_path, out = setup
    return convert(json_dir, map_path, out, VERIFIED, universities=("TU",))


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_mapping_applied_and_values_copied_exactly(setup):
    run(setup)
    rows = read(setup[2] / "cutoff_history.csv")
    assert [(r["program_code"], r["year"], r["bac_series"]) for r in rows] == [
        ("TA-INFO", "2025", "M"), ("TA-INFO", "2025", "SN"), ("TA-INFO", "2026", "M"), ("TA-INFO", "2026", "TM")]
    m2026 = rows[2]
    assert (m2026["first_admitted_rank"], m2026["last_admitted_rank"], m2026["capacity"], m2026["is_full"]) == (
        "126", "430", "30", "true")
    sn2025 = rows[1]
    assert (sn2025["first_admitted_rank"], sn2025["last_admitted_rank"], sn2025["capacity"], sn2025["is_full"]) == (
        "5", "900", "20", "false")
    assert all(r["status"] == "draft" and r["source_url"] == SOURCE_URL and r["verified_on"] == "2026-12-03"
               for r in rows)
    assert m2026["basis"] == ("API publique /api/affectations/stats/lic/2026/ consultée le 2026-12-03 ; "
                              "capacité 30, 30 orientés")


def test_capacity_zero_with_placements_is_unknown_fill(setup):
    """R19: source capacity 0 with students placed = capacity not published, fill unknown."""
    run(setup)
    m2025 = read(setup[2] / "cutoff_history.csv")[0]
    assert (m2025["program_code"], m2025["year"], m2025["bac_series"]) == ("TA-INFO", "2025", "M")
    assert (m2025["first_admitted_rank"], m2025["last_admitted_rank"], m2025["capacity"], m2025["is_full"]) == (
        "12", "480", "", "")  # the source said capacity 0, is_full true
    assert m2025["basis"] == ("API publique /api/affectations/stats/lic/2025/ consultée le 2026-12-03 ; "
                              "capacité non publiée (0 dans la source) ; remplissage inconnu ; 33 orientés")


def test_importer_stores_unknown_fill_as_null(setup, db):
    from sqlalchemy import select

    from app.db.models import CutoffHistory
    run(setup)
    assert import_catalog(db, setup[2]).errors == []
    row = db.scalar(select(CutoffHistory).where(CutoffHistory.year == 2025, CutoffHistory.bac_series == "M"))
    assert (row.capacity, row.is_full, row.last_admitted_rank) == (None, None, 480)


def test_unmapped_degree_skipped_and_reported(setup):
    report = run(setup)
    codes = {r["program_code"] for r in read(setup[2] / "cutoff_history.csv")}
    assert codes == {"TA-INFO"}
    assert len(report.unmapped) == 1  # XX-OTHER is outside the universities in scope
    assert "TU-DROIT" in report.unmapped[0] and "2026" in report.unmapped[0]


def test_accepted_series_union(setup):
    run(setup)
    rules = read(setup[2] / "admission_rules.csv")
    by_code = {r["program_code"]: r for r in rules}
    info = by_code["TA-INFO"]
    # M had capacity 0 in 2025 but 30 in 2026; SN 20 in 2025; TM 2 in 2026
    assert info["accepted_series"] == "M;SN;TM"
    assert info["basis"].startswith("Séries ayant une capacité publiée > 0 ou au moins un orienté ")
    assert (info["selection_method"], info["status"], info["source_url"]) == ("bac_ranking", "draft", SOURCE_URL)
    assert "2025, 2026" in info["basis"]
    # a rule the converter did not write is kept as is
    assert by_code["TA-ESP"]["selection_method"] == "exam"
    assert by_code["TA-ESP"]["basis"] == "concours"


def test_series_with_placements_but_capacity_zero_is_accepted(setup):
    """R19 / I1: M had capacity 0 (unpublished) in 2025 but 33 placed, and is absent in 2026."""
    json_dir = setup[0]
    (json_dir / "lic_2026.json").write_text(json.dumps([
        degree("TU-INFO", "2026-2027", [rank("TM", 2, True, 11, 12, 2)])]), encoding="utf-8")
    run(setup)
    rule = next(r for r in read(setup[2] / "admission_rules.csv") if r["program_code"] == "TA-INFO")
    assert rule["accepted_series"] == "M;SN;TM"
    cutoffs = read(setup[2] / "cutoff_history.csv")
    assert ("2025", "M") in {(r["year"], r["bac_series"]) for r in cutoffs}


def test_series_with_capacity_zero_and_nobody_placed_not_accepted(setup):
    json_dir = setup[0]
    (json_dir / "lic_2025.json").write_text(json.dumps([
        degree("TU-INFO", "2025-2026", [rank("LA", 0, True, 3, 9, 0), rank("SN", 20, False, 5, 900, 18)])]),
        encoding="utf-8")
    (json_dir / "lic_2026.json").write_text(json.dumps([]), encoding="utf-8")
    report = run(setup)
    rule = next(r for r in read(setup[2] / "admission_rules.csv") if r["program_code"] == "TA-INFO")
    assert rule["accepted_series"] == "SN"
    la = next(r for r in read(setup[2] / "cutoff_history.csv") if r["bac_series"] == "LA")
    assert (la["capacity"], la["is_full"]) == ("0", "true")  # placed 0 is allowed; copied as is
    assert any("LA: ranks published but 0 placed" in w for w in report.warnings)


def test_series_recorded_before_null_rank_row_is_skipped(setup):
    """I3: a rank item with no published first/last rank still counts for accepted_series."""
    json_dir = setup[0]
    (json_dir / "lic_2026.json").write_text(json.dumps([
        degree("TU-INFO", "2026-2027", [rank("LO", 40, False, None, None, 0), rank("LM", 0, False, 7, None, 3),
                                        rank("TM", 2, True, 11, 12, 2)])]), encoding="utf-8")
    (json_dir / "lic_2025.json").write_text(json.dumps([]), encoding="utf-8")
    report = run(setup)
    rule = next(r for r in read(setup[2] / "admission_rules.csv") if r["program_code"] == "TA-INFO")
    assert rule["accepted_series"] == "LM;LO;TM"  # LO: capacity 40; LM: 3 placed
    cutoffs = read(setup[2] / "cutoff_history.csv")
    assert {r["bac_series"] for r in cutoffs} == {"TM"}  # rows without ranks are skipped
    assert sum("no first/last rank published" in w for w in report.warnings) == 2


def test_program_with_only_null_rank_rows_gets_a_rule(setup):
    json_dir = setup[0]
    (json_dir / "lic_2026.json").write_text(json.dumps([
        degree("TU-INFO", "2026-2027", [rank("LO", 40, False, None, None, 0)])]), encoding="utf-8")
    (json_dir / "lic_2025.json").write_text(json.dumps([]), encoding="utf-8")
    run(setup)
    rule = next(r for r in read(setup[2] / "admission_rules.csv") if r["program_code"] == "TA-INFO")
    assert rule["accepted_series"] == "LO" and "pour 2026 " in rule["basis"]


def test_year_from_academic_year_must_match_file(setup):
    json_dir = setup[0]
    (json_dir / "lic_2026.json").write_text(json.dumps([
        degree("TU-INFO", "2025-2026", [rank("M", 30, True, 1, 4, 3)])]), encoding="utf-8")
    with pytest.raises(ConvertError, match="academic_year"):
        run(setup)


def test_idempotent_byte_identical(setup):
    out = setup[2]
    run(setup)
    first = {name: (out / name).read_bytes() for name in ("cutoff_history.csv", "admission_rules.csv")}
    run(setup)
    assert {name: (out / name).read_bytes() for name in first} == first


def test_map_to_unknown_program_rejected_and_nothing_written(setup):
    json_dir, map_path, out = setup
    map_path.write_text("program_code,mesrs_degree_code,match_basis\nTA-NOPE,TU-INFO,x\n", encoding="utf-8")
    with pytest.raises(ConvertError, match="TA-NOPE"):
        run(setup)
    assert not (out / "cutoff_history.csv").exists()


def test_duplicate_map_rows_rejected(setup):
    map_path = setup[1]
    map_path.write_text("program_code,mesrs_degree_code,match_basis\nTA-INFO,TU-INFO,x\nTA-INFO,TU-DROIT,y\n",
                        encoding="utf-8")
    with pytest.raises(ConvertError, match="TA-INFO"):
        run(setup)


def test_cli_requires_verified_on(setup, capsys):
    json_dir, map_path, out = setup
    with pytest.raises(SystemExit) as exc:
        main([str(json_dir), "--map", str(map_path), "--out", str(out), "--universities", "TU"])
    assert exc.value.code == 2 and "--verified-on" in capsys.readouterr().err
    assert not (out / "cutoff_history.csv").exists()


def test_cli_prints_unmapped(setup, capsys):
    json_dir, map_path, out = setup
    code = main([str(json_dir), "--map", str(map_path), "--out", str(out), "--verified-on", "2026-12-03",
                 "--universities", "TU"])
    assert code == 0
    printed = capsys.readouterr().out
    assert "TU-DROIT" in printed and "cutoff_history" in printed


def test_importer_dry_run_accepts_output(setup, db):
    out = setup[2]
    run(setup)
    report = import_catalog(db, out, dry_run=True)
    assert report.errors == []
    # 1 institution + 2 programs + 2 rules + 4 cutoffs
    assert report.created == 9
