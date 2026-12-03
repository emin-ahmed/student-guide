"""Ministry published ranks -> catalog CSVs.

Usage: python -m app.catalog.mesrs <json_dir> --map data/catalog/mesrs_program_map.csv
           --out data/catalog/ --verified-on YYYY-MM-DD [--universities UNKC,SUPNUM]

--verified-on is the date the JSON was fetched; it is required so a re-run never claims a
fetch date it did not do.

<json_dir> holds the public responses of GET /api/affectations/stats/lic/{year}/ saved as
lic_{year}.json. Only degrees listed in the map are converted; a match is never guessed.
Degrees of the universities in scope that the map lacks are reported, not converted.

Unpublished capacities (spec amendment 2026-12-03b, ruling R19): a source capacity of 0 with
students placed means "capacity not published", and its is_full carries no information. Such a
row is written with capacity and is_full blank (fill unknown). A series is accepted when it had
a published capacity > 0 or at least one placed student in a fetched year.

Rewrites cutoff_history.csv and the bac_ranking rows of admission_rules.csv that this
converter wrote before (source_url = SOURCE_URL). Rows written by hand are kept as is;
a hand-written row for a program/year/series the converter would write is an error.
Deterministic: same inputs, byte-identical outputs. Nothing is written on error.
"""
import argparse
import csv
import io
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

SOURCE_URL = "https://etudiants-mesrs.app/affectations-stats"
SERIES = ("M", "SN", "TM", "TS", "LO", "LM", "LA")
CUTOFF_HEADER = ["program_code", "year", "bac_series", "first_admitted_rank", "last_admitted_rank",
                 "capacity", "is_full", "source_url", "verified_on", "status", "basis"]
RULE_HEADER = ["program_code", "accepted_series", "selection_method", "exam_info_fr", "exam_info_ar",
               "application_deadline", "source_url", "verified_on", "status", "basis"]
MAP_HEADER = ["program_code", "mesrs_degree_code", "match_basis"]


class ConvertError(ValueError):
    pass


@dataclass
class ConvertReport:
    cutoffs: int = 0
    rules: int = 0
    kept_cutoffs: int = 0
    kept_rules: int = 0
    per_year: dict = field(default_factory=dict)  # year -> generated cutoff rows
    unmapped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _read_csv(path: Path, header: list[str]) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != header:
            raise ConvertError(f"{path.name}: header must be {','.join(header)}, got {reader.fieldnames}")
        return list(reader)


def _load_map(map_path: Path, out_dir: Path) -> dict[str, str]:
    rows = _read_csv(map_path, MAP_HEADER)
    by_degree, programs = {}, set()
    for line, row in enumerate(rows, start=2):
        program, degree, basis = (row[k].strip() for k in MAP_HEADER)
        if not program or not degree or not basis:
            raise ConvertError(f"{map_path.name}:{line}: program_code, mesrs_degree_code and match_basis are required")
        if program in programs:
            raise ConvertError(f"{map_path.name}:{line}: program {program} is mapped twice")
        if degree in by_degree:
            raise ConvertError(f"{map_path.name}:{line}: degree {degree} is mapped twice")
        programs.add(program)
        by_degree[degree] = program
    catalog = out_dir / "programs.csv"
    if catalog.exists():
        with catalog.open(newline="", encoding="utf-8-sig") as fh:
            known = {row["code"].strip() for row in csv.DictReader(fh)}
        unknown = sorted(programs - known)
        if unknown:
            raise ConvertError(f"{map_path.name}: programs not in programs.csv: {', '.join(unknown)}")
    return by_degree


def _load_degrees(json_dir: Path) -> list[tuple[int, dict]]:
    """(api year param, degree) for every lic_{year}.json, in file order."""
    paths = sorted(json_dir.glob("lic_*.json"))
    if not paths:
        raise ConvertError(f"{json_dir}: no lic_<year>.json file")
    out = []
    for path in paths:
        match = re.fullmatch(r"lic_(\d{4})\.json", path.name)
        if not match:
            raise ConvertError(f"{path.name}: expected lic_<year>.json")
        param = int(match.group(1))
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ConvertError(f"{path.name}: expected a list of degrees")
        for degree in data:
            out.append((param, degree))
    return out


def _start_year(degree: dict, param: int) -> int:
    value = str(degree.get("academic_year", ""))
    match = re.fullmatch(r"(\d{4})-(\d{4})", value)
    if not match or int(match.group(2)) != int(match.group(1)) + 1:
        raise ConvertError(f"{degree.get('degree_code')}: bad academic_year {value!r}")
    year = int(match.group(1))
    if year != param:
        raise ConvertError(f"{degree.get('degree_code')}: academic_year {value} in lic_{param}.json")
    return year


_MAY_BE_ZERO = ("capacity", "total_affected_students")


def _positive_int(rank: dict, key: str, where: str) -> int:
    value = rank.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < (0 if key in _MAY_BE_ZERO else 1):
        raise ConvertError(f"{where}: {key} must be a whole number, got {value!r}")
    return value


def _label(degree: dict) -> str:
    return " ".join(str(degree.get("degree_label_fr") or "").split())


def _build(degrees, by_degree, universities, verified_on: str, report: ConvertReport):
    cutoffs: dict[tuple, dict] = {}
    series_ok: dict[str, set] = defaultdict(set)
    fetched: dict[str, set] = defaultdict(set)  # program -> years with at least one rank item
    labels: dict[str, set] = defaultdict(set)
    seen_degrees = set()
    for param, degree in degrees:
        code = degree.get("degree_code")
        year = _start_year(degree, param)
        program = by_degree.get(code)
        if program is None:
            if degree.get("university_code") in universities:
                report.unmapped.append(f"{year} {code} — {_label(degree)}")
            continue
        seen_degrees.add(code)
        labels[code].add(_label(degree))
        for rank in degree.get("ranks") or []:
            series = rank.get("bac_serie")
            where = f"lic_{param}.json {code} {series}"
            if series not in SERIES:
                raise ConvertError(f"{where}: unknown bac series {series!r}")
            capacity = _positive_int(rank, "capacity", where)
            placed = _positive_int(rank, "total_affected_students", where)
            # accepted series are recorded before any rank row is skipped
            fetched[program].add(year)
            if capacity > 0 or placed > 0:
                series_ok[program].add(series)
            if rank.get("first_rank") is None or rank.get("last_rank") is None:
                report.warnings.append(f"{where}: no first/last rank published, row skipped")
                continue
            first, last = _positive_int(rank, "first_rank", where), _positive_int(rank, "last_rank", where)
            if placed == 0:
                report.warnings.append(f"{where}: ranks published but 0 placed, copied as is")
            if first > last:
                raise ConvertError(f"{where}: first_rank {first} > last_rank {last}")
            if not isinstance(rank.get("is_full"), bool):
                raise ConvertError(f"{where}: is_full must be true or false, got {rank.get('is_full')!r}")
            key = (program, year, series)
            if key in cutoffs:
                raise ConvertError(f"{where}: duplicate row for {program} {year} {series}")
            source = f"API publique /api/affectations/stats/lic/{param}/ consultée le {verified_on}"
            if capacity == 0 and placed > 0:  # R19: capacity not published, fill unknown
                capacity_out, is_full_out = "", ""
                basis = (f"{source} ; capacité non publiée (0 dans la source) ; remplissage inconnu ; "
                         f"{placed} orientés")
            else:
                capacity_out, is_full_out = str(capacity), "true" if rank["is_full"] else "false"
                basis = f"{source} ; capacité {capacity}, {placed} orientés"
            cutoffs[key] = {
                "program_code": program, "year": str(year), "bac_series": series,
                "first_admitted_rank": str(first), "last_admitted_rank": str(last),
                "capacity": capacity_out, "is_full": is_full_out,
                "source_url": SOURCE_URL, "verified_on": verified_on, "status": "draft", "basis": basis,
            }
    for code in sorted(set(by_degree) - seen_degrees):
        report.warnings.append(f"map: degree {code} ({by_degree[code]}) is in none of the files")
    for code in sorted(labels):
        if len(labels[code]) > 1:
            report.warnings.append(f"{code}: label differs between years: {' | '.join(sorted(labels[code]))}")

    rules = {}
    for program in sorted(fetched):
        accepted = sorted(series_ok[program])
        if not accepted:
            report.warnings.append(f"{program}: no series with capacity > 0 or a placed student, "
                                   "no admission rule written")
            continue
        listed = ", ".join(str(y) for y in sorted(fetched[program]))
        rules[program] = {
            "program_code": program, "accepted_series": ";".join(accepted), "selection_method": "bac_ranking",
            "exam_info_fr": "", "exam_info_ar": "", "application_deadline": "",
            "source_url": SOURCE_URL, "verified_on": verified_on, "status": "draft",
            "basis": (f"Séries ayant une capacité publiée > 0 ou au moins un orienté dans les rangs publiés "
                      f"par le ministère pour {listed} "
                      f"(API publique /api/affectations/stats/lic/<année>/ consultée le {verified_on})"),
        }
    return cutoffs, rules


def _render(header: list[str], rows: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def convert(json_dir: Path, map_path: Path, out_dir: Path, verified_on: date,
            universities=("UNKC", "SUPNUM")) -> ConvertReport:
    json_dir, map_path, out_dir = Path(json_dir), Path(map_path), Path(out_dir)
    report = ConvertReport()
    by_degree = _load_map(map_path, out_dir)
    cutoffs, rules = _build(_load_degrees(json_dir), by_degree, set(universities),
                            verified_on.isoformat(), report)

    cutoff_path, rule_path = out_dir / "cutoff_history.csv", out_dir / "admission_rules.csv"
    kept_cutoffs = [r for r in (_read_csv(cutoff_path, CUTOFF_HEADER) if cutoff_path.exists() else [])
                    if r["source_url"].strip() != SOURCE_URL]
    for row in kept_cutoffs:
        key = (row["program_code"].strip(), int(row["year"]), row["bac_series"].strip())
        if key in cutoffs:
            raise ConvertError(f"cutoff_history.csv: hand-written row for {key} would be replaced")
    kept_rules = [r for r in (_read_csv(rule_path, RULE_HEADER) if rule_path.exists() else [])
                  if not (r["selection_method"].strip() == "bac_ranking" and r["source_url"].strip() == SOURCE_URL)]
    for row in kept_rules:
        if row["program_code"].strip() in rules:
            raise ConvertError(f"admission_rules.csv: {row['program_code']} already has a rule the converter "
                               "did not write")

    all_cutoffs = sorted([*kept_cutoffs, *cutoffs.values()],
                         key=lambda r: (r["program_code"], int(r["year"]), r["bac_series"]))
    all_rules = sorted([*kept_rules, *rules.values()], key=lambda r: r["program_code"])
    cutoff_text, rule_text = _render(CUTOFF_HEADER, all_cutoffs), _render(RULE_HEADER, all_rules)
    cutoff_path.write_text(cutoff_text, encoding="utf-8", newline="")
    rule_path.write_text(rule_text, encoding="utf-8", newline="")

    report.cutoffs, report.rules = len(cutoffs), len(rules)
    report.kept_cutoffs, report.kept_rules = len(kept_cutoffs), len(kept_rules)
    per_year = defaultdict(int)
    for program, year, _ in cutoffs:
        per_year[year] += 1
    report.per_year = dict(sorted(per_year.items()))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert the ministry's published ranks into catalog CSVs")
    parser.add_argument("json_dir", type=Path)
    parser.add_argument("--map", type=Path, required=True, dest="map_path")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verified-on", type=date.fromisoformat, required=True,
                        help="date the JSON files were fetched (YYYY-MM-DD)")
    parser.add_argument("--universities", default="UNKC,SUPNUM",
                        help="university codes whose unmapped degrees are reported")
    args = parser.parse_args(argv)
    universities = tuple(u.strip() for u in args.universities.split(",") if u.strip())
    try:
        report = convert(args.json_dir, args.map_path, args.out, args.verified_on, universities)
    except (ConvertError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"cutoff_history: {report.cutoffs} rows from the ministry "
          f"({', '.join(f'{y}: {n}' for y, n in report.per_year.items())}), {report.kept_cutoffs} other rows kept")
    print(f"admission_rules: {report.rules} bac_ranking rows from the ministry, {report.kept_rules} other rows kept")
    print(f"unmapped ({','.join(universities)}): {len(report.unmapped)}")
    for line in report.unmapped:
        print(f"  {line}")
    for line in report.warnings:
        print(f"warning: {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
