from inat.orgs import OrgCache
from inat.understanding import (
    CLASSIFY_SYSTEM,
    METADATA_SYSTEM,
    SUMMARY_SYSTEM,
    with_business_context,
)
from tests.helpers import classify_as, pending_review_document, stored_document

BUSINESS_CONTEXT = '"ACME" in our documents always means ACME Ltd.'
BUSINESS_NAME = "Example Business PLC"


def _composed(base: str) -> str:
    return with_business_context(base, BUSINESS_NAME, BUSINESS_CONTEXT)


def test_empty_case_leaves_prompt_untouched() -> None:
    assert with_business_context("Base prompt.", "", "") == "Base prompt."


async def test_business_context_injected_into_every_llm_call(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")
    await container.settings.update("org-cdt", "+251911111111", BUSINESS_CONTEXT)
    await OrgCache(container.mongo).record("org-cdt", BUSINESS_NAME)

    resp = await pending_review_document(client, container)

    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"

    systems = [system for system, _ in container.llm.extract_calls]
    assert systems == [
        _composed(CLASSIFY_SYSTEM),
        _composed(METADATA_SYSTEM),
    ]
    summary_systems = [system for system, _ in container.llm.calls]
    assert summary_systems == [_composed(SUMMARY_SYSTEM)]


async def test_no_context_means_untouched_prompts(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")

    resp = await pending_review_document(client, container)

    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"

    systems = [system for system, _ in container.llm.extract_calls]
    assert systems == [CLASSIFY_SYSTEM, METADATA_SYSTEM]
    assert [system for system, _ in container.llm.calls] == [SUMMARY_SYSTEM]


async def test_context_updated_mid_flight_takes_effect_next_run(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")
    assert (await pending_review_document(client, container)).status_code == 202

    await container.settings.update("org-cdt", "+251911111111", BUSINESS_CONTEXT)
    await OrgCache(container.mongo).record("org-cdt", BUSINESS_NAME)

    resp = await pending_review_document(client, container)
    assert resp.status_code == 202
    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"

    assert _composed(CLASSIFY_SYSTEM) in [
        system for system, _ in container.llm.extract_calls
    ]
