"""Owner 2026-12-14: the Message Batches side of the feed AI adapter. The article request is
the same body as a direct call (no refusal fallback, no stream); results are read from the
JSONL file once the batch has ended. httpx.MockTransport answers; nothing leaves the test."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from bagmitra_api.core.settings import Settings
from bagmitra_api.feed.ai import (
    AiBadAnswerError,
    AiCutOffError,
    AiRefusedError,
    AiUnavailableError,
    AnthropicFeedAi,
    BatchArticleWriter,
    BatchResult,
    article_from_message,
)
from tests.test_feed_article import payload

BASE = "https://api.anthropic.com/v1/messages/batches"


def ai(handler: Any) -> AnthropicFeedAi:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return AnthropicFeedAi(http, Settings(environment="test", feed_ai_api_key="sk-test-not-real"))


def message(text: str, stop: str = "end_turn") -> dict[str, Any]:
    return {"content": [{"type": "thinking"}, {"type": "text", "text": text}], "stop_reason": stop}


def test_the_real_adapter_can_batch() -> None:
    assert isinstance(ai(lambda _: httpx.Response(200)), BatchArticleWriter)


async def test_a_batch_carries_the_direct_article_request_without_fallback() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "msgbatch_01", "processing_status": "in_progress"})

    writer = ai(handler)
    params = writer.article_request("page text", source_url="https://news.example/a1")
    assert params["model"] == "claude-sonnet-5-5"
    assert params["max_tokens"] == 16000
    assert params["output_config"]["format"]["type"] == "json_schema"
    content = params["messages"][0]["content"]
    assert "<source_url>https://news.example/a1</source_url>" in content
    assert "page text" in content
    assert await writer.submit_batch([("abc", params)]) == "msgbatch_01"
    (request,) = seen
    assert (request.method, str(request.url)) == ("POST", BASE)
    assert request.headers["x-api-key"] == "sk-test-not-real"
    assert "anthropic-beta" not in request.headers
    body = json.loads(request.content)
    assert body == {"requests": [{"custom_id": "abc", "params": params}]}
    assert "fallbacks" not in params
    assert "stream" not in params


async def test_a_direct_article_call_sends_the_same_body_with_the_fallback() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json=message(json.dumps(payload())))

    writer = ai(handler)
    await writer.write_article("page text", source_url="https://news.example/a1")
    expected = writer.article_request("page text", source_url="https://news.example/a1")
    assert seen == [{**expected, "fallbacks": "default"}]


async def test_results_are_none_while_the_batch_is_processing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == f"{BASE}/msgbatch_01"
        return httpx.Response(200, json={"processing_status": "in_progress"})

    assert await ai(handler).batch_results("msgbatch_01") is None


async def test_results_of_an_ended_batch_are_read_by_custom_id() -> None:
    lines = [
        {"custom_id": "a", "result": {"type": "succeeded", "message": message("{}")}},
        {"custom_id": "b", "result": {"type": "errored", "error": {"type": "overloaded_error"}}},
        {"custom_id": "c", "result": {"type": "expired"}},
        {"custom_id": "d"},
        "not an object",
    ]
    results_url = f"{BASE}/msgbatch_01/results"

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == results_url:
            text = "\n".join(json.dumps(line) for line in lines) + "\n\n"
            return httpx.Response(200, text=text)
        return httpx.Response(200, json={"processing_status": "ended", "results_url": results_url})

    found = await ai(handler).batch_results("msgbatch_01")
    assert found == {
        "a": BatchResult("succeeded", message("{}")),
        "b": BatchResult("errored", None, '{"type": "overloaded_error"}'),
        "c": BatchResult("expired"),
    }


@pytest.mark.parametrize(
    ("response", "match"),
    [
        (
            httpx.Response(400, json={"error": {"message": "Your credit balance is too low"}}),
            "HTTP 400: Your credit balance is too low",
        ),
        (httpx.Response(200, json={"no": "id"}), "unreadable batch answer"),
        (httpx.Response(200, text="not json"), "unreadable batch answer"),
    ],
)
async def test_a_failed_submission_is_unavailable(response: httpx.Response, match: str) -> None:
    with pytest.raises(AiUnavailableError, match=match):
        await ai(lambda _: response).submit_batch([("a", {})])


@pytest.mark.parametrize(
    "handler",
    [
        lambda _: httpx.Response(404, json={"error": {"message": "not found"}}),
        lambda _: httpx.Response(200, text="not json"),
        lambda r: (
            httpx.Response(200, text="{broken")
            if r.url.path.endswith("/results")
            else httpx.Response(200, json={"processing_status": "ended"})
        ),
    ],
)
async def test_unreadable_results_are_unavailable(handler: Any) -> None:
    with pytest.raises(AiUnavailableError):
        await ai(handler).batch_results("msgbatch_01")


async def test_a_network_error_is_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(AiUnavailableError, match="ConnectError"):
        await ai(handler).submit_batch([("a", {})])


def test_a_batch_message_is_read_like_a_direct_answer() -> None:
    assert article_from_message(message(json.dumps(payload()))).relevant is True
    with pytest.raises(AiRefusedError):
        article_from_message(message("", stop="refusal"))
    with pytest.raises(AiCutOffError):
        article_from_message(message("{", stop="max_tokens"))
    with pytest.raises(AiBadAnswerError, match="article JSON"):
        article_from_message({"content": "nope", "stop_reason": "end_turn"})
