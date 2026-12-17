from django.test import RequestFactory, override_settings

from services import memory, ratelimit
from services.net import client_ip_from_request, client_ip_from_scope


def test_rate_limit_fixed_window():
    rule = ratelimit.RateLimit.parse("2/60")
    assert (rule.limit, rule.window) == (2, 60)
    results = [ratelimit.hit("t", "1.2.3.4", rule) for _ in range(3)]
    assert [r.allowed for r in results] == [True, True, False]
    assert 0 < results[-1].retry_after <= 60
    assert ratelimit.hit("t", "5.6.7.8", rule).allowed


def test_memory_keeps_only_recent_turns():
    session = "abcdefgh1234"
    with override_settings(CHAT_HISTORY_TURNS=2):
        for i in range(4):
            memory.append_turn(1, session, f"q{i}", f"a{i}")
        history = memory.load_history(1, session)
    assert [m["content"] for m in history] == ["q2", "a2", "q3", "a3"]
    assert memory.load_history(2, session) == []
    memory.clear_history(1, session)
    assert memory.load_history(1, session) == []
    assert not memory.is_valid_session_id("short")
    assert not memory.is_valid_session_id("bad id with spaces")


def test_client_ip_only_trusts_proxy_headers_when_configured():
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="203.0.113.7, 10.0.0.2")
    assert client_ip_from_request(request) == "10.0.0.1"
    with override_settings(TRUST_PROXY_HEADERS=True):
        assert client_ip_from_request(request) == "203.0.113.7"
        scope = {"client": ("10.0.0.1", 1234), "headers": [(b"x-forwarded-for", b"198.51.100.9")]}
        assert client_ip_from_scope(scope) == "198.51.100.9"
