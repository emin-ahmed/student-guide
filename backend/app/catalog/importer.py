"""CSV -> database import. Usage: python -m app.catalog.importer <folder> [--overwrite] [--dry-run]

Rows upsert by natural key. An existing row whose status is not 'draft' is left
alone (counted as skipped) unless overwrite is set, so approvals made in the
admin are never reset by re-running the import.
"""
import argparse
import csv
import sys
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.repository import parse_weights
from app.db.models import AdmissionRule, CutoffHistory, Institution, Procedure, Program

STATUSES = ("draft", "official", "estimate")
METHODS = ("bac_ranking", "exam", "dossier", "open")


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


class RowError(ValueError):
    pass


def _text(row, key):
    return (row.get(key) or "").strip() or None


def _required(row, key):
    value = _text(row, key)
    if value is None:
        raise RowError(f"{key} is required")
    return value


def _int(row, key, minimum=None, maximum=None):
    value = _text(row, key)
    if value is None:
        return None
    try:
        number = int(value)
    except ValueError:
        raise RowError(f"{key} must be an integer, got {value!r}") from None
    if (minimum is not None and number < minimum) or (maximum is not None and number > maximum):
        raise RowError(f"{key} out of range, got {value!r}")
    return number


def _score(row, key, required=False):
    value = _required(row, key) if required else _text(row, key)
    if value is None:
        return None
    try:
        number = Decimal(value.replace(",", "."))
    except InvalidOperation:
        raise RowError(f"{key} must be a number, got {value!r}") from None
    if not number.is_finite() or not 0 <= number <= 20:
        raise RowError(f"{key} must be between 0 and 20, got {value!r}")
    return number


def _date(row, key):
    value = _text(row, key)
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise RowError(f"{key} must be an ISO date (YYYY-MM-DD), got {value!r}") from None


def _fact(row) -> dict:
    status = _text(row, "status") or "draft"
    if status not in STATUSES:
        raise RowError(f"status must be one of {'|'.join(STATUSES)}, got {status!r}")
    basis = _text(row, "basis")
    if status == "estimate" and not basis:
        raise RowError("estimate rows need a basis")
    return {"source_url": _text(row, "source_url"), "verified_on": _date(row, "verified_on"),
            "status": status, "basis": basis}


class _Importer:
    def __init__(self, session: Session, overwrite: bool):
        self.session, self.overwrite, self.report = session, overwrite, ImportReport()

    def _upsert(self, model, where, values: dict):
        existing = self.session.scalar(select(model).where(*where))
        if existing is None:
            self.session.add(model(**values))
            self.report.created += 1
        elif existing.status != "draft" and not self.overwrite:
            self.report.skipped += 1
        else:
            for key, value in values.items():
                setattr(existing, key, value)
            self.report.updated += 1
        self.session.flush()

    def _lookup(self, model, code, what):
        obj = self.session.scalar(select(model).where(model.code == code))
        if obj is None:
            raise RowError(f"unknown {what} code {code!r}")
        return obj

    def run(self, folder: Path):
        for name, handler in (
            ("institutions.csv", self.institution), ("programs.csv", self.program),
            ("admission_rules.csv", self.rule), ("cutoff_history.csv", self.cutoff),
            ("procedures.csv", self.procedure),
        ):
            path = folder / name
            if not path.exists():
                continue
            try:
                self._read(name, path, handler)
            except Exception as exc:  # UnicodeDecodeError, csv.Error, ...
                self.report.errors.append(f"{name}: {type(exc).__name__}: {exc}")

    def _read(self, name, path, handler):
        with path.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                try:
                    with self.session.begin_nested():
                        handler(row)
                except RowError as exc:
                    self.report.errors.append(f"{name}:{reader.line_num}: {exc}")
                except Exception as exc:  # e.g. IntegrityError; savepoint already rolled back
                    self.report.errors.append(f"{name}:{reader.line_num}: {type(exc).__name__}: {exc}")

    def institution(self, row):
        code = _required(row, "code")
        values = {"code": code, "name_fr": _required(row, "name_fr"), "name_ar": _text(row, "name_ar"),
                  "city": _text(row, "city"), "website": _text(row, "website"),
                  "contact_phone": _text(row, "contact_phone"), "contact_email": _text(row, "contact_email"),
                  **_fact(row)}
        self._upsert(Institution, [Institution.code == code], values)

    def program(self, row):
        code = _required(row, "code")
        inst = self._lookup(Institution, _required(row, "institution_code"), "institution")
        values = {"code": code, "institution_id": inst.id,
                  **{k: _text(row, k) for k in ("degree_level", "teaching_language", "description_fr", "description_ar")},
                  "name_fr": _required(row, "name_fr"), "name_ar": _required(row, "name_ar"),
                  "duration_years": _int(row, "duration_years", minimum=1), "annual_fee_mru": _int(row, "annual_fee_mru", minimum=0),
                  "places": _int(row, "places", minimum=0), **_fact(row)}
        self._upsert(Program, [Program.code == code], values)

    def rule(self, row):
        program = self._lookup(Program, _required(row, "program_code"), "program")
        method = _required(row, "selection_method")
        if method not in METHODS:
            raise RowError(f"selection_method must be one of {'|'.join(METHODS)}, got {method!r}")
        series = [s.strip() for s in _required(row, "accepted_series").split(";") if s.strip()]
        if not series:
            raise RowError("accepted_series is required")
        try:
            parse_weights(_text(row, "weights"))
        except ValueError as exc:
            raise RowError(str(exc)) from None
        values = {"program_id": program.id, "accepted_series": ";".join(series),
                  "selection_method": method, "weights": _text(row, "weights"),
                  "min_average": _score(row, "min_average"),
                  "exam_info_fr": _text(row, "exam_info_fr"), "exam_info_ar": _text(row, "exam_info_ar"),
                  "application_deadline": _date(row, "application_deadline"), **_fact(row)}
        self._upsert(AdmissionRule, [AdmissionRule.program_id == program.id], values)

    def cutoff(self, row):
        program = self._lookup(Program, _required(row, "program_code"), "program")
        year, series = _int(row, "year", 2000, 2100), _text(row, "bac_series")
        if year is None:
            raise RowError("year is required")
        values = {"program_id": program.id, "year": year, "bac_series": series,
                  "last_admitted_score": _score(row, "last_admitted_score", required=True), **_fact(row)}
        where = [CutoffHistory.program_id == program.id, CutoffHistory.year == year,
                 CutoffHistory.bac_series.is_(None) if series is None else CutoffHistory.bac_series == series]
        self._upsert(CutoffHistory, where, values)

    def procedure(self, row):
        code = _required(row, "code")
        inst_code = _text(row, "institution_code")
        inst = self._lookup(Institution, inst_code, "institution") if inst_code else None
        values = {"code": code, "institution_id": inst.id if inst else None,
                  **{k: _text(row, k) for k in ("steps_fr", "steps_ar", "documents_fr", "documents_ar",
                                                "deadline", "office_contact")},
                  "name_fr": _required(row, "name_fr"), "name_ar": _required(row, "name_ar"),
                  **_fact(row)}
        self._upsert(Procedure, [Procedure.code == code], values)


def import_catalog(session: Session, folder: Path, overwrite: bool = False,
                   dry_run: bool = False) -> ImportReport:
    """Import the CSVs in folder. Commits the given session on success, rolls it back
    on any error or dry_run."""
    folder = Path(folder)
    importer = _Importer(session, overwrite)
    if not folder.is_dir():
        importer.report.errors.append(f"{folder}: not a directory")
        return importer.report
    try:
        importer.run(folder)
    except Exception as exc:
        importer.report.errors.append(f"{folder}: {type(exc).__name__}: {exc}")
    if importer.report.errors or dry_run:
        session.rollback()
    else:
        session.commit()
    return importer.report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import catalog CSVs into the database")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--overwrite", action="store_true", help="also replace rows already approved")
    parser.add_argument("--dry-run", action="store_true", help="validate only, write nothing")
    args = parser.parse_args(argv)
    from app.db.models import SessionLocal
    with SessionLocal() as session:
        report = import_catalog(session, args.folder, overwrite=args.overwrite, dry_run=args.dry_run)
    print(f"created={report.created} updated={report.updated} skipped={report.skipped} "
          f"errors={len(report.errors)}{' (dry run)' if args.dry_run else ''}")
    for error in report.errors:
        print(error, file=sys.stderr)
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
