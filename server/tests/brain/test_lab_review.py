"""A lab question should be reproducible from the actual records, even without a model."""
import pytest

from haven.brain import build_brain
from haven.brain.context import build_context
from haven.brain.records_section import build
from haven.contracts import ConversationCreate, MemberCreate, RecordIn, SettingsPatch
from haven.db.testing import temp_vault
from haven.testing import FakeModelClient, FakeModelManager


@pytest.fixture
def family(tmp_path):
    vault = temp_vault(tmp_path)
    a, b = [vault.create_member(MemberCreate(name=name, birth_date="1988-05-04"))
            for name in ("Ada", "Ben")]
    yield vault, a, b
    vault.close()


def add(v, m, when, value, title="Ferritin", unit="ng/mL", **opts):
    return v.upsert_record(RecordIn(
        member_id=m.id, source="fhir", kind="lab", title=title, unit=unit,
        occurred_at=when, value_num=value, **opts)).record


def test_range_and_flags_belong_to_the_record(family):
    v, a, _ = family
    add(v, a, "2023-01-01", 30, ref_low=35, ref_high=200)
    add(v, a, "2024-01-01", 30, ref_low=20, ref_high=200)
    add(v, a, "2025-01-01", 30, ref_low=20, ref_high=200, flag="abnormal")
    s = v.lab_series(a.id)[0]
    assert [p.flag for p in s.points] == ["low", "normal", "abnormal"]
    assert [p.ref_low for p in s.points] == [35, 20, 20]
    assert s.what and "iron" in s.what.lower()
    assert build_context(v, a.id, "Ferritin").facts[0].flag == "abnormal"


def test_comparator_and_text_only_results_keep_their_own_units(family):
    v, a, _ = family
    add(v, a, "2024-01-01", None, "Marker A", "IU/L", value_text="<5")
    add(v, a, "2024-02-01", None, "Urine protein", None, value_text="Not detected")
    add(v, a, "2025-02-01", None, "Glucose", "mmol/L", value_text=">11")
    ctx = build_context(v, a.id, "What about my glucose?")
    assert ">11 mmol/L" in ctx.text and ">11 mg/dL" not in ctx.text
    assert "<5 IU/L" in ctx.text and "Not detected" in ctx.text
    records = build(ctx, "What about my glucose?", a, "result")
    assert ">11 mmol/L" in records and "above the usual range" not in records


def test_missing_unit_and_date_are_not_guessed(family):
    v, a, _ = family
    add(v, a, None, 5, "Glucose", None)
    add(v, a, "2024-01-01", 90, "Glucose", "mg/dL")
    ss = v.lab_series(a.id)
    assert len(ss) == 2
    unlabelled = next(s for s in ss if not s.unit)
    assert not unlabelled.latest.date and unlabelled.latest.flag is None
    assert not unlabelled.latest.range_source
    ctx = build_context(v, a.id, "glucose")
    assert "date unknown" in ctx.text and "5 mg/dL" not in ctx.text


def test_prior_citation_and_mixed_sources(family):
    v, a, _ = family
    prior = add(v, a, "2024-01-01", 55, provider="North")
    last = add(v, a, "2025-01-01", 42, provider="North")
    ctx = build_context(v, a.id, "Ferritin")
    f = ctx.facts[0]
    assert ctx.aliases.records[f.previous_alias].record_id == prior.id
    assert ctx.aliases.records[f.alias].record_id == last.id
    assert f"[{f.previous_alias}]" in build(ctx, "Ferritin", a, "result")
    add(v, a, "2026-01-01", 50, provider="South")
    f = build_context(v, a.id, "Ferritin").facts[0]
    assert f.trend_text is None and "provider" in f.comparison_note


async def test_chat_can_pin_two_older_readings_with_exact_sources(family):
    v, a, _ = family
    ids = [add(v, a, f"202{i}-01-01", value, ref_low=20, ref_high=150).id
           for i, value in enumerate((21, 37, 43))]
    client = FakeModelClient()
    chat = build_brain(v, FakeModelManager(doctor=client))
    c = v.create_conversation(ConversationCreate(member_id=a.id))
    events = [e async for e in chat.answer(c.id, "What changed?", member_id=a.id, lab_ids=ids[1::-1])]
    first = next(e.data.text for e in events if e.event == "token")
    assert "21 ng/mL" in first and "37 ng/mL" in first and "16 ng/mL higher" in first
    assert "43 ng/mL" not in first
    assert all(f"[[record:{rid}]]" in first for rid in ids[:2])
    assert any("RESULTS SELECTED" in call["messages"][0].content for call in client.calls)
    assert {s.record_id for s in v.get_conversation(c.id).messages[0].sources} == set(ids[:2])


async def test_locked_cross_profile_and_held_selections_fail_closed_after_emergency(family):
    v, a, b = family
    hidden = add(v, a, "2025-01-01", 987, held=True)
    other = add(v, b, "2025-01-01", 987)
    v.set_lock(b.id, "4321")
    client = FakeModelClient()
    chat = build_brain(v, FakeModelManager(doctor=client))
    c = v.create_conversation(ConversationCreate(member_id=a.id))
    for rid in (hidden.id, other.id, "missing"):
        events = [e async for e in chat.answer(c.id, "I can't breathe", member_id=a.id, lab_ids=[rid])]
        assert [e.event for e in events] == ["emergency", "error"]
        assert "987" not in events[-1].data.message
    assert not client.calls and not v.get_conversation(c.id).messages


def test_guide_range_has_origin_and_does_not_borrow_prior_report(family):
    v, a, _ = family
    add(v, a, "2020-04-01", 101, "LDL", "mg/dL", ref_high=120)
    add(v, a, "2021-04-01", 101, "LDL", "mg/dL")
    s = v.lab_series(a.id)[0]
    assert s.latest.range_source == "guide" and s.ref_high == 99 and s.latest.flag == "high"
    assert s.points[0].ref_high == 120 and s.points[0].flag == "normal"
    v.update_settings(SettingsPatch(units="metric"))
    assert [p.flag for p in v.lab_series(a.id)[0].points] == ["normal", "high"]


def test_results_keep_precision_without_a_pdf_decimal_hint(family):
    v, a, _ = family
    add(v, a, "2023-01-01", 1.025, "Urine specific gravity", "ratio", ref_low=1.005)
    add(v, a, "2023-01-01", 0.000018, "Example marker", "mg/L", ref_low=0.00001)
    add(v, a, "2023-02-01", 0.000012, "Example marker", "mg/L", ref_low=0.00001)
    ctx = build_context(v, a.id, "Example marker")
    assert "1.025" in ctx.text and "1.005" in ctx.text
    assert "0.000012 mg/L" in ctx.text and "0.00001 mg/L" in ctx.text
    assert "0.000006 mg/L lower" in build(ctx, "Example marker", a, "result")


def test_percent_differences_use_percentage_points(family):
    v, a, _ = family
    add(v, a, "2024-01-01", 6, "Hemoglobin A1c", "%")
    add(v, a, "2025-01-01", 5, "Hemoglobin A1c", "%")
    ctx = build_context(v, a.id, "A1c")
    assert "1 percentage point lower" in build(ctx, "A1c", a, "result")


def test_exact_date_with_same_month_and_uncertain_order(family):
    v, a, _ = family
    add(v, a, "2026-01-01", 21)
    add(v, a, "2026-01-01", 38, dedupe_key="repeat")
    add(v, a, "2026-01-09", 31)
    f = build_context(v, a.id, "Ferritin").facts[0]
    assert f.previous_alias is None and not f.trend_text and "same day" in f.comparison_note


def test_symptom_explanation_does_not_use_unrelated_trends(family):
    from haven.brain.records_section import for_explanation

    v, a, _ = family
    add(v, a, "2026-01-01", 14)
    add(v, a, "2026-01-01", 5.7, "Hemoglobin A1c", "%")
    add(v, a, "2026-01-01", 77, "Flagged", "mg/dL", flag="critical_high")
    ctx = build_context(v, a.id, "I have a headache. Can this be related to ferritin?")
    fact = next(f for f in ctx.facts if f.name == "Ferritin")
    text = for_explanation(ctx, f"Ferritin [{fact.alias}]", "symptom")
    assert "Ferritin" in text and "Flagged" in text and "Hemoglobin A1c" not in text
    assert "Hemoglobin A1c" in ctx.text  # full facts are still available to the verifier


def test_explanation_for_older_choices_does_not_inject_newer_measurements(family):
    from haven.brain.records_section import for_explanation
    from haven.brain.selection import ground_selection

    v, a, _ = family
    first = add(v, a, "2025-04-01", 34)
    add(v, a, "2026-04-01", 103)
    ctx = build_context(v, a.id, "What does this test tell me?")
    text = for_explanation(ctx, ground_selection(ctx, v, a, [first]), "result", selected=True)
    assert "34 ng/mL" in text and "103 ng/mL" not in text


@pytest.mark.parametrize("sentence,number", [
    ("Your latest ferritin is 13 ng/mL, so it is lower.", "13"),  # another test's number
    ("Your latest ferritin is 16 ng/mL.", "16"),  # actually a past value
    ("Your ferritin result was 32 mg/dL.", "32"),  # correct number, wrong unit
    ("Your ferritin is 32 ng/mL, which is in the normal range.", "32"),  # low on report
    ("Your ferritin level is **921 ng/mL**.", "921"),
    ("Your ferritin was 32.001 ng/mL.", "32.001"),
])
async def test_unsupported_personal_result_is_held_before_first_token_and_summary(family, sentence, number):
    from haven.testing import CANNED_CARD

    v, a, _ = family
    add(v, a, "2023-02-03", 16)
    add(v, a, "2025-02-03", 32, ref_low=35, ref_high=180)
    add(v, a, "2025-02-03", 13, "Hemoglobin", "g/dL")
    v.update_settings(SettingsPatch(second_look=False))
    card = CANNED_CARD.model_copy(update={"care_reason": sentence, "care": "today",
                                         "at_home": [sentence], "ask_the_doctor": [sentence]})
    fake = FakeModelClient(answer="## What it could mean\n\n" + sentence + " Talk to your doctor today."
                           + "\n\n```haven-card\n" + card.model_dump_json() + "\n```\n", chunk_size=1)
    c = v.create_conversation(ConversationCreate(member_id=a.id))
    brain = build_brain(v, FakeModelManager(doctor=fake))
    events = [e async for e in brain.answer(c.id, "How are my ferritin and hemoglobin?", member_id=a.id)]
    answer = "".join(e.data.text for e in events if e.event == "token")
    assert sentence not in answer and sentence not in v.get_conversation(c.id).messages[-1].content
    assert "Talk to your doctor today." in answer and "32 ng/mL" in answer
    summary = next(e.data for e in events if e.event == "summary")
    assert summary.care == "today" and sentence not in summary.model_dump_json()
    look = next(e.data for e in events if e.event == "second_look")
    assert look.verdict == "recheck" and number in look.note


async def test_selected_older_numbers_are_the_only_ones_used_in_comparison(family):
    v, a, _ = family
    earlier = [add(v, a, date, value).id for date, value in [("2021-02-02", 15), ("2022-01-01", 23)]]
    add(v, a, "2025-05-05", 42)
    fake = FakeModelClient(answer="## What it could mean\n\nYour ferritin was 15 ng/mL. "
                           "Your ferritin is 42 ng/mL. Your ferritin was 23 ng/mL.")
    chat = build_brain(v, FakeModelManager(doctor=fake))
    c = v.create_conversation(ConversationCreate(member_id=a.id))
    events = [e async for e in chat.answer(c.id, "Compare these two.", member_id=a.id, lab_ids=earlier)]
    answer = "".join(e.data.text for e in events if e.event == "token")
    assert "Your ferritin was 15" in answer and "Your ferritin was 23" in answer
    assert "42 ng/mL" not in answer


async def test_comparator_is_not_turned_into_exact_value(family):
    v, a, _ = family
    r = add(v, a, "2025-05-01", None, value_text="<5")
    fake = FakeModelClient(answer="## What it could mean\n\nYour ferritin is 5 ng/mL. "
                           "Ask your clinician how a result below the test limit is reported.")
    chat = build_brain(v, FakeModelManager(doctor=fake))
    c = v.create_conversation(ConversationCreate(member_id=a.id))
    events = [e async for e in chat.answer(c.id, "What does this mean?", member_id=a.id, lab_ids=[r.id])]
    answer = "".join(e.data.text for e in events if e.event == "token")
    assert "<5 ng/mL" in answer and "Your ferritin is 5" not in answer and "Ask your clinician" in answer


def test_guides_resolve_offline_and_only_use_catalogue_keys(client, family):
    from haven.knowledge import guides, labs

    v, a, _ = family
    add(v, a, "2024-01-01", 43)
    add(v, a, "2024-01-01", 0.03, "Unknown protein", "mg/L")
    series = {s.key: s for s in v.lab_series(a.id)}
    assert series["ferritin"].guide.title == "Understanding iron stores"
    assert series["unknown-protein"].guide is None
    assert len(guides.BY_KEY) == sum(len(keys) for keys, _ in guides._GROUPS)
    assert len(guides.BY_ID) == len(guides._GROUPS)
    for key, guide in guides.BY_KEY.items():
        assert labs.get(key).kind == "lab"
        assert all(labs.get(other).kind == "lab" for other in guide.related)
    for ref_id, guide in guides.BY_ID.items():
        r = client.get("/api/references/" + ref_id)
        assert r.status_code == 200
        ref = r.json()
        assert ref["url"] == guide.url and ref["url"].startswith("https://medlineplus.gov/lab-tests/")
        assert guide.insight in ref["summary_md"] and guide.question in ref["summary_md"]
        assert "Haven" in ref["source"] and ref["updated"] == guides.CHECKED
    assert client.get("/api/references/guide:unsourced").status_code == 404


async def test_reading_guide_cited_before_generation_and_preserved_on_reload(family):
    v, a, _ = family
    rid = add(v, a, "2025-01-09", 37).id
    add(v, a, "2025-01-09", 4.1, "TSH", "mIU/L")
    client = FakeModelClient()
    chat = build_brain(v, FakeModelManager(doctor=client))
    thread = v.create_conversation(ConversationCreate(member_id=a.id))
    events = [e async for e in chat.answer(thread.id, "What matters about this?", member_id=a.id, lab_ids=[rid])]
    ref_id = "guide:ferritin-blood-test"
    first = next(e.data.text for e in events if e.event == "token")
    assert "[[ref:" + ref_id + "]]" in first and "inflammation" in first
    assert "thyroid" not in first.lower()
    assert any(ref_id == source.reference_id for source in v.get_conversation(thread.id).messages[-1].sources)
    assert any("recent infection" in call["messages"][0].content for call in client.calls)
    explain = [e async for e in chat.explain(rid)]
    assert "[[ref:" + ref_id + "]]" in next(e.data.text for e in explain if e.event == "token")


async def test_explain_an_old_result_shows_its_range_and_never_substitutes_a_later_one(family):
    vault, member, _ = family
    old = add(vault, member, "2021-01-02", 20, ref_low=25, ref_high=150)
    add(vault, member, "2026-01-02", 83, ref_low=10, ref_high=220)
    client = FakeModelClient()
    events = [e async for e in build_brain(vault, FakeModelManager(doctor=client)).explain(old.id)]
    first = next(e.data.text for e in events if e.event == "token")
    assert "20 ng/mL" in first and "25 to 150" in first and "83 ng/mL" not in first
    assert "[[ref:guide:ferritin-blood-test]]" in first
    assert any("RESULTS SELECTED" in call["messages"][0].content and
               "83 ng/mL" not in call["messages"][0].content for call in client.calls)


def test_held_reading_cannot_be_presented_as_confirmed_in_explain(app, client):
    vault = app.state.services.vault
    member = vault.create_member(MemberCreate(name="Jordan"))
    hidden = add(vault, member, "2025-04-04", 82, held=True)
    r = client.post("/api/explain", json={"record_id": hidden.id})
    assert r.status_code == 400 and "82" not in r.text


def test_direct_result_question_scopes_the_explanation_to_relevant_facts(family):
    from haven.brain.records_section import for_explanation
    v, a, _ = family
    add(v, a, "2024-04-01", 42)
    add(v, a, "2024-04-01", 5.5, "Hemoglobin A1c", "%")
    ctx = build_context(v, a.id, "What about my ferritin?")
    section = build(ctx, "What about my ferritin?", a, "result")
    evidence = for_explanation(ctx, section, "result")
    assert "42 ng/mL" in evidence and "5.5%" not in evidence
    assert "5.5%" in ctx.text  # original context retained for checks

def test_offline_lab_library_is_complete_and_independent_of_the_vault(client, family):
    from haven.knowledge import guides, labs

    v, a, _ = family
    original = client.get("/api/lab-library")
    assert original.status_code == 200
    rows = original.json()
    assert len(rows) == len({r["key"] for r in rows}) == sum(d.kind == "lab" for d in labs.LABS)
    assert all(r["what"] and set(r) == {"key", "title", "what", "codes", "aliases", "guide"} for r in rows)
    topics = {r["key"]: r for r in rows}
    assert "4548-4" in topics["hba1c"]["codes"]
    assert "blood sugar" in topics["hba1c"]["aliases"]
    assert {key for key, row in topics.items() if row["guide"]} == set(guides.BY_KEY)
    add(v, a, "2024-01-01", 8)
    assert client.get("/api/lab-library").json() == rows
    assert topics["ferritin"]["guide"] == v.lab_series(a.id)[0].guide.model_dump()

@pytest.mark.parametrize("bad", [
    "His HbA1c (5.7%) is also at the very top of the normal range.",
    "Ben’s A1c is 5.3%, in range.",
    "Ada's latest hemoglobin A1c was 5.7%.",
])
async def test_family_guard_checks_person_and_range_before_stream(family, bad):
    v, a, b = family
    add(v, a, "2025-01-01", 5.3, "Hemoglobin A1c", "%", ref_high=5.6)
    add(v, b, "2026-01-01", 5.7, "Hemoglobin A1c", "%", ref_high=5.6)
    good = "Ada's latest HbA1c was 5.3%. Ben's A1c (5.7%) is above the report range."
    client = FakeModelClient(answer="## What it could mean\n\n" + bad + " " + good, chunk_size=1)
    c = v.create_conversation(ConversationCreate(member_id=None))
    chat = build_brain(v, FakeModelManager(doctor=client))
    events = [e async for e in chat.answer(c.id, "Compare A1c for the family.", member_id=None)]
    answer = "".join(e.data.text for e in events if e.event == "token")
    assert bad not in answer and bad not in v.get_conversation(c.id).messages[-1].content
    assert good in answer and any(e.event == "second_look" and e.data.verdict == "recheck" for e in events)

async def test_care_timing_and_fixed_source_for_current_persistent_swelling(family, client):
    from haven.testing import CANNED_CARD

    v, a, _ = family
    card = CANNED_CARD.model_copy(update={"care_reason": "Wait until your next annual checkup.", "care": "routine"})
    fake = FakeModelClient(answer="## What it could mean\n\nAsk about possible causes."
                           + "\n\n```haven-card\n" + card.model_dump_json() + "\n```\n", chunk_size=1)
    c = v.create_conversation(ConversationCreate(member_id=a.id))
    brain = build_brain(v, FakeModelManager(doctor=fake))
    events = [e async for e in brain.answer(c.id, "Both my feet have been swollen for days.", member_id=a.id)]
    first = next(e.data.text for e in events if e.event == "token")
    assert "[[ref:care:leg-swelling]]" in first
    summary = next(e.data for e in events if e.event == "summary")
    assert summary.care == "this_week" and "annual" not in summary.care_reason
    ref = client.get("/api/references/care:leg-swelling")
    assert ref.json()["url"] == "https://www.nhs.uk/conditions/oedema/"

async def test_small_model_does_not_publish_a_draft_or_guess_a_card(family):
    from haven.brain.stream import DRAFT_NOTICE

    v, a, _ = family
    add(v, a, "2025-02-01", 34)
    fake = FakeModelClient(model_id="medgemma-2-e4b-q4_k_m", chunk_size=1, answer=(
        "## What it could mean\n\nThe user is asking about two tests.\n"
        "Drafting the answer: hidden material.\n"
        '```haven-card\n{"care": "routine", "care_reason": "untrusted draft"}\n```\n'))
    c = v.create_conversation(ConversationCreate(member_id=a.id))
    brain = build_brain(v, FakeModelManager(doctor=fake))
    events = [e async for e in brain.answer(c.id, "How is my ferritin?", member_id=a.id)]
    generated = [call for call in fake.calls if call["method"] == "stream"]
    assert generated and all(not call["thinking"] for call in generated)
    answer = "".join(e.data.text for e in events if e.event == "token")
    assert "34 ng/mL" in answer and DRAFT_NOTICE in answer
    assert "asking" not in answer and "hidden material" not in answer
    assert not any(e.event == "summary" for e in events)
    saved = v.get_conversation(c.id).messages[-1].model_dump_json()
    assert "hidden material" not in saved and "untrusted draft" not in saved


@pytest.mark.parametrize("raw", ["## What it could mean\n\n", "## What your records show\nMade up.\n", ""])
async def test_ungrounded_card_without_explanation_is_discarded(family, raw):
    from haven.brain.stream import DRAFT_NOTICE

    v, ada, _ = family
    add(v, ada, "2025-02-01", 34)
    fake = FakeModelClient(chunk_size=1, answer=(
        raw + '```haven-card\n{"care": "routine", "care_reason": "unverified care"}\n```\n'))
    chat = v.create_conversation(ConversationCreate(member_id=ada.id))
    brain = build_brain(v, FakeModelManager(doctor=fake))
    events = [e async for e in brain.answer(chat.id, "How is my ferritin?", member_id=ada.id)]
    answer = "".join(e.data.text for e in events if e.event == "token")
    assert "34 ng/mL" in answer and DRAFT_NOTICE in answer
    assert not any(e.event == "summary" for e in events)
    assert "unverified care" not in v.get_conversation(chat.id).messages[-1].model_dump_json()


async def test_selected_dates_exclude_current_treatments_and_old_turns_from_model(family):
    v, a, _ = family
    old = add(v, a, "2023-01-01", 21)
    add(v, a, "2026-01-01", 87)
    v.upsert_record(RecordIn(member_id=a.id, kind="medication", source="fhir", title="Ferrous sulfate",
                             status="active", occurred_at="2026-03-14"))
    v.upsert_record(RecordIn(member_id=a.id, kind="condition", source="fhir", title="New example diagnosis",
                             status="active", occurred_at="2026-02-02"))
    client = FakeModelClient()
    chat = build_brain(v, FakeModelManager(doctor=client))
    thread = v.create_conversation(ConversationCreate(member_id=a.id))
    _ = [e async for e in chat.answer(thread.id, "What about my ferrous sulfate?", member_id=a.id)]
    client.calls.clear()
    _ = [e async for e in chat.answer(thread.id, "What does this measure?", member_id=a.id, lab_ids=[old.id])]
    for call in client.calls:
        visible = "\n".join(m.content for m in call["messages"])
        assert "ferrous sulfate" not in visible.lower() and "New example diagnosis" not in visible
        assert "87 ng/mL" not in visible
    main = [c for c in client.calls if c["method"] == "stream"]
    assert main
    for call in main:
        assert not call["tools"]
        prompt = "\n".join(m.content for m in call["messages"])
        assert "21 ng/mL" in prompt and "inflammation" in prompt
        assert "87 ng/mL" not in prompt and "ferrous sulfate" not in prompt.lower()
        assert "New example diagnosis" not in prompt


@pytest.mark.parametrize("revision", ["corrected", "unknown", "amended"])
def test_check_the_source_before_comparing_revised_reports(family, revision):
    from haven.brain.selection import ground_selection

    v, a, _ = family
    first = add(v, a, "2024-01-01", 10)
    last = add(v, a, "2025-01-01", 20, detail={"fhir_status": revision})
    ctx = build_context(v, a.id, "Ferritin")
    f = ctx.facts[0]
    assert f.trend_text is None and revision in f.line
    assert revision in build(ctx, "Ferritin", a, "result")
    selected = ground_selection(ctx, v, a, [first, last])
    assert revision in selected and "second reading is" not in selected
