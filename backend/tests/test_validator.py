"""Phase 5 validator tests — citation safety, URL stripping, sentence cap."""

from app.rag.retriever import Retrieved
from app.rag.validator import count_sentences, strip_urls, truncate_sentences, validate

ALLOWED = "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth"


def _retrieved() -> Retrieved:
    return Retrieved(
        chunks=[
            {
                "id": "flexi_cap::overview::0",
                "text": "Expense ratio 0.74%",
                "scheme_id": "flexi_cap",
                "scheme_name": "HDFC Flexi Cap Fund - Direct Plan Growth",
                "section": "Overview",
                "source_url": ALLOWED,
                "page_title": "HDFC Flexi Cap Direct Plan Growth",
                "fetched_at": "2026-12-01T10:00:00+05:30",
                "chunk_index": 0,
                "distance": 0.15,
            }
        ],
        top_distance=0.15,
        scheme_filter="flexi_cap",
    )


def test_strip_urls_removes_links_and_double_spaces():
    assert strip_urls("See https://groww.in/x  for details.") == "See for details."


def test_count_and_truncate_sentences():
    text = "One. Two. Three. Four."
    assert count_sentences(text) == 4
    assert truncate_sentences(text) == "One. Two. Three."


def test_decimal_points_do_not_split_sentences():
    assert count_sentences("The expense ratio is 0.74% for this plan.") == 1


def test_validate_replaces_non_allowlisted_citation():
    result = {
        "intent": "factual",
        "answer": "The expense ratio is 0.74%.",
        "citation_url": "https://example.com/made-up",
        "citation_label": "Made up",
        "answered_from_sources": True,
    }
    out = validate(result, _retrieved())
    assert out["citation_url"] == ALLOWED
    assert out["citation_label"] == "HDFC Flexi Cap Fund - Direct Plan Growth — Overview"


def test_validate_strips_urls_and_truncates():
    result = {
        "intent": "factual",
        "answer": "One. Two. Three. Four. https://groww.in/x",
        "citation_url": ALLOWED,
        "citation_label": "Label",
        "answered_from_sources": True,
    }
    out = validate(result, _retrieved())
    assert "https://" not in out["answer"]
    assert count_sentences(out["answer"]) <= 3


def test_validate_empty_answer_becomes_not_in_sources():
    result = {
        "intent": "factual",
        "answer": "   ",
        "citation_url": ALLOWED,
        "citation_label": "Label",
        "answered_from_sources": True,
    }
    out = validate(result, _retrieved())
    assert out["intent"] == "not_in_sources"
    assert out["answered_from_sources"] is False


def test_validate_keeps_valid_result():
    result = {
        "intent": "factual",
        "answer": "The expense ratio is 0.74%.",
        "citation_url": ALLOWED,
        "citation_label": "HDFC Flexi Cap Fund — Overview",
        "answered_from_sources": True,
    }
    assert validate(result, _retrieved()) == result


def _retrieved_text(text: str, section: str = "Overview") -> Retrieved:
    retrieved = _retrieved()
    retrieved.chunks[0]["text"] = text
    retrieved.chunks[0]["section"] = section
    return retrieved


def _factual(answer: str, answered: bool = True) -> dict:
    return {
        "intent": "factual",
        "answer": answer,
        "citation_url": ALLOWED,
        "citation_label": "HDFC Flexi Cap Fund — Overview",
        "answered_from_sources": answered,
    }


def test_advice_language_is_replaced_with_the_fixed_template():
    out = validate(_factual("You should buy this fund now."), _retrieved())
    assert out["intent"] == "advice"
    assert out["answer"].startswith("I can only share facts")
    assert out["citation_url"] == ALLOWED
    assert out["answered_from_sources"] is False


def test_model_declared_advice_uses_the_fixed_template():
    result = _factual("I cannot advise on purchases.")
    result["intent"] = "advice"
    out = validate(result, _retrieved())
    assert out["answer"].startswith("I can only share facts")
    assert out["intent"] == "advice"


def test_ungrounded_number_becomes_not_in_sources():
    out = validate(_factual("The expense ratio is 0.99%."), _retrieved())
    assert out["intent"] == "not_in_sources"
    assert "0.99" not in out["answer"]


def test_grounded_numbers_with_commas_and_currency_pass():
    retrieved = _retrieved_text("AUM ₹9,33,671.14Cr Min. for SIP ₹100")
    out = validate(
        _factual("The AUM is 9,33,671.14 crore and the minimum SIP is 100."),
        retrieved,
    )
    assert out["intent"] == "factual"


def test_percentage_with_a_space_in_context_still_matches():
    out = validate(_factual("The expense ratio is 0.74%."), _retrieved_text("Expense ratio 0.74 %"))
    assert out["intent"] == "factual"


def test_leading_zero_normalisation():
    retrieved = _retrieved_text("Exit load of 1% if redeemed within 1 year")
    out = validate(_factual("It applies for 01 year."), retrieved)
    assert out["intent"] == "factual"


def test_a_different_decimal_is_not_grounded():
    out = validate(_factual("The expense ratio is 0.7%."), _retrieved())
    assert out["intent"] == "not_in_sources"


def test_answer_pii_is_blocked_without_a_link():
    out = validate(_factual("Email me at varun@example.com for details."), _retrieved())
    assert out["intent"] == "out_of_scope"
    assert out["citation_url"] is None
    assert "varun@example.com" not in out["answer"]


def test_unanswered_factual_answer_becomes_not_in_sources():
    out = validate(_factual("The expense ratio is 0.74%.", answered=False), _retrieved())
    assert out["intent"] == "not_in_sources"
    assert out["answered_from_sources"] is False


def test_shouldnt_is_detected_as_advice():
    out = validate(_factual("You shouldn't sell now."), _retrieved())
    assert out["intent"] == "advice"


def test_model_declared_not_in_sources_is_normalised():
    result = _factual("The expense ratio is 0.74%.")
    result["intent"] = "not_in_sources"
    out = validate(result, _retrieved())
    assert out["intent"] == "not_in_sources"
    assert out["answer"] == "That detail isn't available on the official pages I cover."
    assert out["answered_from_sources"] is False
