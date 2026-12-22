"""Owner 2026-12-22: the news AI stays within FEED_AI_NEWS_MONTHLY_BUDGET_USD. Every answer's
billed tokens (the API's `usage`) are priced and saved; the article step sends only as many
articles as still fit in the month. httpx.MockTransport and fakes answer; nothing leaves the
test."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bagmitra_api.core.settings import Settings
from bagmitra_api.feed import news_job
from bagmitra_api.feed.ai import AnthropicFeedAi, BatchResult, Usage, messages_text, usage_from
from bagmitra_api.feed.models import FeedAiSpend
from bagmitra_api.feed.news_articles import write_news_articles
from bagmitra_api.feed.spend import article_cost, articles_allowed, month_spend, save_spend
from tests.test_feed_article import payload
from tests.test_feed_news import HOST, adapter, news_source
from tests.test_feed_news_articles import NOW, headline, pages, settings, sound
from tests.test_feed_news_batch import BatchWriter, message


def article(usd: float, *, batch: bool = True) -> Usage:
    """An article answer that cost `usd` (Sonnet output tokens at the batch price)."""
    tokens = round(usd * 1_000_000 / (10.0 * (0.5 if batch else 1.0)))
    return Usage("article", "claude-sonnet-5-5", 0, tokens, batch=batch)


def other(usd: float) -> Usage:
    """A non-article answer that cost `usd` (Haiku input tokens)."""
    return Usage("small", "claude-haiku-5-5", round(usd * 10_000_000), 0)


async def spend(session: AsyncSession, *usages: Usage, at: Any = NOW) -> None:
    await save_spend(session, list(usages), at)


# --- prices -------------------------------------------------------------------------------------


def test_cost_is_list_price_and_half_in_a_batch() -> None:
    sonnet = Usage("article", "claude-sonnet-5-5", 1_000_000, 100_000)
    assert sonnet.usd == pytest.approx(3.0)  # $2 in + $1 out
    assert Usage("article", "claude-sonnet-5-5", 1_000_000, 100_000, batch=True).usd == (
        pytest.approx(1.5)
    )
    assert Usage("small", "claude-haiku-5-5", 1_000_000, 1_000_000).usd == pytest.approx(0.6)
    # Cache writes cost 1.25x, cache reads 0.1x the input price.
    cached = Usage("small", "claude-sonnet-5-5", 0, 0, cache_write_tokens=1_000_000)
    assert cached.usd == pytest.approx(2.5)
    read = Usage("small", "claude-sonnet-5-5", 0, 0, cache_read_tokens=1_000_000)
    assert read.usd == pytest.approx(0.2)


def test_an_unlisted_model_is_never_priced_below_its_real_price() -> None:
    assert Usage("article", "claude-new-model", 1_000_000, 0).usd == pytest.approx(10.0)


def test_usage_reads_only_whole_token_counts() -> None:
    found = usage_from(
        {"input_tokens": 10, "output_tokens": "5", "cache_read_input_tokens": -1},
        model="claude-haiku-5-5",
        purpose="small",
    )
    assert found == Usage("small", "claude-haiku-5-5", 10, 0)
    assert usage_from(None, model="m", purpose="small") is None


# --- the client records every billed answer ------------------------------------------------------


def client(handler: Any) -> AnthropicFeedAi:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return AnthropicFeedAi(http, Settings(environment="test", feed_ai_api_key="sk-test-not-real"))


def answered(text: str, stop: str = "end_turn", model: str = "claude-haiku-5-5") -> dict[str, Any]:
    return {
        "model": model,
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop,
        "usage": {"input_tokens": 1200, "output_tokens": 80},
    }


async def test_a_direct_answer_is_recorded_with_its_purpose() -> None:
    ai = client(lambda _: httpx.Response(200, json=answered('{"items": []}')))
    await ai.ask_small_json("system", "text", schema={"type": "object"})
    assert ai.spent == [Usage("small", "claude-haiku-5-5", 1200, 80)]


async def test_a_refused_answer_is_billed_and_recorded_at_the_answering_model() -> None:
    reply = answered("", stop="refusal", model="claude-opus-5-5")
    ai = client(lambda _: httpx.Response(200, json=reply))
    with pytest.raises(Exception, match="declined"):
        await ai.write_article("page", source_url="https://news.example/a1")
    assert ai.spent == [Usage("article", "claude-opus-5-5", 1200, 80)]


async def test_an_http_error_is_not_recorded() -> None:
    ai = client(lambda _: httpx.Response(529, json={"error": {"message": "overloaded"}}))
    with pytest.raises(Exception, match="529"):
        await ai.ask_small_json("system", "text", schema={"type": "object"})
    assert ai.spent == []


async def test_a_streamed_answer_is_recorded_from_its_start_and_delta_events() -> None:
    events = [
        {
            "type": "message_start",
            "message": {"model": "claude-sonnet-5-5", "usage": {"input_tokens": 900}},
        },
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "{}"}},
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn"},
            "usage": {"output_tokens": 300},
        },
    ]
    body = "".join(f"data: {json.dumps(e)}\n\n" for e in events)
    ai = client(lambda _: httpx.Response(200, text=body))
    spent: list[Usage] = []
    text = await messages_text(
        ai._http,
        base_url="https://api.anthropic.com",
        headers={},
        body={"model": "claude-sonnet-5-5"},
        fallback=False,
        read_seconds=5,
        stream=True,
        spent=spent,
        purpose="pdf",
    )
    assert text == "{}"
    assert spent == [Usage("pdf", "claude-sonnet-5-5", 900, 300)]


async def test_batch_answers_are_recorded_at_the_batch_price() -> None:
    url = "https://api.anthropic.com/v1/messages/batches/msgbatch_1"
    row = {
        "custom_id": "abc",
        "result": {
            "type": "succeeded",
            "message": answered(json.dumps(payload()), model="claude-sonnet-5-5"),
        },
    }
    errored = {"custom_id": "def", "result": {"type": "errored", "error": {"type": "x"}}}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == url:
            return httpx.Response(200, json={"processing_status": "ended"})
        return httpx.Response(200, text=f"{json.dumps(row)}\n{json.dumps(errored)}\n")

    ai = client(handler)
    assert set(await ai.batch_results("msgbatch_1") or {}) == {"abc", "def"}
    assert ai.spent == [Usage("article", "claude-sonnet-5-5", 1200, 80, batch=True)]


# --- the ledger ---------------------------------------------------------------------------------


async def test_spend_is_saved_per_month_and_the_list_emptied(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        spent = [article(0.05), Usage("small", "claude-haiku-5-5", 10_000, 1_000)]
        await save_spend(session, spent, NOW)
        assert spent == []
        await spend(session, article(1.0), at=NOW.replace(month=10, day=31))  # last month
        rows = list(await session.scalars(select(FeedAiSpend).order_by(FeedAiSpend.usd)))
        assert [(r.job, r.purpose, r.batch) for r in rows] == [
            ("news", "small", False),
            ("news", "article", True),
            ("news", "article", True),
        ]
        assert await month_spend(session, NOW) == pytest.approx(0.05 + 0.0015)
        assert await month_spend(session, NOW.replace(month=12, day=1)) == 0


async def test_an_article_is_expected_to_cost_the_dearest_of_the_month(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        assert await article_cost(session, settings(), NOW) == 0.15  # the reserve
        await spend(session, article(0.04), article(0.07), Usage("small", "claude-haiku-5-5", 9, 9))
        assert await article_cost(session, settings(), NOW) == pytest.approx(0.07)


async def test_articles_allowed_counts_spend_and_open_batches(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        assert await articles_allowed(session, settings(), NOW, 0) == 66  # 10 / 0.15
        await spend(session, article(0.10), other(9.0))
        # $0.90 left, $0.10 each, 3 still in an open batch: 6 more.
        assert await articles_allowed(session, settings(), NOW, 3) == 6
        assert await articles_allowed(session, settings(), NOW, 20) == 0
        off = settings(feed_ai_news_monthly_budget_usd=0)
        assert await articles_allowed(session, off, NOW, 0) is None


# --- the article step ---------------------------------------------------------------------------


async def test_the_article_step_sends_only_what_fits_in_the_budget(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        for n in range(3):
            await headline(session, source, f"/a{n}")
        await spend(session, other(9.0), article(0.4))  # $0.60 left, $0.40 each
        writer = BatchWriter(sound(f"{HOST}/a0"))
        site = adapter(pages("/a0", "/a1", "/a2"))
        run = await write_news_articles(session, site, writer, settings(), NOW)
        assert run.submitted == 1
        # The next run: the one in the open batch is reserved, nothing more fits.
        run = await write_news_articles(session, site, writer, settings(), NOW)
        assert (run.submitted, run.skipped_reason) == (0, "monthly AI budget reached")


async def test_at_the_budget_no_headline_is_judged_but_paid_answers_are_collected(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1"))
        await write_news_articles(session, site, writer, settings(), NOW)
        writer.answers = {a1.id.hex: BatchResult("succeeded", message(sound(f"{HOST}/a1")))}
        # The batch's own cost (recorded when the answers are read) uses up the budget.
        spent = [article(10.0)]

        class Judge:
            calls = 0

            async def judge(self, _headlines: Any) -> dict[str, Any]:
                Judge.calls += 1
                return {}

        await spend(session, *spent)
        later = NOW + timedelta(hours=6)
        run = await write_news_articles(session, site, writer, settings(), later, Judge())
        assert Judge.calls == 0
        assert run.published == 1
        assert run.skipped_reason == "monthly AI budget reached"


async def test_the_clients_spend_is_saved_by_the_article_step(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        spent = [Usage("small", "claude-haiku-5-5", 100_000, 0)]
        await write_news_articles(
            session, adapter(pages()), BatchWriter(sound(HOST)), settings(), NOW, spent=spent
        )
        assert spent == []
        assert await month_spend(session, NOW) == pytest.approx(0.01)


async def test_threads_wait_once_the_budget_is_used_up(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        await spend(session, article(10.0))
        run = await news_job.thread_step(session, None, settings(), NOW)
        assert run.skipped_reason == "monthly AI budget reached"
        line = json.loads(await news_job.budget_line(session, settings(), NOW))
        assert line == {"ai_spend_month_usd": 10.0, "budget_usd": 10.0}


async def test_without_a_budget_threads_run_as_before(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        await spend(session, article(50.0))
        off = settings(feed_ai_news_monthly_budget_usd=0)
        run = await news_job.thread_step(session, None, off, NOW)
        assert run.skipped_reason == "FEED_AI_API_KEY is not set"
