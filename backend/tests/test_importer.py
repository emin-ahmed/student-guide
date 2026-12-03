import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.catalog.importer import import_catalog
from app.db.models import CutoffHistory, Institution, Program

FIXTURES = Path(__file__).parent / "fixtures" / "catalog"
HEADERS = {
    "institutions.csv": "code,name_fr,name_ar,city,website,contact_phone,contact_email,source_url,verified_on,status,basis",
    "programs.csv": "code,institution_code,name_fr,name_ar,degree_level,duration_years,teaching_language,annual_fee_mru,places,description_fr,description_ar,source_url,verified_on,status,basis",
    "admission_rules.csv": "program_code,accepted_series,selection_method,exam_info_fr,exam_info_ar,application_deadline,source_url,verified_on,status,basis",
    "cutoff_history.csv": "program_code,year,bac_series,first_admitted_rank,last_admitted_rank,capacity,is_full,source_url,verified_on,status,basis",
}


def write(folder: Path, name: str, *rows: str):
    (folder / name).write_text("\n".join([HEADERS[name], *rows]) + "\n", encoding="utf-8")


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_import_creates_rows(db):
    report = import_catalog(db, FIXTURES)
    assert report.errors == []
    assert (report.created, report.updated, report.skipped) == (18, 0, 0)
    assert count(db, Institution) == 3
    assert count(db, Program) == 5


def test_import_reports_bad_rows(db, tmp_path):
    write(tmp_path, "institutions.csv",
          "TA,Institut Test A,,,,,,,,official,",
          "TE,Institut Test E,,,,,,,,estimate,")  # line 3: estimate without basis
    write(tmp_path, "programs.csv", "P1,TA,Prog,برنامج,licence,3,fr,,,,,,,draft,")
    write(tmp_path, "admission_rules.csv",
          "P1,D,lottery,,,,,,,draft,",  # line 2: unknown method
          "NOPE,D,open,,,,,,,draft,",  # line 3: unknown program
          "P1,,open,,,,,,,draft,")  # line 4: no series
    write(tmp_path, "cutoff_history.csv",
          "P1,2023,D,,abc,100,true,,,draft,",  # line 2: rank not a number
          "P1,2023,D,,100,100,maybe,,,draft,",  # line 3: is_full not true/false
          "P1,2023,D,500,100,100,true,,,draft,",  # line 4: first > last
          "P1,2023,,,100,100,true,,,draft,")  # line 5: series required
    report = import_catalog(db, tmp_path)
    errs = "\n".join(report.errors)
    for prefix in ("institutions.csv:3:", "admission_rules.csv:2:", "admission_rules.csv:3:",
                   "admission_rules.csv:4:", "cutoff_history.csv:2:", "cutoff_history.csv:3:",
                   "cutoff_history.csv:4:", "cutoff_history.csv:5:"):
        assert prefix in errs, errs
    assert len(report.errors) == 8, errs
    assert count(db, Institution) == 0  # errors: nothing committed


def test_dry_run_writes_nothing(db):
    report = import_catalog(db, FIXTURES, dry_run=True)
    assert report.errors == [] and report.created == 18
    assert count(db, Institution) == 0
    assert count(db, Program) == 0


def test_reimport_keeps_approved(db, tmp_path):
    write(tmp_path, "institutions.csv", "TA,Institut Test A,,,,,,,,draft,")
    write(tmp_path, "programs.csv", "P1,TA,Prog v1,برنامج,licence,3,fr,,,,,,,draft,")
    assert import_catalog(db, tmp_path).created == 2
    program = db.scalar(select(Program).where(Program.code == "P1"))
    program.status = "official"
    db.commit()

    write(tmp_path, "programs.csv", "P1,TA,Prog v2,برنامج,licence,3,fr,,,,,,,draft,")
    report = import_catalog(db, tmp_path)
    assert report.skipped == 1 and report.updated == 1  # institution is still draft
    db.refresh(program)
    assert (program.status, program.name_fr) == ("official", "Prog v1")

    # --overwrite alone may not turn the approval back into a draft: refused, nothing written
    report = import_catalog(db, tmp_path, overwrite=True)
    assert report.approval_resets == ["program P1: official -> draft"]
    db.refresh(program)
    assert (program.status, program.name_fr) == ("official", "Prog v1")

    report = import_catalog(db, tmp_path, overwrite=True, reset_approved=True)
    assert report.skipped == 0 and report.approval_resets == [] and report.errors == []
    db.refresh(program)
    assert (program.status, program.name_fr) == ("draft", "Prog v2")


def test_overwrite_keeps_status_of_approved_rows(db, tmp_path):
    """--overwrite replaces an approved row's values when the CSV keeps its status."""
    write(tmp_path, "institutions.csv", "TA,Institut Test A,,,,,,https://a.example.test,,official,")
    write(tmp_path, "programs.csv", "P1,TA,Prog v1,برنامج,licence,3,fr,,,,,,,draft,")
    assert import_catalog(db, tmp_path).errors == []
    write(tmp_path, "institutions.csv", "TA,Institut Test A v2,,,,,,https://a.example.test,,official,")
    report = import_catalog(db, tmp_path, overwrite=True)
    assert report.approval_resets == [] and report.errors == [] and report.updated == 2
    inst = db.scalar(select(Institution).where(Institution.code == "TA"))
    assert (inst.status, inst.name_fr) == ("official", "Institut Test A v2")


def test_overwrite_refuses_every_status_change_of_approved_rows(db, tmp_path):
    write(tmp_path, "institutions.csv", "TA,Institut Test A,,,,,,,,draft,", "TB,Institut Test B,,,,,,,,draft,")
    write(tmp_path, "programs.csv", "P1,TA,Prog,برنامج,licence,3,fr,,,,,,,draft,")
    write(tmp_path, "cutoff_history.csv", "P1,2023,D,,450,120,true,,,draft,")
    assert import_catalog(db, tmp_path).errors == []
    inst = db.scalar(select(Institution).where(Institution.code == "TA"))
    inst.status = "official"
    cutoff = db.scalar(select(CutoffHistory))
    cutoff.status, cutoff.basis = "estimate", "estimation"
    db.commit()
    write(tmp_path, "institutions.csv", "TA,Institut Test A,,,,,,,,draft,", "TB,Institut Test B v2,,,,,,,,draft,")
    write(tmp_path, "cutoff_history.csv", "P1,2023,D,,460,120,true,https://a.example.test/c,,official,")
    for dry_run in (True, False):
        report = import_catalog(db, tmp_path, overwrite=True, dry_run=dry_run)
        assert report.approval_resets == ["institution TA: official -> draft",
                                          "cutoff P1 2023 D: estimate -> official"]
    db.expire_all()
    assert db.scalar(select(Institution).where(Institution.code == "TB")).name_fr == "Institut Test B"  # rolled back
    assert db.scalar(select(CutoffHistory)).last_admitted_rank == 450


def test_reset_approved_needs_overwrite(db, tmp_path):
    with pytest.raises(ValueError):
        import_catalog(db, tmp_path, reset_approved=True)


def test_cli_lists_refused_rows(db, tmp_path, capsys, monkeypatch):
    from app.catalog import importer
    import app.db.models as models
    write(tmp_path, "institutions.csv", "TA,Institut Test A,,,,,,,,draft,")
    assert import_catalog(db, tmp_path).errors == []
    db.scalar(select(Institution)).status = "official"
    db.commit()

    class Ctx:
        def __enter__(self):
            return db

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(models, "SessionLocal", lambda: Ctx())
    assert importer.main([str(tmp_path), "--overwrite"]) == 1
    err = capsys.readouterr().err
    assert "institution TA: official -> draft" in err and "--reset-approved" in err
    with pytest.raises(SystemExit):
        importer.main([str(tmp_path), "--reset-approved"])
    assert importer.main([str(tmp_path), "--overwrite", "--reset-approved"]) == 0
    db.expire_all()
    assert db.scalar(select(Institution)).status == "draft"


def test_missing_folder_is_an_error(db, tmp_path):
    assert import_catalog(db, tmp_path / "nope").errors


def seed(tmp_path):
    write(tmp_path, "institutions.csv", "TA,Institut Test A,معهد,,,,,,,draft,")
    write(tmp_path, "programs.csv", "P1,TA,Prog,برنامج,licence,3,fr,,,,,,,draft,")


def test_nonfinite_and_fractional_ranks_rejected(db, tmp_path):
    seed(tmp_path)
    write(tmp_path, "cutoff_history.csv",
          "P1,2023,D,,NaN,,true,,,draft,", "P1,2023,D,,Infinity,,true,,,draft,",
          "P1,2023,D,,12.5,,true,,,draft,", "P1,2023,D,,0,,true,,,draft,",
          "P1,2023,D,,-4,,true,,,draft,", "P1,2023,D,,,,true,,,draft,")
    report = import_catalog(db, tmp_path)
    assert len(report.errors) == 6, report.errors
    for n in range(2, 8):
        assert f"cutoff_history.csv:{n}:" in "\n".join(report.errors)


def test_cutoff_row_round_trip(db, tmp_path):
    seed(tmp_path)
    write(tmp_path, "cutoff_history.csv",
          "P1,2023,D,1,450,120,false,https://a.example.test/c,2026-01-15,official,",
          "P1,2023,C,,50,,true,,,draft,")
    assert import_catalog(db, tmp_path).errors == []
    c = db.scalar(select(CutoffHistory).where(CutoffHistory.bac_series == "D"))
    assert (c.first_admitted_rank, c.last_admitted_rank, c.capacity, c.is_full) == (1, 450, 120, False)


def test_blank_is_full_means_unknown_fill(db, tmp_path):
    """Blank is_full (and capacity): fill unknown, stored as NULL (spec 2026-12-03b)."""
    seed(tmp_path)
    write(tmp_path, "cutoff_history.csv",
          "P1,2025,SN,30,2444,,,https://a.example.test/c,2026-12-03,draft,capacité non publiée")
    report = import_catalog(db, tmp_path)
    assert report.errors == [] and report.created == 3
    c = db.scalar(select(CutoffHistory))
    assert (c.last_admitted_rank, c.capacity, c.is_full) == (2444, None, None)


def test_invalid_utf8_is_reported_not_raised(db, tmp_path):
    seed(tmp_path)
    (tmp_path / "procedures.csv").write_bytes(b"code,name_fr\nPR1,\xff\xfe\n")
    report = import_catalog(db, tmp_path)
    assert report.errors and "procedures.csv" in report.errors[0]
    assert count(db, Institution) == 0


def test_unexpected_db_error_is_reported(db, tmp_path):
    seed(tmp_path)
    write(tmp_path, "programs.csv", "P1,TA,Prog,برنامج,licence,3,fr,3000000000,,,,,,draft,")  # int overflow
    report = import_catalog(db, tmp_path)
    assert report.errors and report.errors[0].startswith("programs.csv:2:")
    assert count(db, Institution) == 0


def test_names_required(db, tmp_path):
    seed(tmp_path)
    write(tmp_path, "programs.csv", "P2,TA,Prog,,licence,3,fr,,,,,,,draft,", "P3,TA,,برنامج,licence,3,fr,,,,,,,draft,")
    (tmp_path / "procedures.csv").write_text(
        "code,institution_code,name_fr,name_ar,steps_fr,steps_ar,documents_fr,documents_ar,deadline,"
        "office_contact,source_url,verified_on,status,basis\nPR1,,Nom,,,,,,,,,,draft,\n", encoding="utf-8")
    errs = import_catalog(db, tmp_path).errors
    assert len(errs) == 3 and any(e.startswith("procedures.csv:2:") for e in errs), errs


@pytest.mark.parametrize("program_row,rule_or_cutoff", [
    ("P1,TA,Prog,برنامج,licence,0,fr,,,,,,,draft,", None),
    ("P1,TA,Prog,برنامج,licence,3,fr,-1,,,,,,draft,", None),
    ("P1,TA,Prog,برنامج,licence,3,fr,,-5,,,,,draft,", None),
    ("P1,TA,Prog,برنامج,licence,3,fr,,,,,,,draft,", "P1,1999,D,,12,,true,,,draft,"),
    ("P1,TA,Prog,برنامج,licence,3,fr,,,,,,,draft,", "P1,2023,D,,0,,true,,,draft,"),
])
def test_range_checks(db, tmp_path, program_row, rule_or_cutoff):
    seed(tmp_path)
    write(tmp_path, "programs.csv", program_row)
    if rule_or_cutoff:
        write(tmp_path, "cutoff_history.csv", rule_or_cutoff)
    report = import_catalog(db, tmp_path)
    assert len(report.errors) == 1, report.errors
