"""WebSocket consumer tests. The LLM is replaced by a fake streaming chat model."""

from collections.abc import Iterator

import pytest
from channels.testing import WebsocketCommunicator
from django.test import override_settings
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from config.asgi import application
from services.prompts import NOT_FOUND_MESSAGE

pytestmark = pytest.mark.django_db(transaction=True)

SESSION = "test-session-0001"


class RecordingFakeModel(GenericFakeChatModel):
    """Fake model that remembers the prompts it received."""

    calls: list = []

    def _stream(self, messages, *args, **kwargs):
        self.calls.append(messages)
        return super()._stream(messages, *args, **kwargs)


@pytest.fixture
def fake_llm(monkeypatch) -> Iterator[RecordingFakeModel]:
    answers = iter(
        [
            AIMessage(content="Employees get 25 vacation days per year [1]."),
            AIMessage(content="Requests go through the HR portal [1]."),
        ]
    )
    model = RecordingFakeModel(messages=answers, calls=[])
    monkeypatch.setattr("apps.chat.services.get_chat_model", lambda: model)
    yield model


async def connect(public_key: str, headers: list | None = None) -> WebsocketCommunicator:
    communicator = WebsocketCommunicator(application, f"/ws/chat/{public_key}/", headers=headers or [])
    return communicator


async def ask(communicator: WebsocketCommunicator, question: str) -> list[dict]:
    await communicator.send_json_to({"type": "question", "message": question, "session_id": SESSION})
    events = []
    while True:
        event = await communicator.receive_json_from(timeout=5)
        events.append(event)
        if event["type"] in {"end", "error"}:
            return events


async def test_streams_tokens_and_cited_sources(handbook_kb, fake_llm):
    communicator = await connect(handbook_kb.public_key)
    connected, _ = await communicator.connect()
    assert connected
    ready = await communicator.receive_json_from()
    assert ready == {"type": "ready", "kb": {"name": handbook_kb.name, "description": handbook_kb.description}}

    events = await ask(communicator, "How many vacation days do I get?")
    kinds = [e["type"] for e in events]
    assert kinds[0] == "start"
    assert kinds.count("token") > 1, "answer should arrive token by token"
    assert kinds[-2:] == ["sources", "end"]
    assert len({e["id"] for e in events}) == 1

    streamed = "".join(e["text"] for e in events if e["type"] == "token")
    assert streamed == events[-1]["answer"] == "Employees get 25 vacation days per year [1]."

    sources = events[-2]["sources"]
    assert [s["number"] for s in sources] == [1]
    assert sources[0]["doc_name"] == "Vacation policy"
    assert "25 days" in sources[0]["snippet"]
    assert sources[0]["url"].startswith(f"/source/{handbook_kb.public_key}/")

    prompt = fake_llm.calls[0][-1].content
    assert "[1] Source: Vacation policy" in prompt
    await communicator.disconnect()


async def test_follow_up_questions_include_conversation_memory(handbook_kb, fake_llm):
    communicator = await connect(handbook_kb.public_key)
    await communicator.connect()
    await communicator.receive_json_from()
    await ask(communicator, "How many vacation days do I get?")
    await ask(communicator, "How do I request them?")

    second_prompt = fake_llm.calls[1]
    contents = [m.content for m in second_prompt]
    assert "How many vacation days do I get?" in contents
    assert "Employees get 25 vacation days per year [1]." in contents

    await communicator.send_json_to({"type": "reset", "session_id": SESSION})
    assert (await communicator.receive_json_from())["type"] == "reset"
    await communicator.disconnect()


async def test_answers_not_found_without_calling_the_llm(kb, fake_llm):
    communicator = await connect(kb.public_key)
    await communicator.connect()
    await communicator.receive_json_from()
    events = await ask(communicator, "What is the capital of France?")
    assert events[-1]["answer"] == NOT_FOUND_MESSAGE
    assert events[-2] == {"type": "sources", "sources": [], "id": events[-1]["id"]}
    assert fake_llm.calls == []
    await communicator.disconnect()


async def test_unknown_public_key_is_rejected(db):
    communicator = await connect("does-not-exist")
    connected, code = await communicator.connect()
    assert not connected
    assert code == 4404


async def test_widget_origin_allowlist(handbook_kb):
    headers = [(b"origin", b"https://evil.example"), (b"host", b"testserver")]
    open_kb = await connect(handbook_kb.public_key, headers)
    connected, _ = await open_kb.connect()
    assert connected, "an empty allowlist lets the widget run on any site"
    await open_kb.disconnect()

    handbook_kb.allowed_origins = "https://customer.example"
    await handbook_kb.asave()
    blocked = await connect(handbook_kb.public_key, headers)
    connected, code = await blocked.connect()
    assert not connected and code == 4403

    allowed = await connect(
        handbook_kb.public_key, [(b"origin", b"https://customer.example"), (b"host", b"testserver")]
    )
    connected, _ = await allowed.connect()
    assert connected
    await allowed.disconnect()

    own_site = await connect(handbook_kb.public_key, [(b"origin", b"http://testserver"), (b"host", b"testserver")])
    connected, _ = await own_site.connect()
    assert connected
    await own_site.disconnect()


async def test_validation_errors(handbook_kb):
    communicator = await connect(handbook_kb.public_key)
    await communicator.connect()
    await communicator.receive_json_from()

    await communicator.send_json_to({"type": "question", "message": "   "})
    assert (await communicator.receive_json_from())["code"] == "bad_request"
    await communicator.send_json_to({"type": "question", "message": "x" * 5000})
    assert (await communicator.receive_json_from())["code"] == "too_long"
    await communicator.send_json_to({"type": "nope"})
    assert (await communicator.receive_json_from())["code"] == "bad_request"
    await communicator.send_json_to({"type": "ping"})
    assert (await communicator.receive_json_from())["type"] == "pong"
    await communicator.disconnect()


@override_settings(CHAT_RATE_LIMIT="1/60")
async def test_rate_limit_per_ip(handbook_kb, fake_llm):
    communicator = await connect(handbook_kb.public_key)
    await communicator.connect()
    await communicator.receive_json_from()
    first = await ask(communicator, "How many vacation days do I get?")
    assert first[-1]["type"] == "end"
    second = await ask(communicator, "How do I request them?")
    assert second[-1]["type"] == "error"
    assert second[-1]["code"] == "rate_limited"
    assert second[-1]["retry_after"] > 0
    await communicator.disconnect()


async def test_model_failures_are_reported(handbook_kb, monkeypatch):
    class Broken(GenericFakeChatModel):
        def _stream(self, *args, **kwargs):
            raise RuntimeError("quota exceeded")

    monkeypatch.setattr("apps.chat.services.get_chat_model", lambda: Broken(messages=iter([])))
    communicator = await connect(handbook_kb.public_key)
    await communicator.connect()
    await communicator.receive_json_from()
    events = await ask(communicator, "How many vacation days do I get?")
    assert events[-1]["type"] == "error"
    assert events[-1]["code"] == "model_error"
    assert "quota" not in events[-1]["message"]
    await communicator.disconnect()
