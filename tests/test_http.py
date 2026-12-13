import httpx
import pytest

from esf import http


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch, tmp_path):
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    http.configure({"api.example.org": {"min_interval_s": 0, "daily_budget": 2}},
                   tmp_path / "ledger")
    yield
    http.configure(None, None)


def test_quota_message_raises_without_retry():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(403, text='{"statusCode":403,"message":"Out of call volume quota. '
                                        'Quota will be replenished in 10:00:00."}')

    with pytest.raises(http.QuotaExceeded):
        http.get("https://other.example.org/x", http=_client(handler))
    assert len(calls) == 1


def test_429_is_retried_then_succeeds():
    responses = iter([httpx.Response(429, headers={"Retry-After": "1"}, text="slow down"),
                      httpx.Response(200, json={"ok": True})])
    resp = http.get("https://other.example.org/x", http=_client(lambda r: next(responses)))
    assert resp.json() == {"ok": True}


def test_daily_budget_stops_before_calling():
    client = _client(lambda r: httpx.Response(200, json={}))
    http.get("https://api.example.org/a", http=client)
    http.get("https://api.example.org/b", http=client)
    assert http.calls_today("api.example.org") == 2
    with pytest.raises(http.QuotaExceeded):
        http.get("https://api.example.org/c", http=client)


def test_cached_calls_do_not_touch_network(tmp_path):
    client = _client(lambda r: httpx.Response(200, json={"n": 1}))
    a, cached_a = http.get_json_cached("https://api.example.org/q", tmp_path, params={"x": 1},
                                       http=client)
    b, cached_b = http.get_json_cached("https://api.example.org/q", tmp_path, params={"x": 1},
                                       http=client)
    assert (cached_a, cached_b) == (False, True) and a == b
    assert http.calls_today("api.example.org") == 1
