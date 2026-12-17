from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from services.citations import build_source_cards, extract_citations, make_snippet
from services.offline_llm import OfflineExtractiveChatModel, extractive_answer, parse_prompt
from services.prompts import NOT_FOUND_MESSAGE, ContextPassage, build_messages, format_context
from services.retrieval import RetrievedChunk


def chunk(number, **kwargs):
    defaults = {
        "text": "Some passage text " * 30,
        "doc_name": f"Doc {number}",
        "document_id": number,
        "page": None,
        "url": None,
        "chunk_id": f"{number}-0",
        "score": 0.5,
    }
    defaults.update(kwargs)
    return RetrievedChunk(number=number, **defaults)


def test_extract_citations_formats_and_order():
    answer = "Refunds take 5 days [2]. Plans renew yearly [1][2]. See [3, 4] and [1-2]."
    assert extract_citations(answer) == [2, 1, 3, 4]


def test_extract_citations_ignores_out_of_range_and_zero():
    assert extract_citations("Fact [0]. Other [7]. Real [1].", max_number=3) == [1]
    assert extract_citations("No citations here.") == []


def test_build_source_cards_only_for_cited_passages():
    chunks = [chunk(1, page=3), chunk(2, url="https://example.com/faq"), chunk(3)]
    cards = build_source_cards(
        chunks, "Answer from the FAQ [2] and the PDF [1].", link_for=lambda c: f"/source/{c.number}"
    )

    assert [c["number"] for c in cards] == [2, 1]
    faq, pdf = cards
    assert faq["url"] == "https://example.com/faq"
    assert faq["location"] == "https://example.com/faq"
    assert pdf["location"] == "Page 3"
    assert pdf["url"] == "/source/1"
    assert pdf["doc_name"] == "Doc 1"
    assert len(pdf["snippet"]) <= 241


def test_not_found_answer_has_no_sources():
    assert build_source_cards([chunk(1)], NOT_FOUND_MESSAGE) == []


def test_make_snippet_cuts_on_word_boundary():
    snippet = make_snippet("word " * 100, limit=50)
    assert snippet.endswith("\u2026")
    assert len(snippet) <= 51
    assert make_snippet("short\n\ntext") == "short text"


def test_prompt_numbers_passages_and_includes_history():
    passages = [ContextPassage(1, "Guide (Page 2)", "Alpha text"), ContextPassage(2, "FAQ", "Beta text")]
    history = [{"role": "user", "content": "Earlier question"}, {"role": "assistant", "content": "Earlier answer"}]
    messages = build_messages("What is alpha?", passages, history)

    assert isinstance(messages[0], SystemMessage)
    assert "cite" in messages[0].content.lower() and NOT_FOUND_MESSAGE in messages[0].content
    assert isinstance(messages[1], HumanMessage) and isinstance(messages[2], AIMessage)
    final = messages[-1].content
    assert "[1] Source: Guide (Page 2)\nAlpha text" in final
    assert final.endswith("Question: What is alpha?")
    assert format_context(passages).startswith("<context>")


def test_offline_model_answers_with_citations_or_admits_not_knowing():
    passages = [
        ContextPassage(1, "Policy", "Employees get 25 vacation days per year. Requests go through the HR portal."),
        ContextPassage(2, "Other", "The cafeteria opens at noon."),
    ]
    prompt = build_messages("How many vacation days per year?", passages)[-1].content
    question, parsed = parse_prompt(prompt)
    assert question == "How many vacation days per year?"
    assert set(parsed) == {1, 2}

    answer = extractive_answer(question, parsed)
    assert "25 vacation days" in answer and "[1]" in answer
    assert extractive_answer("Who won the football match?", parsed) == NOT_FOUND_MESSAGE

    reply = OfflineExtractiveChatModel(stream_delay=0).invoke(build_messages(question, passages))
    assert "[1]" in reply.content
