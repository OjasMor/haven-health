"""The "What your records show" section, written by code the moment the facts are ready.

The family reads their own records within a second or two, before the model has said
anything; the model then writes only "What it could mean" and the card. Every number,
difference and trend word here comes from code (context.LabFact), so the model has nothing
to restate. A page attached with the question comes first, marked as not yet checked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from haven.brain.context import Context, LabFact, long_date, mentions, month_year, with_unit
from haven.contracts import ANSWER_SECTIONS, Member

MAX_FACTS = 4


@dataclass
class AttachedReading:
    """What Haven read from a page attached with the question (not yet in the records)."""

    name: str
    value: float | None
    unit: str
    value_text: str | None = None
    flag: str | None = None
    range_text: str | None = None
    # Exactly as the page printed them, for a page that is not the asker's (no judging).
    printed_unit: str | None = None
    page_flag: str | None = None  # the page's own H/L mark, if it printed one
    printed_name: str | None = None


@dataclass
class Attached:
    label: str  # "the page you attached" / the file name
    ready: bool  # Haven has finished reading it
    readings: list[AttachedReading] = field(default_factory=list)
    text: str | None = None  # the page's text, when there is no structured reading
    # Importers are asking who the page is for (Import.needs == "member"): nothing has been
    # read into results until the person answers.
    waiting: bool = False

    @property
    def stop_here(self) -> bool:
        """Nothing for the model to answer from yet: still reading, or waiting to be told
        whose page it is with no results read."""
        return not self.ready or (self.waiting and not self.readings)


def _whose(member: Member | None) -> tuple[str, str]:
    """("Your", "your") or ("Rosa's", "her")-style possessives for sentences."""
    if member is None:
        return "The family's", "their"
    rel = (member.relation or "").strip().lower()
    if rel in ("me", "self", "myself"):
        return "Your", "your"
    pron = (member.pronouns or "").lower()
    poss = "her" if pron.startswith("she") else "his" if pron.startswith("he") else "their"
    if not pron:
        poss = {"female": "her", "male": "his"}.get(member.sex or "", "their")
    return f"{member.name.split()[0]}'s", poss


SHAPES = {
    "rising": "has been going up",
    "falling": "has been coming down",
    "steady": "has stayed about the same",
    "up_down": "went up, then came down",
    "down_up": "came down, then went up",
    "mixed": "has gone up and down",
}
WIGGLE = 0.25  # a step back smaller than this share of the series' own range is noise


def _no_reversal(vals: list[float], up: bool, tol: float) -> bool:
    """True when the series never moves against ``up`` by more than ``tol`` from its best so far."""
    best = vals[0]
    for v in vals[1:]:
        if (up and best - v > tol) or (not up and v - best > tol):
            return False
        best = max(best, v) if up else min(best, v)
    return True


def _turn(vals: list[float]) -> tuple[str, int] | None:
    """("up_down", i) or ("down_up", i): one clear turn at index i, each leg moving at least
    a quarter of the range with no reversal bigger than the wiggle allowance."""
    rng = max(vals) - min(vals)
    tol = WIGGLE * rng
    for shape, i in (("up_down", vals.index(max(vals))), ("down_up", vals.index(min(vals)))):
        if i in (0, len(vals) - 1):
            continue
        first, second = vals[: i + 1], vals[i:]
        up_first = shape == "up_down"
        if (abs(vals[i] - vals[0]) >= WIGGLE * rng and abs(vals[-1] - vals[i]) >= WIGGLE * rng
                and _no_reversal(first, up_first, tol) and _no_reversal(second, not up_first, tol)):
            return shape, i
    return None


def trend_shape(values: list[float]) -> str | None:
    """The shape of a series (oldest first), in code: "rising", "falling", "steady",
    "up_down", "down_up" or "mixed". Small steps back are judged against the series' own
    range, so creatinine 1.02, 1.08, 1.12, 1.17, 1.21, 1.18, 1.22, 1.19 is rising, not
    "up and down" (QA pass 5), and 26, 21, 19, 31, 38 is down then up, not a steady rise."""
    vals = [v for v in values if v is not None]
    if len(vals) < 3:
        return None
    base = max(abs(v) for v in vals) or 1.0
    rng = max(vals) - min(vals)
    if rng / base <= 0.05:
        return "steady"
    tol = WIGGLE * rng
    net = vals[-1] - vals[0]
    if net >= rng * 0.5 and _no_reversal(vals, True, tol):
        return "rising"
    if -net >= rng * 0.5 and _no_reversal(vals, False, tol):
        return "falling"
    turn = _turn(vals)
    return turn[0] if turn else "mixed"


def trend_phrase(points: list[tuple[str, float]]) -> str | None:
    """"Since June 2023 it has been going up." / "Since June 2023 it went up until March
    2025, then came down." The words, the turn and its month all come from code."""
    vals = [v for _, v in points]
    shape = trend_shape(vals)
    if shape is None:
        return None
    since = month_year(points[0][0])
    turn = _turn(vals) if shape in ("up_down", "down_up") else None
    if turn:
        when = month_year(points[turn[1]][0])
        verb = ("went up until {w}, then came down" if shape == "up_down"
                else "came down until {w}, then went up").format(w=when)
        return f"Since {since} it {verb}."
    return f"Since {since} it {SHAPES[shape]}."


def fact_sentences(f: LabFact, whose: str) -> str:
    """Two short sentences about one result, numbers and words from code."""
    name = f.name if f.name[:2].isupper() else f.name[:1].lower() + f.name[1:]
    s = f"{whose} latest {name} was {f.shown_value} on {long_date(f.date)}"
    if f.note:
        s += f", {f.note[:1].lower() + f.note[1:].rstrip('.')}"
    elif f.value2 is not None and f.flag == "high":
        s += ", which is above the usual range of under 120/80 mmHg"
    elif f.flag in ("high", "low", "critical_high", "critical_low") and f.range_text:
        word = "above" if "high" in f.flag else "below"
        far = "far " if f.flag.startswith("critical") else ""
        s += f", {far}{word} the usual range of {_mid(f.range_text)}"
    elif f.flag == "normal" and f.range_text:
        s += f", within the usual range of {_mid(f.range_text)}"
    s += f". [{f.alias}]"
    if len(f.points) >= 2:
        prev_date, prev = f.points[-2]
        diff = round(f.value - prev, 2)
        # Blood pressure points hold the top number only: say so ("It was 128 mmHg" read as
        # the whole reading, QA pass 5).
        it, it_is = ("The top number", "the top number is") if f.value2 is not None else ("It", "it is")
        if f.direction and f.direction.startswith("about the same"):
            s += f" {it} was {with_unit(prev, f.unit)} in {month_year(prev_date)}, about the same."
        else:
            s += (f" {it} was {with_unit(prev, f.unit)} in {month_year(prev_date)}, so {it_is} "
                  f"{with_unit(abs(diff), f.unit)} {'higher' if diff > 0 else 'lower'}"
                  + (" (better)" if f.direction and "(better)" in f.direction else
                     " (worse)" if f.direction and "(worse)" in f.direction else "") + ".")
        phrase = trend_phrase(f.points) if len(f.points) >= 3 else None
        if phrase:
            if f.value2 is not None:
                phrase = phrase.replace(" it ", " the top number ", 1)
            s += f" {phrase}"
    return s


_TOPIC_WORDS = {  # everyday question words → the results that answer them
    "iron": {"ferritin", "iron", "hemoglobin", "transferrin", "tibc", "saturation"},
    "anemia": {"hemoglobin", "ferritin", "iron", "hematocrit"}, "anaemia": {"hemoglobin", "ferritin", "iron"},
    "kidney": {"egfr", "creatinine", "uacr", "albumin", "bun"}, "kidneys": {"egfr", "creatinine", "uacr"},
    "cholesterol": {"ldl", "hdl", "cholesterol", "triglycerides"}, "sugar": {"a1c", "hba1c", "glucose"},
    "diabetes": {"a1c", "hba1c", "glucose"}, "thyroid": {"tsh", "t4", "t3"},
    "liver": {"alt", "ast", "alkaline", "bilirubin", "ggt"}, "pressure": {"pressure", "systolic"},
    "heart": {"pressure", "cholesterol", "ldl"}, "weight": {"weight", "bmi"},
    "grow": {"height", "weight", "bmi"}, "growing": {"height", "weight", "bmi"},
    "growth": {"height", "weight", "bmi"}, "tall": {"height"}, "height": {"height"},
}


ACUTE = {"temperature", "heart_rate", "respiratory_rate", "spo2"}  # readings of the moment
ACUTE_DAYS = 14


def stale(f: LabFact, today: date | None = None) -> bool:
    """A reading of the moment (a fever, a fast pulse) from weeks ago is not something to
    discuss now (QA pass 5: Lucy's fever from May in a whole-family list). Lab results stay:
    a high result nobody has rechecked is still open."""
    if f.key not in ACUTE or not f.date:
        return False
    try:
        when = date.fromisoformat(f.date[:10])
    except ValueError:
        return False
    return ((today or date.today()) - when).days > ACUTE_DAYS


def _relevant_facts(context: Context, question: str) -> list[LabFact]:
    q = question.lower()
    extra: set[str] = set()
    for word, linked in _TOPIC_WORDS.items():
        if re.search(rf"\b{word}\b", q):
            extra |= linked
    picked = []
    for f in context.facts:
        terms = context.aliases.terms.get(f.alias, set())
        if (terms and (mentions(q, terms) or (extra and terms & extra))) or f.name.lower() in q:
            picked.append(f)
    return picked


def _relevant_records(context: Context, question: str, kinds: tuple[str, ...]) -> list[str]:
    out = []
    for alias, ref in context.aliases.records.items():
        if ref.kind not in kinds:
            continue
        terms = context.aliases.terms.get(alias, set())
        if terms and mentions(question.lower(), terms):
            out.append(alias)
    return out


def _topic_words(question: str) -> set[str]:
    q = question.lower()
    out = {w for w in re.findall(r"[a-z0-9]{3,}", q)}
    for word, linked in _TOPIC_WORDS.items():
        if re.search(rf"\b{word}\b", q):
            out |= linked
    return out


def _rank_readings(readings: list[AttachedReading], question: str) -> list[AttachedReading]:
    """The readings the question is about first, then the flagged ones, then the rest."""
    words = _topic_words(question)

    def key(r: AttachedReading) -> tuple[int, int]:
        name_words = set(re.findall(r"[a-z0-9]{3,}", r.name.lower()))
        relevant = bool(name_words & words)
        flagged = r.flag not in (None, "normal")
        return (0 if relevant else 1, 0 if flagged else 1)

    return sorted(readings, key=key)  # stable: page order within each group


def _reading_bits(readings: list[AttachedReading], question: str) -> tuple[list[str], int]:
    """Up to six readings as "TSH is 6.1 mIU/L, above the usual range of …", the ones the
    question names first; and how many more the page has."""
    ranked = _rank_readings(list(readings), question)
    bits = []
    for r in ranked[:6]:
        nm = r.name if r.name[:2].isupper() else r.name[:1].lower() + r.name[1:]
        if r.value is None:
            bits.append(f"{nm} is {r.value_text}")
            continue
        s = f"{nm} is {with_unit(r.value, r.unit)}"
        if r.flag in ("high", "low", "critical_high", "critical_low") and r.range_text:
            s += f", {'above' if 'high' in r.flag else 'below'} the usual range of {_mid(r.range_text)}"
        elif r.flag == "normal" and r.range_text:
            s += f", within the usual range of {_mid(r.range_text)}"
        bits.append(s)
    return bits, max(0, len(ranked) - 6)


_PAGE_FLAGS = {"high": "marked high on the page", "critical_high": "marked high on the page",
               "low": "marked low on the page", "critical_low": "marked low on the page",
               "abnormal": "marked abnormal on the page"}


def _printed_bits(readings: list[AttachedReading], question: str) -> tuple[list[str], int]:
    """Someone else's page as it was printed: name, value and unit exactly as read, and the
    page's own H/L mark. Never judged against a range, and no range shown: Haven does not
    know whose ranges apply, and a wrong "within the usual range" is worse than none (QA
    re-check: a glucose of 6.8 mmol/L called within 3 to 9). Rows whose value cannot be
    right for the unit read (hemoglobin 128 g/dL) are left out."""
    ranked = [r for r in _rank_readings(list(readings), question) if not _implausible(r)]
    bits = []
    for r in ranked[:6]:
        name = r.printed_name or r.name
        value = r.value_text if r.value is None else _num(r.value)
        unit = (r.printed_unit or "").strip()
        s = f"{name} {value}" + (f" {unit}" if unit else "")
        if r.page_flag in _PAGE_FLAGS:
            s += f" ({_PAGE_FLAGS[r.page_flag]})"
        bits.append(s)
    return bits, max(0, len(ranked) - 6)


def _num(v: float) -> str:
    return str(int(v)) if v == int(v) else f"{v:.3f}".rstrip("0").rstrip(".")


def _implausible(r: AttachedReading) -> bool:
    """A value that cannot be right in the unit read: more than four times past either end
    of the usual adult range for that test in that unit (a misread row or unit)."""
    if r.value is None or not r.printed_unit:
        return False
    from haven.knowledge import labs

    try:
        from haven.importers.common import implausible

        if implausible(r.printed_name or r.name, r.value, r.printed_unit):
            return True
    except Exception:
        pass
    d = labs.canonical(r.printed_name or r.name, None, r.printed_unit)
    if d is None or labs.normalise_unit(r.printed_unit) != labs.normalise_unit(d.unit):
        return False
    rr = labs.reference_range(d.key, None, None)
    lo, hi = (getattr(rr, "low", None), getattr(rr, "high", None)) if rr else (None, None)
    return bool((hi and r.value > 4 * hi) or (lo and lo > 0 and r.value < lo / 4))


def _mid(text: str) -> str:
    """A range note set inside a sentence: "Under 100.4 °F" → "under 100.4 °F"."""
    return text[:1].lower() + text[1:] if text[:1].isupper() and not text[:2].isupper() else text


def other_person_part(att: Attached, owner, asked_first: str | None, question: str,
                      page_alias: str | None = None) -> str:
    """The whole answer when the attached page is someone else's: who it is for, what it
    shows in the third person, and what to do. No care level, no advice for the person
    being asked about, and none of their own results beside it (QA pass 5)."""
    cite = f" [{page_alias}]" if page_alias else ""
    who = owner.name or "someone else"
    first = owner.first if owner.first and len(owner.first) > 1 else None
    their = f"{first}'s" if first else (f"{owner.name}'s" if owner.name else None)
    if not owner.name and asked_first:
        # Text on the page, but no name Haven could read with certainty (QA on 0ad5c65).
        lead = (f"Haven could not read whose name is on the page you attached, so it is not "
                f"reading it as {asked_first}'s.{cite}")
    elif not owner.name:
        lead = f"Haven could not read whose name is on the page you attached.{cite}"
    elif owner.kind == "unsure" and asked_first:
        lead = (f"The page you attached names {who}, and Haven cannot be sure that is "
                f"{asked_first}, so it is not reading it as {asked_first}'s.{cite}")
    elif asked_first:
        lead = f"The page you attached is for {who}, not {asked_first}.{cite}"
    else:
        lead = f"The page you attached is for {who}, who is not in the family on Haven.{cite}"
    parts = [lead]
    if not att.ready:
        parts.append("Haven is still reading it.")
    elif att.waiting and not att.readings:
        parts.append("Haven has not read the results on it yet: it is waiting for you to say "
                     "who the page is for, in Add a record.")
    elif att.readings:
        bits, more = _printed_bits(att.readings, question)
        if bits:
            body = (f"On {their} page, as printed: " if their else "On the page, as printed: ") + "; ".join(bits) + "."
            if more:
                body += f" The page has {more} more results."
            parts.append(body + " Haven has not checked these.")
        else:
            parts.append(f"Haven read the words on {their or 'the'} page but no results it could list.")
    elif att.text:
        parts.append(f"Haven read the words on {their or 'the'} page but no results it could list.")
    else:
        parts.append(f"Haven could not read any results from {their or 'the'} page.")
    mine = f" with {asked_first}'s" if asked_first else ""
    if owner.kind == "unsure" and asked_first:
        todo = (f"If it is {asked_first}'s, add it to {asked_first}'s records in Add a record, "
                "then ask again. If it is someone else's in the family, add it for them.")
    else:
        todo = "If it belongs to someone in the family, add it for them in Add a record, then ask about them."
    parts.append(f"Haven has not added it to anyone's records and has not compared it{mine}. {todo}")
    return "\n\n".join(parts)


def attached_part(att: Attached, whose_lower: str, question: str = "", owner=None,
                  subject_first: str | None = None) -> str:
    if not att.ready:
        return ("Haven is still reading the page you attached. Once it is ready, ask again and "
                "the answer will be about that page.")
    if att.waiting and not att.readings:
        return ("Haven has not read the results on the page you attached yet: it is waiting for "
                "you to say who the page is for. Answer that in Add a record, then ask again.")
    if not att.readings:
        if att.text:
            return ("Here is what the page you attached says, as Haven read it (not yet checked "
                    "or added to the records).")
        return "Haven could not read any results from the page you attached."
    bits, more = _reading_bits(att.readings, question)
    lead = "On the page you attached, " + "; ".join(bits) + "."
    if more:
        lead += f" The page has {more} more results."
    lead += " Haven has not added these to the records yet: check them in Add a record."
    # Whose records the page is set beside, said plainly (QA pass 5).
    if owner is not None and owner.kind == "confirmed" and owner.name and subject_first:
        lead += (f" The page names {owner.name}; you said it is {subject_first}'s, so the results "
                 f"below are {subject_first}'s earlier ones, for comparison.")
    elif owner is not None and owner.kind in ("match", "family") and owner.name and subject_first:
        lead += (f" The page names {owner.name}, so the results below are {subject_first}'s "
                 "earlier ones, for comparison.")
    elif subject_first:
        lead += (f" The page has no name on it that Haven could read, so it is compared with "
                 f"{subject_first}'s records below.")
    else:
        lead += " The results below are older ones, for comparison."
    return lead


def build(context: Context, question: str, member: Member | None, kind: str, *,
          attached: Attached | None = None, owner=None, picture_owner=None) -> str:
    """Markdown for "What your records show", with [R…] citations (the filter makes chips)."""
    whose, _poss = _whose(member)
    lines = [f"## {ANSWER_SECTIONS[0]}", ""]
    if attached is not None:
        lines += [attached_part(attached, whose.lower(), question, owner,
                                member.name.split()[0] if member else None), ""]
    elif picture_owner is not None:
        # A picture of a page attached with "+": say whose records it is set beside.
        theirs = f"{member.name.split()[0]}'s records" if member else "the family's records"
        if picture_owner.name and picture_owner.kind in ("match", "confirmed", "family"):
            lines += [f"The page you attached names {picture_owner.name}, so it is compared with "
                      f"{theirs} below.", ""]
        else:
            lines += [f"The page you attached has no name on it that Haven could read, so it is "
                      f"compared with {theirs} below.", ""]
    not_ready = attached is not None and attached.stop_here
    facts = [] if not_ready else _relevant_facts(context, question)
    if not facts and not not_ready and attached is None and (kind == "result" or member is None):
        facts = [f for f in context.facts if f.flag not in (None, "normal") and not stale(f)]
    facts = facts[:MAX_FACTS]
    items = []
    for f in facts:
        owner = whose if member is not None else f"{f.member_name.split()[0]}'s"
        items.append(fact_sentences(f, owner))
    kinds = ("condition", "medication", "allergy") if kind == "medicine" else ("condition", "medication")
    if re.search(r"\b(?:vaccin\w*|immuni[sz]\w*|shots?|jabs?|booster)\b", question, re.I):
        kinds = kinds + ("immunization",)
    picked = [] if not_ready else _relevant_records(context, question, kinds)
    if not picked and not not_ready and kind in ("symptom", "image"):
        # A symptom: the person's ongoing conditions are always relevant background.
        picked = [a for a, r in context.aliases.records.items() if r.kind == "condition"][:3]
    if "immunization" in kinds and not not_ready:
        vacc = [a for a, r in context.aliases.records.items() if r.kind == "immunization"]
        picked += [a for a in vacc if a not in picked]
    vaccines: list[str] = []
    first_names = {m.id: m.name.split()[0] for m in context.members}
    for alias in picked[:3] if "immunization" not in kinds else picked[:12]:
        ref = context.aliases.records[alias]
        if member is None:
            # Whole family: whose record it is, by name ("The family's records list
            # hyperlipidemia" said nothing about who has it, live check 2026-12-08).
            owner = first_names.get(context.aliases.owner.get(alias, ""))
            whose = f"{owner}'s" if owner else "The family's"
        label = re.sub(r",\s*[A-Z][a-z]+ \d{1,2}, \d{4}$", "", ref.label)
        what = {"condition": "lists", "medication": "list", "allergy": "list an allergy to"}.get(ref.kind, "list")
        if ref.kind == "condition":
            label = label if label[:2].isupper() else label[:1].lower() + label[1:]
            items.append(f"{whose} records list {label}. [{alias}]")
        elif ref.kind == "immunization":
            when = f" on {long_date(ref.date)}" if ref.date else ""
            vaccines.append(f"- {label}{when}. [{alias}]")
        elif ref.kind == "medication":
            status, ended = context.aliases.status.get(alias, (None, None))
            if status in ("stopped", "completed", "resolved"):
                when = f" on {long_date(ended)}" if ended else ""
                items.append(f"{whose} records show {label} was stopped{when}. [{alias}]")
            else:
                items.append(f"{whose} current medicines include {label}. [{alias}]")
        else:
            items.append(f"{whose} records {what} {label}. [{alias}]")
    if vaccines:
        items.append(f"{whose} vaccines on record:\n" + "\n".join(vaccines))
    if kind == "medicine":
        allergies = [a for a, r in context.aliases.records.items() if r.kind == "allergy"]
        if allergies and not any(context.aliases.records[a].kind == "allergy" for a in
                                 _relevant_records(context, question, ("allergy",))):
            names = ", ".join(context.aliases.records[a].label for a in allergies[:3])
            items.append(f"Allergies on record: {names}. " + "".join(f"[{a}]" for a in allergies[:3]))
    if not items and attached is None:
        who = "your" if whose == "Your" else whose
        items.append(f"Nothing in {who} records is about this yet.")
    lines.append("\n\n".join(items))
    return "\n".join(lines).rstrip() + "\n\n"
