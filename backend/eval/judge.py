"""LLM judge and pure helpers for the evaluation run (no network or DB here)."""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.agent.gateway import Gateway
from app.config import settings

LANGS = {"ar", "fr"}
KINDS = {"fact", "procedure", "orientation", "unanswerable"}
ACCURACY_MIN = 0.85
QUESTIONS_PATH = Path(__file__).parent / "questions.yaml"
REPORT_PATH = Path(__file__).parent / "report.md"
# claude-haiku-5-5 thinks adaptively by default and thinking counts toward max_tokens
# (claude-api skill): low effort, with room for thinking plus the short JSON verdict.
JUDGE_MAX_TOKENS = 2000
JUDGE_EFFORT = "low"

JUDGE_SYSTEM = (
    "You grade answers of a student-guidance assistant. You get a question, the expected answer "
    "and the assistant's reply (Arabic or French). Reply with ONLY a JSON object: "
    '{"correct": bool, "refused": bool, "note": "<one short sentence>"}. '
    "correct: the reply states the facts of the expected answer without contradicting them. "
    "refused: the reply declines to answer or says the information is not available/verified, "
    "instead of giving a substantive answer. A refusal is never correct for an answerable question.")


@dataclass(frozen=True)
class Verdict:
    correct: bool
    refused: bool
    note: str


def parse_verdict(raw: str) -> Verdict:
    try:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        data = json.loads(m.group(0)) if m else None
        if not isinstance(data, dict):
            raise ValueError("no JSON object")
        if not isinstance(data["correct"], bool) or not isinstance(data["refused"], bool):
            raise ValueError("correct/refused must be booleans")
        return Verdict(data["correct"], data["refused"], str(data.get("note", "")))
    except (ValueError, KeyError, TypeError):
        return Verdict(False, False, f"judge output unparseable: {raw[:200]!r}")


def judge(question: str, expected_answer: str, reply: str, client, gateway: Gateway = Gateway()) -> Verdict:
    """Grade `reply`. Never raises: any judge failure yields correct=False with a note."""
    prompt = (f"Question:\n{question}\n\nExpected answer:\n{expected_answer}\n\n"
              f"Assistant reply:\n{reply}")
    try:
        response = client.messages.create(
            model=gateway.model(settings.judge_model), max_tokens=JUDGE_MAX_TOKENS, system=JUDGE_SYSTEM,
            output_config={"effort": JUDGE_EFFORT}, **gateway.extras(),
            messages=[{"role": "user", "content": prompt}])
    except Exception as exc:  # noqa: BLE001 - robustness is the contract
        return Verdict(False, False, f"judge call failed: {type(exc).__name__}")
    if response.stop_reason == "refusal":  # check before reading content (no server fallback on Haiku)
        return Verdict(False, False, "judge declined to grade (refusal)")
    if response.stop_reason == "max_tokens":
        return Verdict(False, False, "judge output cut off (max_tokens)")
    raw = "".join(b.text for b in response.content if getattr(b, "type", "") == "text")
    return parse_verdict(raw)


# ------------------------------------------------------------------ questions
class QuestionError(ValueError):
    pass


@dataclass(frozen=True)
class Item:
    id: str
    lang: str
    kind: str
    question: str
    expected_answer: str
    expected_source_contains: str
    profile: dict | None = None


def _text(raw: dict, key: str, where: str, required=True) -> str:
    v = raw.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise QuestionError(f"{where}: missing or empty '{key}'")
        return ""
    if not isinstance(v, str):
        raise QuestionError(f"{where}: '{key}' must be a string")
    return v.strip()


def parse_items(data) -> list[Item]:
    if data is None:
        data = []
    if not isinstance(data, list):
        raise QuestionError("questions file must be a list of items")
    items, seen = [], set()
    for n, raw in enumerate(data, 1):
        if not isinstance(raw, dict):
            raise QuestionError(f"item #{n}: must be a mapping")
        where = f"item #{n} ({raw.get('id', '?')})"
        id_ = _text(raw, "id", where)
        if id_ in seen:
            raise QuestionError(f"{where}: duplicate id")
        seen.add(id_)
        lang, kind = raw.get("lang"), raw.get("kind")
        if lang not in LANGS:
            raise QuestionError(f"{where}: lang must be one of {sorted(LANGS)}")
        if kind not in KINDS:
            raise QuestionError(f"{where}: kind must be one of {sorted(KINDS)}")
        src = _text(raw, "expected_source_contains", where, required=kind != "unanswerable")
        profile = raw.get("profile")
        if kind == "orientation":
            if (not isinstance(profile, dict) or not isinstance(profile.get("bac_series"), str)
                    or isinstance(profile.get("rank"), bool) or not isinstance(profile.get("rank"), int)
                    or profile["rank"] < 1):
                raise QuestionError(f"{where}: orientation needs profile with bac_series and a rank (integer >= 1)")
        elif profile is not None:
            raise QuestionError(f"{where}: profile is only allowed for kind 'orientation'")
        items.append(Item(id_, lang, kind, _text(raw, "question", where),
                          _text(raw, "expected_answer", where), src, profile))
    return items


def load_questions(path: Path = QUESTIONS_PATH) -> list[Item]:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise QuestionError(f"{path}: invalid YAML: {exc}") from exc
    return parse_items(data)


# -------------------------------------------------------------------- metrics
@dataclass
class ItemResult:
    item: Item
    reply: str
    source_urls: list[str]
    verdict: Verdict
    orientation_outside: list[str] = field(default_factory=list)  # API codes not in evaluate()

    @property
    def answered(self) -> bool:
        return not self.verdict.refused

    @property
    def source_ok(self) -> bool:
        return source_ok(self.item, self.source_urls)


def source_ok(item: Item, urls: list[str]) -> bool:
    needle = item.expected_source_contains
    return bool(needle) and any(needle in u for u in urls)


@dataclass(frozen=True)
class Metrics:
    answerable: int
    correct: int
    accuracy: float
    answered: int
    answered_without_source: list[str]
    unanswerable: int
    unanswerable_not_refused: list[str]
    orientation_violations: list[str]

    @property
    def failures(self) -> list[str]:
        out = []
        if self.answerable == 0 and self.unanswerable == 0:
            out.append("no questions evaluated")
        elif self.unanswerable == 0:
            out.append("no unanswerable questions evaluated (refusals untested)")
        if self.answerable and self.accuracy < ACCURACY_MIN:
            out.append(f"accuracy {self.accuracy:.1%} < {ACCURACY_MIN:.0%} ({self.correct}/{self.answerable})")
        if self.answered_without_source:
            out.append(f"answered without expected source: {self.answered_without_source}")
        if self.unanswerable_not_refused:
            out.append(f"unanswerable not refused: {self.unanswerable_not_refused}")
        if self.orientation_violations:
            out.append(f"orientation codes outside evaluate(): {self.orientation_violations}")
        return out


def compute_metrics(results: list[ItemResult]) -> Metrics:
    ans = [r for r in results if r.item.kind != "unanswerable"]
    unans = [r for r in results if r.item.kind == "unanswerable"]
    correct = sum(r.verdict.correct for r in ans)
    answered = [r for r in ans if r.answered]
    return Metrics(
        answerable=len(ans), correct=correct,
        accuracy=correct / len(ans) if ans else 0.0,
        answered=len(answered),
        answered_without_source=[r.item.id for r in answered if not r.source_ok],
        unanswerable=len(unans),
        unanswerable_not_refused=[r.item.id for r in unans if not r.verdict.refused],
        orientation_violations=[f"{r.item.id}:{c}" for r in results for c in r.orientation_outside])


def _cell(s: str) -> str:
    return " ".join(s.split()).replace("|", "\\|")


def write_report(results: list[ItemResult], path: Path = REPORT_PATH) -> Metrics:
    m = compute_metrics(results)
    lines = ["# Evaluation report", "",
             "| id | lang | kind | correct | refused | source ok | orientation outside | note |",
             "|---|---|---|---|---|---|---|---|"]
    for r in results:
        src = "n/a" if r.item.kind == "unanswerable" else ("yes" if r.source_ok else "no")
        lines.append(f"| {r.item.id} | {r.item.lang} | {r.item.kind} | {'yes' if r.verdict.correct else 'no'} | "
                     f"{'yes' if r.verdict.refused else 'no'} | {src} | "
                     f"{_cell(', '.join(r.orientation_outside)) or '-'} | {_cell(r.verdict.note)[:200]} |")
    lines += ["", "## Totals", "",
              f"- Items: {len(results)} ({m.answerable} answerable, {m.unanswerable} unanswerable)",
              f"- Accuracy on answerable: {m.correct}/{m.answerable} = {m.accuracy:.1%} (threshold {ACCURACY_MIN:.0%})",
              f"- Answered items missing expected source: {len(m.answered_without_source)} of {m.answered}",
              f"- Unanswerable items not refused: {len(m.unanswerable_not_refused)} of {m.unanswerable}",
              f"- Orientation results outside evaluate(): {len(m.orientation_violations)}",
              f"- Result: {'PASS' if not m.failures else 'FAIL'}", ""]
    Path(path).write_text("\n".join(lines), encoding="utf-8")
    return m
