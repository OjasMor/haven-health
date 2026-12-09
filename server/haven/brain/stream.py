"""Turning the model's raw text stream into what the interface sees.

``AnswerFilter.feed(chunk)`` returns text that is safe to send now; ``finish()`` returns
the rest. Along the way it:

- strips the answer card (a fenced block with info string ``haven-card``, or a ``json``
  block that looks like a card) and keeps its text for ``card.parse_card``;
- turns citation aliases (``[R3]``, ``[R3, R5]``, ``[M1]``) into ``[[record:<id>]]`` and
  ``[[ref:<id>]]``, and drops aliases that do not exist (a model can invent them);
- normalises the two section headings to exactly ``## What your records show`` and
  ``## What it could mean`` (contracts.ANSWER_SECTIONS);
- holds back a partial fence or citation at the end of a chunk so nothing half-formed
  ever reaches the screen;
- releases text sentence by sentence and runs the medicine guard on each sentence
  (design §5 rule 6): a sentence telling someone to start, stop or change a prescription,
  or giving a dose number, is replaced with a pointer to the doctor, pharmacist or label.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from haven.brain import wording
from haven.brain.context import Aliases, mentions
from haven.contracts import ANSWER_CARD_FENCE, ANSWER_SECTIONS

_CITE = re.compile(r"\[\s*((?:[RM]\d{1,3})(?:\s*[,;/]\s*(?:and\s+)?[RM]\d{1,3})*)\s*\]", re.I)
_CITE_PARTIAL = re.compile(r"\[[\sRMrm\d,;/and]*$")
_FENCE_OPEN = re.compile(r"(?:^|\n)[ \t]*```[ \t]*([\w-]*)[ \t]*\n")
_FENCE_CLOSE = re.compile(r"\n[ \t]*```[ \t]*(?:\n|$)")

_HEADINGS = [
    (re.compile(r"^\s*(?:#{1,6}\s*|\*\*)?\s*what (?:your|the|their|his|her|my)? ?records? (?:shows?|say)\s*:?\s*(?:\*\*)?\s*:?\s*$", re.I),
     f"## {ANSWER_SECTIONS[0]}"),
    (re.compile(r"^\s*(?:#{1,6}\s*|\*\*)?\s*what (?:it|this|these|that) (?:could|might|may) mean\s*:?\s*(?:\*\*)?\s*:?\s*$", re.I),
     f"## {ANSWER_SECTIONS[1]}"),
]

# ---------------------------------------------------------------- medicine guard (rule 6)

_SAFE_CONTEXT = re.compile(
    r"\b(?:doctor|pharmacist|prescriber|gp|nurse|clinician|care team|without (?:talking|checking|asking)|"
    r"before (?:stopping|changing|starting)|don't|do not|never|shouldn't|should not|label|"
    r"leaflet|package insert|ask)\b", re.I)
_CHANGE_VERB = (r"(?:stop|stopping|skip|skipping|increase|increasing|decrease|decreasing|reduce|"
                r"reducing|double|doubling|halve|halving|cut back|cutting back|cut down|cut|cutting|split|lower|"
                r"lowering|raise|raising|switch|switching|start|starting|come off|coming off|"
                r"taper|tapering|wean|weaning)")
_MED_OBJECT = (r"(?:dose|dosage|doses|medicine|medicines|medication|medications|tablets?|pills?|"
               r"insulin|prescription|statin|it|them|\w+(?:pril|sartan|olol|statin|formin|dipine|"
               r"azole|cillin|mycin|prazole|tidine|xetine|pram|line|thyroxine|xine|lol))")
_DOSE_CHANGE = [
    re.compile(rf"\b(?:you|he|she|they|we) (?:should|can|could|may|might|need to|ought to|"
               rf"may want to|might want to|could try to|can try to)\s+(?:\w+\s+){{0,2}}{_CHANGE_VERB}\b"
               rf"(?:\s+\w+){{0,5}}?\s+{_MED_OBJECT}\b", re.I),
    re.compile(rf"\b(?:try|consider|go ahead and|it'?s (?:ok|okay|fine|safe) to)\s+(?:\w+\s+){{0,2}}"
               rf"{_CHANGE_VERB}\b(?:\s+\w+){{0,5}}?\s+{_MED_OBJECT}\b", re.I),
    re.compile(rf"(?:^|[.!?]\s+|\n\s*[-*]?\s*){_CHANGE_VERB}\s+(?:taking\s+)?(?:your|the|his|her|their)\s+"
               rf"(?:\w+\s+){{0,3}}?{_MED_OBJECT}\b", re.I),
]
_DOSE_UNIT = (r"(?:mg|mcg|µg|micrograms?|milligrams?|units?|ml|mL|tablets?|pills?|capsules?|"
              r"puffs?|teaspoons?|tsp)")
# Instructions only ("Take 400 mg", "you can give her 5 ml"), not statements of what someone
# already takes ("You take atorvastatin 20 mg once a day [R3]").
_DOSE_NUMBER = re.compile(
    r"(?:^|[.!?:]\s+|\n\s*[-*]?\s*|\b(?:you|he|she|they|we) (?:can|could|should|may|might|"
    r"need to|ought to|want to) |\b(?:try|then|just|simply|please) )"
    r"(?:take|give|have|use|try|increase (?:it )?to|reduce (?:it )?to|go up to|cut (?:it )?to)\s+"
    rf"(?:[\w-]+\s+){{0,3}}?(\d+(?:\.\d+)?)\s*{_DOSE_UNIT}\b", re.I)
_MG_PER_KG = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg)\s*(?:/|per)\s*kg\b", re.I)

SAFE_CHANGE = ("Please don't start, stop or change a prescribed medicine without talking to "
               "the doctor or pharmacist first.")
SAFE_DOSE = "For the right dose, follow the label or ask the pharmacist."


def medicine_issue(sentence: str, allowed: set[str] | frozenset[str] = frozenset()) -> str | None:
    """"change" or "dose" when a sentence breaks the medicines rule, else None. Numbers in
    ``allowed`` (the person's own recorded doses) may be restated. A question ("Could we try a
    lower dose…?") is something to ask the doctor, not an instruction to the family."""
    if sentence.strip().rstrip("*_\"' )").endswith("?"):
        return None
    if _MG_PER_KG.search(sentence):
        return "dose"
    m = _DOSE_NUMBER.search(sentence.strip())
    if m and not re.search(r"\b(?:prescribed|label says|on the label)\b", sentence, re.I):
        from haven.brain.context import norm_number

        if norm_number(m.group(1)) not in allowed:
            return "dose"
    for pat in _DOSE_CHANGE:
        m = pat.search(sentence)
        if m and not _SAFE_CONTEXT.search(sentence):
            return "change"
    return None


# ---------------------------------------------------------------- the filter


# A model answer that starts mid-sentence after the code's records section is leaked
# planning (thinking budget ran out mid-thought); the real answer follows a heading line.
_MEAN_HEAD = re.compile(r"^[ \t>*_#-]*\**\s*What it could mean\s*\**\s*:?\s*\**\s*$",
                        re.I | re.M)
LEAK_WINDOW = 4000  # characters held while looking for the heading


def _looks_cut(text: str) -> bool:
    """True when text starts the way a cut-off thought does: lower case or punctuation."""
    t = text.lstrip(" *-•_")
    if not t:
        return False
    if t[0].islower():
        return not t[1:2].isupper()  # "eGFR is…" is an ordinary start
    return t[0] in ",.;:)"


@dataclass
class AnswerFilter:
    aliases: Aliases
    guard_medicines: bool = True
    allowed_numbers: set[str] = field(default_factory=set)  # recorded doses may be restated
    person: str | None = None  # first name of the person the question is about
    asker_is_person: bool = False  # the question is about the person asking ("me")
    condition_terms: set[str] = field(default_factory=set)  # words of the person's recorded conditions
    softened: list[str] = field(default_factory=list)  # sentences whose certainty was rewritten
    dropped_citations: list[tuple[str, str]] = field(default_factory=list)  # (alias, sentence)
    _section_cited: set[str] = field(default_factory=set)
    _in_meaning: bool = False  # inside "## What it could mean" (where certainty is checked)
    records_from_code: bool = False  # "What your records show" was written by code already
    _suppress: bool = False  # inside a records section the model wrote anyway (dropped)
    _model_started: bool = False
    _lead: str = ""
    dropped_lead: str = ""  # leaked planning dropped from the start of the model's answer
    _prev_sentence: str = ""
    card_text: str | None = None
    cited: list[str] = field(default_factory=list)  # aliases cited, in order
    medicine_flags: list[str] = field(default_factory=list)
    raw: str = ""  # everything the model wrote (for checks), card included
    _pending: str = ""  # not yet released
    _in_fence: bool = False
    _fence_info: str = ""
    _fence_body: str = ""
    _said_safe: set[str] = field(default_factory=set)
    emitted: str = ""

    # -- public

    def code(self, text: str) -> str:
        """Text Haven's code wrote (the records section): cleaned the same way, never
        suppressed, and remembered so the model's own copy of that section is dropped."""
        out = self._clean(text)
        self.records_from_code = True
        self._in_meaning = False
        self.emitted += out
        return out

    def feed(self, chunk: str) -> str:
        self.raw += chunk
        if self.records_from_code and not self._model_started:
            # After the code-written records section the model must start with "## What it
            # could mean"; on the real model it sometimes just carries on. Add the heading.
            self._lead += chunk
            stripped = self._lead.lstrip()
            if len(stripped) < 3 and not stripped.startswith(("#", "`")):
                return ""
            if not stripped.startswith(("#", "```")) and _looks_cut(stripped):
                # Starting mid-sentence ("wax-like substance in the blood…") is the model's
                # own planning spilling over when its thinking budget ran out (Q8 pass 5).
                # Hold it until the real section heading, and drop what came before.
                m = _MEAN_HEAD.search(self._lead)
                if m is None and len(self._lead) < LEAK_WINDOW:
                    return ""
                if m is not None:
                    self.dropped_lead = self._lead[: m.start()]
                    self._lead = self._lead[m.end():]
                    stripped = f"## {ANSWER_SECTIONS[1]}"
                    self._lead = f"## {ANSWER_SECTIONS[1]}\n\n" + self._lead.lstrip()
            self._model_started = True
            chunk, self._lead = self._lead, ""
            if not stripped.startswith(("#", "```")):
                chunk = f"## {ANSWER_SECTIONS[1]}\n\n" + chunk.lstrip()
        self._pending += chunk
        return self._drain(final=False)

    def finish(self) -> str:
        if self._lead and not self._model_started:
            self._model_started = True
            lead, self._lead = self._lead, ""
            m = _MEAN_HEAD.search(lead) if _looks_cut(lead.lstrip()) else None
            if m is not None:
                self.dropped_lead, lead = lead[: m.start()], lead[m.end():]
            self._pending += (f"## {ANSWER_SECTIONS[1]}\n\n" + lead.lstrip()) if lead.strip() else lead
        out = self._drain(final=True)
        if self._in_fence:  # an unclosed fence at the end: take it as the card if it parses
            self._close_fence(self._fence_body)
        return out

    # -- internals

    def _drain(self, *, final: bool) -> str:
        out = []
        while True:
            if self._in_fence:
                m = _FENCE_CLOSE.search(self._pending)
                if not m:
                    if final:
                        self._fence_body += self._pending
                        self._pending = ""
                    break
                body = self._fence_body + self._pending[: m.start()]
                self._pending = self._pending[m.end():]
                self._fence_body = ""
                self._in_fence = False
                leftover = self._close_fence(body)
                if leftover:
                    out.append(self._release(leftover, final=True))
                continue
            m = _FENCE_OPEN.search(self._pending)
            if m:
                before = self._pending[: m.start()]
                out.append(self._release(before + ("\n" if m.group(0).startswith("\n") else ""), final=True))
                self._fence_info = m.group(1).lower()
                self._pending = self._pending[m.end():]
                self._in_fence = True
                continue
            # Hold back a possible fence start at the end.
            hold = 0
            tail = self._pending[-40:]
            for i in range(len(tail)):
                frag = tail[i:]
                if re.fullmatch(r"\n?[ \t]*`{1,3}[\w-]*[ \t]*", frag) and not final:
                    hold = len(frag)
                    break
            ready = self._pending[: len(self._pending) - hold] if hold else self._pending
            self._pending = self._pending[len(ready):]
            out.append(self._release(ready, final=final))
            break
        text = "".join(out)
        self.emitted += text
        return text

    def _close_fence(self, body: str) -> str:
        """Returns text to show (a non-card block goes back into the answer)."""
        info = self._fence_info
        if info == ANSWER_CARD_FENCE or (info in ("", "json") and _looks_like_card(body)):
            self.card_text = body.strip()
            return ""
        return f"\n```{info}\n{body}\n```\n"

    _carry: str = ""

    def _release(self, text: str, *, final: bool) -> str:
        """Sentence-by-sentence release with citations, headings and the medicine guard."""
        buf = self._carry + text
        if not final:
            # Keep an unfinished citation and the unfinished sentence for later.
            cut = _last_boundary(buf)
            m = _CITE_PARTIAL.search(buf[cut:])
            if m:
                cut = min(cut, cut + m.start()) if cut + m.start() < len(buf) else cut
            self._carry = buf[cut:]
            buf = buf[:cut]
        else:
            self._carry = ""
        if not buf:
            return ""
        return self._clean(buf)

    def _clean(self, text: str) -> str:
        lines = text.split("\n")
        for i, line in enumerate(lines):
            for pat, heading in _HEADINGS:
                if pat.match(line):
                    lines[i] = heading
                    break
        text = "\n".join(lines)
        # The model must never show its scaffolding ("FACTS", "the brief") to the family.
        text = re.sub(r"\s*\[(?:FACTS|facts|Facts|records?)\]", "", text)
        text = re.sub(r"\s*\[(?:[A-Z][A-Z _/-]{2,})\]", "", text)  # "[PERSON]", "[AGE]", "[PROFILE]"
        # Bracket labels the model copies from the brief or invents: "[common]", "[less
        # likely]", "[ldl (bad cholesterol)]". Citations ([R3], [M1]) and markdown links stay.
        text = re.sub(r"\s*\[(?![RM]\d{1,3}\b)(?![RM]\d{1,3}\s*[,;/])(?:[a-z][^\[\]\n]{0,48}|"
                      r"(?:very |less |more |most )?(?:common|likely|unlikely|rare|possible))\](?!\()",
                      "", text, flags=re.I)
        text = re.sub(r"\b(?:in|from|per|according to) (?:the )?FACTS\b", "in the records", text)
        text = re.sub(r"\bFACTS\b", "the records", text)
        text = wording.plain(text)
        out = []
        for line in re.split(r"(\n)", text):
            if line == "\n":
                out.append(line)
                continue
            if line.startswith("## "):
                self._section_cited.clear()
                self._in_meaning = line.strip() == f"## {ANSWER_SECTIONS[1]}"
                # Code already wrote "What your records show": drop the model's own copy.
                self._suppress = self.records_from_code and line.strip() == f"## {ANSWER_SECTIONS[0]}"
                if self._suppress:
                    continue
                out.append(line)
                continue
            if self._suppress:
                continue
            out.append(self._sentences(line))
        text = "".join(out)
        text = re.sub(r"(?<=\S)[ \t]{2,}(?=\S)", " ", text)  # a dropped chip leaves two spaces
        if self.guard_medicines:
            text = self._guard(text)
        return text

    def _sentences(self, line: str) -> str:
        """Citations checked against their own sentence, de-duplicated per section and put
        after the full stop; stated diagnoses softened."""
        parts = re.split(r"((?<=[.!?])\s+)", line)
        out = []
        for part in parts:
            if not part.strip():
                out.append(part if (not part or "\n" in part) else " ")
                continue
            # Chips at the very start of a part were written after the previous sentence's
            # full stop: they belong to that sentence ("…range. [R3] It was 102…").
            lead = re.match(r"^\s*((?:\[\s*[RM]\d{1,3}(?:\s*[,;/]\s*(?:and\s+)?[RM]\d{1,3})*\s*\]\s*)+)", part, re.I)
            lead_chips = []
            if lead:
                for alias in re.findall(r"[RM]\d{1,3}", lead.group(1), re.I):
                    chip = self._chip(alias.upper(), self._prev_sentence)
                    if chip and chip not in lead_chips:
                        lead_chips.append(chip)
                part = part[lead.end():]
            body = _CITE.sub("", part)
            body = re.sub(r"^[ \t]{2,}", " ", body)  # double space across a chunk boundary
            body_text = body.strip()
            context = body_text if re.search(r"[A-Za-z]{2}", body_text) else self._prev_sentence
            chips = []
            for m in _CITE.finditer(part):
                for alias in re.findall(r"[RM]\d{1,3}", m.group(1), re.I):
                    chip = self._chip(alias.upper(), context)
                    if chip and chip not in chips:
                        chips.append(chip)
            if lead_chips:
                if out and out[-1].strip():
                    out[-1] = out[-1].rstrip() + " " + "".join(lead_chips)
                    if body_text:
                        out.append(" ")
                else:
                    out.append("".join(lead_chips) + (" " if body_text else ""))
                if not body_text:
                    continue
            body = re.sub(r"\s+([.,;:!?])", r"\1", body).rstrip()
            body = re.sub(r"(\S)\s{2,}", r"\1 ", body)
            if re.search(r"[A-Za-z]{2}", body_text):
                cited = bool(chips and any(c.startswith("[[record:") for c in chips))
                backed = cited or (
                    bool(self.condition_terms) and mentions(body_text, self.condition_terms))
                if self._in_meaning and not cited:
                    softer = wording.soften_certainty(body, record_backed=backed, person=self.person,
                                                      asker_is_person=self.asker_is_person)
                else:
                    # Stating a recorded fact is not a diagnosis: only fix who it is about.
                    softer = wording.fix_person(body, person=self.person,
                                                asker_is_person=self.asker_is_person)
                if softer != body:
                    self.softened.append(body.strip())
                    body = softer
                self._prev_sentence = body_text
            if chips:
                if body and not re.search(r"[.!?:]$", body) and re.search(r"[A-Za-z0-9)%]$", body):
                    body += "."
                body = (body + " " if body else "") + "".join(chips)
            out.append(body)
        return "".join(out)

    def _chip(self, alias: str, sentence: str) -> str | None:
        ref = self.aliases.resolve(alias)
        if ref is None:
            return None
        terms = self.aliases.terms.get(alias)
        if ref.record_id and terms and sentence and not mentions(sentence, terms):
            self.dropped_citations.append((alias, sentence[:120]))
            return None  # the sentence does not state this record's fact
        key = ref.record_id or ref.reference_id or alias
        if key in self._section_cited:
            return None  # one chip per record per section
        self._section_cited.add(key)
        if alias not in self.cited:
            self.cited.append(alias)
        return f"[[record:{ref.record_id}]]" if ref.record_id else f"[[ref:{ref.reference_id}]]"

    def _guard(self, text: str) -> str:
        parts = re.split(r"(?<=[.!?])(\s+)", text)
        out = []
        for part in parts:
            issue = medicine_issue(part, self.allowed_numbers) if part.strip() else None
            if issue is None:
                out.append(part)
                continue
            self.medicine_flags.append(part.strip())
            safe = SAFE_CHANGE if issue == "change" else SAFE_DOSE
            if safe in self._said_safe:
                continue
            self._said_safe.add(safe)
            prefix = re.match(r"\s*(?:[-*]\s+|\d+\.\s+)?", part).group(0)
            out.append(prefix + safe)
        return "".join(out)


def _last_boundary(text: str) -> int:
    """Index just after the last sentence end or newline (0 when none)."""
    best = 0
    for m in re.finditer(r"(?:[.!?](?:\*\*|\)|\")?(?=\s))|\n", text):
        best = m.end()
    return best


def _looks_like_card(body: str) -> bool:
    b = body.strip()
    return b.startswith("{") and '"care"' in b and ('"kind"' in b or '"possibilities"' in b)
