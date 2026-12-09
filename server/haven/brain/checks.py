"""Deterministic checks on a finished answer (the code half of the second look, L4).

- ``number_mismatches``: every number in the answer that looks like a lab value or a
  measurement must appear in the facts the model was given (the brief and tool results);
  anything else is flagged. MedGemma is known to misquote numbers (verified facts).
- ``direction_mismatches``: a result the code flagged HIGH described as normal / below the
  limit, or a LOW one as normal / above (the measured failure: "131 is below 100").
- ``diagnosis_phrases``: wording that states a diagnosis as fact ("you have pneumonia").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from haven.brain.context import LabFact, norm_number

UNITS = (
    r"mg/dl|mg/l|g/dl|g/l|mmol/l|umol/l|µmol/l|nmol/l|pmol/l|ng/ml|ng/dl|pg/ml|ug/dl|µg/dl|"
    r"mcg/dl|miu/l|uiu/ml|µiu/ml|mu/l|u/l|iu/l|meq/l|ml/min(?:/1\.73\s?m2|/1\.73m²)?|"
    r"x?10\^?\d/u?l|k/ul|/ul|/mm3|%|mmhg|bpm|kg|lb|lbs|cm|°c|°f|fl|pg|seconds|sec|"
    r"mg/mmol|mg/g|ratio"
)
_VALUE_WITH_UNIT = re.compile(rf"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(?:{UNITS})(?![a-z])", re.I)
_ANY_NUMBER = re.compile(r"(?<![\w./-])(\d+(?:[.,]\d+)?)(?![.,]?\d)(?![\w/])")


@dataclass(frozen=True)
class Mismatch:
    number: str
    sentence: str


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def number_mismatches(answer: str, allowed: set[str], facts: list[LabFact] = (), *,
                      skip_questions: bool = True) -> list[Mismatch]:
    """Numbers in ``answer`` that look like values but are not in ``allowed``.

    A number counts as a value when it carries a unit ("131 mg/dL", "5.9%") or sits in a
    sentence that names one of the results within a few words of it.
    """
    text = re.sub(r"\[\[(?:record|ref):[^\]]+\]\]", "", answer)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    allowed = allowed | conversions(allowed, facts)
    names = sorted({f.name.lower() for f in facts} | {f.key.lower() for f in facts if len(f.key) > 2},
                   key=len, reverse=True)
    out: list[Mismatch] = []
    seen: set[str] = set()
    for sent in _sentences(text):
        if skip_questions and sent.rstrip(" *_)\"'").endswith("?"):
            continue  # a question to ask the doctor states nothing
        low = sent.lower()
        candidates = {m.group(1) for m in _VALUE_WITH_UNIT.finditer(sent)}
        pair_cutoffs: set[str] = set()
        for a, b in _paired_temps(sent):  # "102 °F (38.9 °C)": the second is the first, converted
            candidates.discard(b)
            # One temperature in two units: a cut-off if either half reads as one
            # ("100.4°F / 38°C or higher").
            if _is_cutoff(a, sent) or _is_cutoff(b, sent):
                pair_cutoffs.add(a)
        for name in names:
            for m in re.finditer(re.escape(name), low):
                # A number starting within 40 characters of the name, read whole: a window
                # cut at 40 turned "since 2019" into "201" (Q8 pass 5).
                n = _ANY_NUMBER.search(sent, m.end())
                if n and n.start() < m.end() + 40:
                    candidates.add(n.group(1))
        for raw in candidates:
            num = norm_number(raw)
            if num in allowed or num in seen:
                continue
            if raw in pair_cutoffs or _is_cutoff(raw, sent):
                continue
            if _is_harmless(num, sent):
                continue
            seen.add(num)
            out.append(Mismatch(num, sent[:200]))
    return out


def conversions(allowed: set[str], facts: list[LabFact] = ()) -> set[str]:
    """Correct unit conversions of allowed numbers ("38.2" → "100.8" °F; a result's value in
    its lab's other units, via knowledge.labs.convert), so a faithful conversion is not
    flagged as a wrong number."""
    from haven.knowledge import labs

    out: set[str] = set()

    def add(v: float) -> None:
        for digits in (0, 1, 2):
            out.add(norm_number(str(round(v, digits))))

    for raw in allowed:
        try:
            v = float(raw)
        except ValueError:
            continue
        if 34 <= v <= 44:  # body temperature in °C
            add(v * 9 / 5 + 32)
        elif 93 <= v <= 111:  # body temperature in °F
            add((v - 32) * 5 / 9)
    for f in facts:
        d = labs.get(f.key)
        if d is None:
            continue
        for value in [f.value] + [v for _, v in f.points]:
            for unit in [d.unit, *d.units]:
                try:
                    add(labs.convert(value, f.unit or d.unit, unit, d.key))
                except (ValueError, KeyError, ZeroDivisionError):
                    continue
    return out


# One temperature in two units: "102 °F (38.9 °C)", "100.4°F / 38°C", "38°C or 100.4°F"
# (the commonest fever phrasing; sym-06 in the final run was a false alarm without it).
_PAIR = re.compile(r"(\d{2,3}(?:\.\d)?)\s*°?\s*([CF])\b\s*(?:\(|/|\bor\b)\s*(\d{2,3}(?:\.\d)?)\s*°?\s*([CF])\b")


def _paired_temps(sentence: str) -> list[tuple[str, str]]:
    """("102", "38.9") for "102 °F (38.9 °C)", "100.4°F / 38°C" or "38°C or 100.4°F" when the
    second is a faithful conversion of the first."""
    out = []
    for m in _PAIR.finditer(sentence):
        a, ua, b, ub = float(m.group(1)), m.group(2).upper(), float(m.group(3)), m.group(4).upper()
        if ua == ub:
            continue
        conv = (a - 32) * 5 / 9 if ua == "F" else a * 9 / 5 + 32
        if abs(conv - b) <= 0.15:
            out.append((norm_number(m.group(1)), norm_number(m.group(3))))
    return out


_CUTOFF_BEFORE = re.compile(
    r"(?:below|under|above|over|less than|more than|greater than|at least|at most|up to|"
    r"or (?:more|less|higher|lower)|goal(?: is| of)?|target(?: is| of)?|threshold(?: is| of)?|"
    r"cut-?off(?: is| of)?|limit(?: is| of)?|aim for|between|from|to)\s*$", re.I)


def _is_cutoff(raw: str, sentence: str) -> bool:
    """A guideline cut-off ("under 100", "a goal below 130", "between 70 and 99"), not a
    result value. Direction errors about cut-offs are caught by direction_mismatches."""
    for m in re.finditer(rf"(?<![\d.]){re.escape(raw)}(?![\d])", sentence):
        if _CUTOFF_BEFORE.search(sentence[max(0, m.start() - 30): m.start()]):
            return True
        # "38°C or higher", "130 mg/dL or more": a unit may sit between number and words.
        if re.match(r"\s*(?:°?\s*[A-Za-zµ%][\w/%µ.²]*\s*)?(?:or (?:more|less|higher|lower|above|below)|"
                    r"and (?:above|below|over|under))", sentence[m.end():]):
            return True
    return False


def _is_harmless(num: str, sentence: str) -> bool:
    try:
        v = float(num)
    except ValueError:
        return True
    if 1900 <= v <= 2100 and v == int(v):  # a year
        return True
    # Durations and counts ("2 weeks", "3 days", "every 4 hours") are advice, not results.
    if re.search(rf"\b{re.escape(num)}\s*(?:-|to|or)?\s*\d*\s*(?:days?|weeks?|months?|years?|hours?|minutes?|times?|nights?|glasses|cups|puffs|steps)\b",
                 sentence, re.I):
        return True
    return False


# ---------------------------------------------------------------- direction


_SAYS_FINE = re.compile(
    r"\b(?:(?<!than )(?<!above )(?<!higher than )normal(?! range for)|in (?:the )?(?:normal |healthy |usual |reference )range|"
    r"in range(?! for)|within (?:the )?(?:normal |healthy |usual |reference |target )?range(?! for)|below (?:the )?(?:limit|threshold|"
    r"target|goal|cut-?off|upper limit)|under (?:the )?(?:limit|threshold|target|goal|"
    r"cut-?off)|below \d|under \d|healthy level|good level|nothing to worry)\b", re.I)
_SAYS_HIGH = re.compile(r"\b(?:(?<!than )(?<!below )(?<!lower than )normal(?! range for)|in (?:the )?(?:normal |usual )range|in range(?! for)|within (?:the )?"
                        r"(?:normal |usual )?range(?! for)|above (?:the )?(?:limit|threshold|lower limit)|"
                        r"over \d|above \d)\b", re.I)


_DATE_COMMA = re.compile(r"((?:January|February|March|April|May|June|July|August|September|"
                         r"October|November|December) \d{1,2}), (\d{4})")


def _clause_after(text: str) -> str:
    """The words that describe the value just before ``text``: up to the next clause break,
    but carrying on through a date ("on December 3, 2026") and into a "which is …" clause."""
    text = _DATE_COMMA.sub(r"\1 \2", text)
    parts = re.split(r"([,;]|\bbut\b|\bwhile\b|\bthough\b|\bwhereas\b)", text)
    out = parts[0]
    i = 1
    while i + 1 < len(parts) and parts[i] == "," and re.match(
            r"\s*(?:which|that|this|it|so|making it|putting it|meaning)\b", parts[i + 1]):
        out += parts[i] + parts[i + 1]
        i += 2
    return out[:90]


def direction_mismatches(answer: str, facts: list[LabFact]) -> list[Mismatch]:
    """A flagged result described the wrong way round, in the words right after its value."""
    out: list[Mismatch] = []
    text = re.sub(r"\[\[(?:record|ref):[^\]]+\]\]", "", answer)
    for sent in _sentences(text):
        if sent.rstrip(" *_)\"'").endswith("?"):
            continue
        for f in facts:
            if f.flag not in ("high", "critical_high", "low", "critical_low"):
                continue
            value = norm_number(str(f.value))
            for m in re.finditer(rf"(?<![\d.]){re.escape(value)}(?![\d])", sent):
                after = _clause_after(sent[m.end(): m.end() + 140])
                pattern = _SAYS_FINE if f.flag in ("high", "critical_high") else _SAYS_HIGH
                # "within the range (45 to 59) for her stage 3a" places the value in a stage
                # band; it does not call a low result normal.
                if re.search(r"\b(?:stage|category|band|grade|class|g[1-5]a?b?)\b", after, re.I) and \
                        not re.search(r"\bnormal\b", after, re.I):
                    continue
                if pattern.search(after) and not re.search(r"\b(?:not|isn't|no longer|above|over)\b",
                                                           after if f.flag.endswith("high") else ""):
                    out.append(Mismatch(value, sent[:200]))
    return out


# ---------------------------------------------------------------- trend shape

_SAYS_RISING = re.compile(r"\b(?:steady|steadily|consistent(?:ly)?|continu(?:ous|ously|ing)|gradual(?:ly)?)\s+"
                          r"(?:\w+\s+)?(?:increas\w*|ris\w*|climb\w*|going up|upward)", re.I)
_SAYS_FALLING = re.compile(r"\b(?:steady|steadily|consistent(?:ly)?|continu(?:ous|ously|ing)|gradual(?:ly)?)\s+"
                           r"(?:\w+\s+)?(?:decreas\w*|declin\w*|fall\w*|dropp\w*|going down|downward)", re.I)


_SAYS_MIXED = re.compile(r"\b(?:up and down|down and up|fluctuat\w*|bounc\w* around|"
                         r"(?:has |have )?varied|all over the place|ups and downs)\b", re.I)
_SAYS_FLAT = re.compile(r"\b(?:(?:has |have )?(?:been|remained|stayed|held)\s+(?:fairly |quite |very |pretty )?"
                        r"(?:stable|steady|flat|unchanged|(?:about |roughly )?the same|consistent))\b"
                        r"(?!\s+(?:\w+\s+)?(?:increas|ris|climb|decreas|declin|fall|drop))", re.I)


def shape_mismatches(answer: str, facts: list[LabFact]) -> list[Mismatch]:
    """A trend described in words that contradict the shape code found: vitamin D 26, 21,
    19, 31, 38 is not a "steady increase", and creatinine that only rose did not "go up and
    down" (QA pass 5)."""
    from haven.brain.records_section import trend_shape

    out: list[Mismatch] = []
    text = re.sub(r"\[\[(?:record|ref):[^\]]+\]\]", "", answer)
    for sent in _sentences(text):
        low = sent.lower()
        for f in facts:
            if len(f.points) < 3:
                continue
            names = {f.name.lower(), f.key.replace("_", " ").lower()}
            if not any(n and n in low for n in names):
                continue
            shape = trend_shape([v for _, v in f.points])
            if ((_SAYS_RISING.search(sent) and shape != "rising")
                    or (_SAYS_FALLING.search(sent) and shape != "falling")
                    or (_SAYS_MIXED.search(sent) and shape in ("rising", "falling", "steady"))
                    or (_SAYS_FLAT.search(sent) and shape in ("rising", "falling", "up_down", "down_up"))):
                out.append(Mismatch(f.name, sent[:200]))
    return out


# ---------------------------------------------------------------- diagnosis wording

_DIAGNOSIS = re.compile(
    r"\b(?:you|he|she|they|your (?:son|daughter|child|baby|husband|wife|partner|mom|mum|dad))\s+"
    r"(?:definitely |certainly |clearly )?(?:have|has|are suffering from|is suffering from|'ve got|"
    r"have got|has got)\s+(?:an?\s+)?(?:[\w-]+\s+){0,3}?(?:infection|disease|syndrome|disorder|"
    r"cancer|tumou?r|pneumonia|appendicitis|meningitis|diabetes|anaemia|anemia|bronchitis|"
    r"flu|covid|strep|asthma|migraine|stroke|heart attack|fracture|concussion|eczema|"
    r"psoriasis|hypothyroidism|hyperthyroidism|sepsis|gastroenteritis|uti)\b",
    re.I,
)
_HEDGE = re.compile(r"\b(?:might|may|could|possibl\w*|likely|perhaps|maybe|unlikely|if|whether|"
                    r"records? (?:show|list)s?|already|diagnosed|history of|known)\b|\[\[record:", re.I)


def diagnosis_phrases(answer: str, known_terms: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """Sentences that state a diagnosis as fact, with no hedge and no record behind it.
    ``known_terms``: words of the person's recorded conditions (a stated fact, not a guess)."""
    from haven.brain.context import mentions

    # Only "What it could mean" counts: the records section states recorded facts.
    meaning = answer.split("## What it could mean", 1)
    text = meaning[1] if len(meaning) == 2 else ("" if "## What your records show" in answer else answer)
    # A chip after the full stop belongs to the sentence before it.
    text = re.sub(r"([.!?])\s*((?:\[\[(?:record|ref):[^\]]+\]\])+)", r" \2\1", text)
    out = []
    for sent in _sentences(text):
        if "[[record:" in sent:
            continue
        if known_terms and mentions(sent, set(known_terms)):
            continue
        if _DIAGNOSIS.search(sent) and not _HEDGE.search(sent):
            out.append(sent[:200])
    return out
