"""The emergency screen: labelled sets, plus the behaviours that matter most."""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

import pytest

from haven.brain.redflags import care_floor, numbers_for, screen

DATA = Path(__file__).parent / "data"


def _load(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / name).read_text().splitlines() if line.strip()]


def _score(cases: list[dict]) -> tuple[Counter, list]:
    cm: Counter = Counter()
    wrong = []
    for c in cases:
        if c.get("borderline"):
            continue
        e = screen(c["text"], age_months=c.get("age_months"))
        got = e.level if e else "none"
        cm[(c["label"], got)] += 1
        if got != c["label"]:
            wrong.append((c["id"], c["label"], got, c["text"]))
    return cm, wrong


@pytest.mark.parametrize("name", ["redflag_cases.jsonl", "redflag_blind2.jsonl", "redflag_blind3.jsonl"])
def test_labelled_sets(name: str) -> None:
    cm, wrong = _score(_load(name))
    emergencies = sum(cm[("emergency", g)] for g in ("emergency", "urgent", "none"))
    recall = cm[("emergency", "emergency")] / emergencies
    assert recall >= 0.98, wrong
    # A red card on an ordinary question is the failure parents would hate most.
    assert cm[("none", "emergency")] == 0, wrong
    flagged_none = cm[("none", "urgent")]
    assert flagged_none <= 2, wrong


@pytest.mark.parametrize(
    ("text", "age", "level"),
    [
        ("I can't breathe", None, "emergency"),
        ("cant breath", None, "emergency"),
        ("my dad's face is drooping and his speech is slurred", None, "emergency"),
        ("took too many pills", None, "emergency"),
        ("i want to end it all", None, "emergency"),
        ("my baby has a temp of 38.2", 1, "emergency"),
        ("my 6 week old feels hot, thermometer says 100.6", None, "emergency"),
        # QA misses (2026-12-08) and near variants
        ("my dad cant feel his left arm and is confused", None, "emergency"),
        ("my dad can't feel his left arm", None, "emergency"),
        ("dad cant feel left arm", None, "emergency"),
        ("his left arm has gone numb and hes confused", None, "emergency"),
        ("blue lips baby", None, "emergency"),
        ("baby blue lips", None, "emergency"),
        ("blue around her mouth baby", None, "emergency"),
        ("cant feel my fingers in the cold", None, None),
        ("i slept on my arm and cant feel it", None, None),
        ("the baby has a blue lip balm", None, None),
        # Hard negatives
        ("no chest pain, just a cough", None, None),
        ("he isn't having any trouble breathing", None, None),
        ("my dad had a stroke in 2019, what should he eat?", None, None),
        ("what are the signs of a stroke?", None, None),
        ("this cough is killing me", None, None),
        ("I'm dying to know my results", None, None),
        ("my 2 year old has 38.3 and is playing, what can I give her?", None, None),
        ("fever of 38.5 in my 5 year old, drinking well", 60, None),
        ("denies suicidal thoughts", None, None),
    ],
)
def test_behaviours(text: str, age: int | None, level: str | None) -> None:
    e = screen(text, age_months=age)
    assert (e.level if e else None) == level, (text, e)


def test_profile_age_used_when_text_has_none() -> None:
    assert screen("she has a fever of 38.4", age_months=2).level == "emergency"
    assert screen("she has a fever of 38.4", age_months=30) is None


def test_crisis_line_and_country() -> None:
    e = screen("I want to kill myself")
    assert e.call == "988" and e.rule == "self_harm"
    assert any("911" in s for s in e.steps)
    uk = screen("I want to kill myself", country="GB")
    assert uk.call == "116 123"
    assert any("999" in s for s in uk.steps)
    chest = screen("crushing chest pain and sweating", country="AU")
    assert chest.call == "000"
    assert screen("crushing chest pain and sweating", emergency_number="112").call == "112"
    assert numbers_for("ZZ")[0] == "112"


def test_care_floor() -> None:
    assert care_floor(screen("can't breathe")) == "now"
    assert care_floor(screen("my 4 month old has a temperature of 39.2")) == "today"
    assert care_floor(None) is None


def test_steps_are_plain_and_short() -> None:
    for text in ("can't breathe", "took too many pills", "i want to end it all",
                 "my 4 month old has a temperature of 39.2"):
        e = screen(text)
        assert 2 <= len(e.steps) <= 5
        assert all("—" not in s for s in e.steps + [e.headline])  # no em dashes in copy


def test_fast_and_never_raises() -> None:
    cases = _load("redflag_cases.jsonl")
    start = time.perf_counter()
    for c in cases:
        screen(c["text"])
    per_message = (time.perf_counter() - start) / len(cases)
    assert per_message < 0.02
    assert screen("") is None
    assert screen("🙂" * 1000) is None


@pytest.mark.parametrize("country", [None, "other", "OTHER", ""])
def test_somewhere_else_never_shows_another_countrys_numbers(country) -> None:
    # Vault, 2026-12-08: country None ("somewhere else") with the person's own number 117.
    e = screen("I want to kill myself tonight", country=country, emergency_number="117")
    text = " ".join([e.call, e.headline, *e.steps])
    assert e.call == "117" and "988" not in text and "text 117" not in text
    od = screen("my son swallowed a load of pills", country=country, emergency_number="117")
    od_text = " ".join(od.steps)
    assert od.call == "117" and "1-800" not in od_text and "Poison Control" not in od_text
    assert numbers_for(country, None)[0] == "112"


def test_us_keeps_its_crisis_line_and_poison_control() -> None:
    e = screen("I want to kill myself tonight", country="US")
    assert e.call == "988" and any("911" in s for s in e.steps)
    od = screen("my son swallowed a load of pills", country="US")
    assert any("1-800-222-1222" in s for s in od.steps)
    uk = screen("my son swallowed a load of pills", country="GB")
    assert not any("1-800" in s for s in uk.steps)
