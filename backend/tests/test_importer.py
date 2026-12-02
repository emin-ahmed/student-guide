import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.catalog.importer import import_catalog
from app.db.models import Institution, Program

FIXTURES = Path(__file__).parent / "fixtures" / "catalog"
HEADERS = {
    "institutions.csv": "code,name_fr,name_ar,city,website,contact_phone,contact_email,source_url,verified_on,status,basis",
    "programs.csv": "code,institution_code,name_fr,name_ar,degree_level,duration_years,teaching_language,annual_fee_mru,places,description_fr,description_ar,source_url,verified_on,status,basis",
    "admission_rules.csv": "program_code,accepted_series,selection_method,weights,min_average,exam_info_fr,exam_info_ar,application_deadline,source_url,verified_on,status,basis",
    "cutoff_history.csv": "program_code,year,bac_series,last_admitted_score,source_url,verified_on,status,basis",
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
    write(tmp_path, "programs.csv", "P1,TA,Prog,,licence,3,fr,,,,,,,draft,")
    write(tmp_path, "admission_rules.csv",
          "P1,D,lottery,moyenne:1,,,,,,,draft,",  # line 2: unknown method
          "NOPE,D,open,moyenne:1,,,,,,,draft,",  # line 3: unknown program
          "P1,D,open,,,,,,,,draft,",  # line 4: empty weights
          "P1,D,open,moyenne:0,,,,,,,draft,",  # line 5: weights sum 0
          "P1,D,open,moyenne=1,,,,,,,draft,")  # line 6: bad weights format
    write(tmp_path, "cutoff_history.csv", "P1,2023,D,abc,,,draft,")  # line 2
    report = import_catalog(db, tmp_path)
    errs = "\n".join(report.errors)
    for prefix in ("institutions.csv:3:", "admission_rules.csv:2:", "admission_rules.csv:3:",
                   "admission_rules.csv:4:", "admission_rules.csv:5:", "admission_rules.csv:6:",
                   "cutoff_history.csv:2:"):
        assert prefix in errs, errs
    assert len(report.errors) == 7
    assert count(db, Institution) == 0  # errors: nothing committed


def test_dry_run_writes_nothing(db):
    report = import_catalog(db, FIXTURES, dry_run=True)
    assert report.errors == [] and report.created == 18
    assert count(db, Institution) == 0
    assert count(db, Program) == 0


def test_reimport_keeps_approved(db, tmp_path):
    write(tmp_path, "institutions.csv", "TA,Institut Test A,,,,,,,,draft,")
    write(tmp_path, "programs.csv", "P1,TA,Prog v1,,licence,3,fr,,,,,,,draft,")
    assert import_catalog(db, tmp_path).created == 2
    program = db.scalar(select(Program).where(Program.code == "P1"))
    program.status = "official"
    db.commit()

    write(tmp_path, "programs.csv", "P1,TA,Prog v2,,licence,3,fr,,,,,,,draft,")
    report = import_catalog(db, tmp_path)
    assert report.skipped == 1 and report.updated == 1  # institution is still draft
    db.refresh(program)
    assert (program.status, program.name_fr) == ("official", "Prog v1")

    report = import_catalog(db, tmp_path, overwrite=True)
    assert report.skipped == 0
    db.refresh(program)
    assert (program.status, program.name_fr) == ("draft", "Prog v2")


def test_missing_folder_is_an_error(db, tmp_path):
    assert import_catalog(db, tmp_path / "nope").errors
