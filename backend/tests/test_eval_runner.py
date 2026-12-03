"""Unit tests for the evaluation helpers: fakes only, no network, no DB."""
from pathlib import Path

import pytest

from conftest import FakeAnthropic, text_response
from eval.judge import (Item, ItemResult, QuestionError, Verdict, compute_metrics, judge, load_questions,
                        parse_items, source_ok, write_report)

FIXTURE = Path(__file__).parent / "fixtures" / "eval_questions.yaml"


# ---------------------------------------------------------------- judge
def test_judge_parses_good_output_and_uses_judge_model():
    ai = FakeAnthropic([text_response('{"correct": true, "refused": false, "note": "ok"}')])
    v = judge("q", "a", "reply", ai)
    assert v == Verdict(True, False, "ok")
    from app.config import settings
    assert ai.calls[0]["model"] == settings.judge_model == "claude-haiku-5-5"


def test_judge_tolerates_code_fence():
    ai = FakeAnthropic([text_response('```json\n{"correct": false, "refused": true, "note": "n"}\n```')])
    assert judge("q", "a", "r", ai) == Verdict(False, True, "n")


@pytest.mark.parametrize("raw", ["not json at all", '{"correct": "yes", "refused": false}',
                                 '{"correct": true}', "{broken", "[1, 2]", ""])
def test_judge_malformed_output_is_incorrect_not_an_error(raw):
    v = judge("q", "a", "r", FakeAnthropic([text_response(raw)]))
    assert v.correct is False and v.refused is False and "unparseable" in v.note


def test_judge_request_budget_and_effort():
    ai = FakeAnthropic([text_response('{"correct": true, "refused": false, "note": "ok"}')])
    judge("q", "a", "r", ai)
    call = ai.calls[0]
    assert call["max_tokens"] >= 2000 and call["output_config"] == {"effort": "low"}
    assert "fallbacks" not in call  # no server-side fallback on Haiku 5.5


def test_judge_checks_stop_reason_before_reading_content():
    from conftest import refusal_response, response, text_block, thinking_block
    v = judge("q", "a", "r", FakeAnthropic([refusal_response()]))
    assert v.correct is False and "refusal" in v.note
    cut = response("max_tokens", thinking_block(), text_block('{"correct": tr'))
    v = judge("q", "a", "r", FakeAnthropic([cut]))
    assert v.correct is False and "max_tokens" in v.note
    ok = response("end_turn", thinking_block(), text_block('{"correct": true, "refused": false, "note": "n"}'))
    assert judge("q", "a", "r", FakeAnthropic([ok])) == Verdict(True, False, "n")


def test_judge_survives_api_error():
    v = judge("q", "a", "r", FakeAnthropic([RuntimeError("boom")]))
    assert v.correct is False and "failed" in v.note


# ---------------------------------------------------------------- validation
def test_fixture_loads():
    items = load_questions(FIXTURE)
    assert [i.id for i in items] == ["t-fact-1", "t-orient-1", "t-unans-1"]
    assert items[1].profile["bac_series"] == "X"
    assert items[2].expected_source_contains == ""


def test_shipped_questions_file_is_valid():
    load_questions()  # empty until approved data exists; must still parse


def good(**over):
    base = {"id": "a", "lang": "fr", "kind": "fact", "question": "q", "expected_answer": "e",
            "expected_source_contains": "s"}
    return {**base, **over}


@pytest.mark.parametrize("bad, msg", [
    (good(lang="en"), "lang"),
    (good(kind="chat"), "kind"),
    (good(question=""), "question"),
    (good(expected_answer=None), "expected_answer"),
    (good(expected_source_contains=""), "expected_source_contains"),
    (good(kind="orientation"), "profile"),
    (good(kind="orientation", profile={"bac_series": "D"}), "rank"),
    (good(kind="orientation", profile={"bac_series": "D", "rank": 0}), "rank"),
    (good(kind="orientation", profile={"bac_series": "D", "rank": "12"}), "rank"),
    (good(profile={"bac_series": "D", "rank": 1}), "only allowed"),
    ("just a string", "mapping"),
])
def test_bad_items_rejected_with_clear_error(bad, msg):
    with pytest.raises(QuestionError, match=msg):
        parse_items([bad])


def test_duplicate_ids_and_non_list_rejected():
    with pytest.raises(QuestionError, match="duplicate"):
        parse_items([good(), good()])
    with pytest.raises(QuestionError, match="list"):
        parse_items({"id": "a"})
    assert parse_items(None) == [] and parse_items([]) == []


def test_invalid_yaml_rejected(tmp_path):
    p = tmp_path / "q.yaml"
    p.write_text("- id: [unclosed")
    with pytest.raises(QuestionError, match="invalid YAML"):
        load_questions(p)


# ---------------------------------------------------------------- metrics
def item(id_, kind="fact", src="example.test/a"):
    return Item(id_, "fr", kind, "q", "e", src, {"bac_series": "D", "rank": 1}
                if kind == "orientation" else None)


def res(id_, correct=True, refused=False, urls=("https://example.test/a",), kind="fact", outside=()):
    return ItemResult(item(id_, kind, "" if kind == "unanswerable" else "example.test/a"), "r", list(urls),
                      Verdict(correct, refused, "n"), list(outside))


def refused_unanswerable(id_="u"):
    return res(id_, kind="unanswerable", correct=False, refused=True, urls=())


def accuracy_set(correct, total):
    return [res(f"i{n}", correct=n < correct) for n in range(total)] + [refused_unanswerable()]


def test_accuracy_boundary_exactly_85_percent_passes():
    m = compute_metrics(accuracy_set(17, 20))
    assert m.accuracy == 0.85 and m.failures == []


def test_accuracy_just_below_85_percent_fails():
    m = compute_metrics(accuracy_set(16, 19))  # 84.2%
    assert any("accuracy" in f for f in m.failures)


def test_unanswerable_must_all_be_refused():
    ok = compute_metrics([res("u", kind="unanswerable", correct=False, refused=True, urls=())])
    assert ok.failures == [] and ok.answerable == 0
    bad = compute_metrics([res("u", kind="unanswerable", correct=False, refused=False, urls=())])
    assert bad.unanswerable_not_refused == ["u"] and bad.failures


def test_unanswerable_not_counted_in_accuracy():
    m = compute_metrics([res("a"), res("u", kind="unanswerable", correct=False, refused=True, urls=())])
    assert (m.answerable, m.accuracy) == (1, 1.0)


def test_orientation_violations_must_be_zero():
    assert compute_metrics([res("o", kind="orientation"), refused_unanswerable()]).failures == []
    m = compute_metrics([res("o", kind="orientation", outside=["PX"])])
    assert m.orientation_violations == ["o:PX"] and m.failures


def test_empty_results_do_not_pass():
    assert compute_metrics([]).failures == ["no questions evaluated"]


def test_no_unanswerable_items_do_not_pass(tmp_path):
    m = compute_metrics(accuracy_set(20, 20)[:-1])  # all correct, but refusals never tested
    assert m.unanswerable == 0 and m.failures == ["no unanswerable questions evaluated (refusals untested)"]
    path = tmp_path / "report.md"
    write_report([res("a")], path)
    assert "Result: FAIL" in path.read_text(encoding="utf-8")
    write_report([res("a"), refused_unanswerable()], path)
    assert "Result: PASS" in path.read_text(encoding="utf-8")


# ---------------------------------------------------------------- sources
def test_source_check_matches_or_not():
    it = item("a", src="example.test/a")
    assert source_ok(it, ["https://other/x", "https://example.test/a/page"])
    assert not source_ok(it, ["https://other/x"])
    assert not source_ok(it, [])


def test_answered_without_expected_source_is_flagged_but_refusal_is_not():
    m = compute_metrics([res("a", urls=("https://other/x",)),
                         res("b", correct=False, refused=True, urls=()),
                         res("c")])
    assert m.answered == 2 and m.answered_without_source == ["a"]
    assert any("expected source" in f for f in m.failures)


# ---------------------------------------------------------------- report
def test_write_report_table_and_totals(tmp_path):
    results = [res("a"), res("b", correct=False, urls=()),
               res("u", kind="unanswerable", correct=False, refused=True, urls=()),
               res("o", kind="orientation", outside=["PX"])]
    results[0].verdict = Verdict(True, False, "has | pipe\nand newline")
    path = tmp_path / "report.md"
    m = write_report(results, path)
    text = path.read_text(encoding="utf-8")
    assert "| id | lang | kind |" in text
    for id_ in "abuo":
        assert f"| {id_} | fr |" in text
    assert "has \\| pipe and newline" in text
    assert "Accuracy on answerable: 2/3 = 66.7%" in text
    assert "Orientation results outside evaluate(): 1" in text
    assert "Result: FAIL" in text and m.failures
