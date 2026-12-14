"""Owner 2026-12-14: "duplicate बातम्या थांबवा". Before the writer, a headline that repeats a
recent report (a news thread, or news written / in a batch without a thread yet) is drafted
without a page fetch or writer call. Unsure answers and model errors keep the item, so no
news is lost. The checker is a fake, or the real adapter over httpx.MockTransport."""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bagmitra_api.core.settings import Settings
from bagmitra_api.feed.ai import AiUnavailableError, AnthropicFeedAi
from bagmitra_api.feed.dedup import DEDUP_PROMPT, DUPLICATE, AnthropicDuplicateCheck
from bagmitra_api.feed.models import FeedThread
from bagmitra_api.feed.news_articles import ATTEMPT, write_news_articles
from bagmitra_api.feed.threads import TopicText
from tests.test_feed_news import HOST, adapter, news_source
from tests.test_feed_news_articles import NOW, Writer, pages, settings, sound
from tests.test_feed_news_batch import BatchWriter
from tests.test_feed_news_prefilter import events, headline

RELIEF = "Orange growers to get Rs 5000 per hectare relief"
REPORT = "Rs 5000 per hectare relief announced for orange growers"
ONION = "Onion export duty cut to 20 percent"


class Check:
    """The duplicate question: answers `index` (None = new) or raises; records the asks."""

    def __init__(self, index: int | None | Exception = 0) -> None:
        self.index = index
        self.asks: list[tuple[str, list[str]]] = []

    async def same_story(self, item: TopicText, candidates: Sequence[TopicText]) -> int | None:
        self.asks.append((item.title, [c.title for c in candidates]))
        if isinstance(self.index, Exception):
            raise self.index
        return self.index


async def thread(session: AsyncSession, title: str, age: timedelta = timedelta(days=1)) -> None:
    session.add(FeedThread(id=uuid.uuid4(), title=title, summary=None, last_item_at=NOW - age))
    await session.flush()


async def test_a_repeat_of_a_recent_report_is_drafted_without_a_writer_call(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        await thread(session, REPORT)
        item = await headline(session, source, "/r1", RELIEF)
        writer, server, check = Writer(sound(f"{HOST}/r1")), pages("/r1"), Check(0)
        run = await write_news_articles(
            session, adapter(server), writer, settings(), NOW, dedup=check
        )
        assert writer.calls == []
        assert server.calls == []  # no page fetched
        assert item.status == "draft"
        assert (run.duplicates, run.drafted) == (1, 0)
        assert check.asks == [(RELIEF, [REPORT])]
        assert await events(session, item, ATTEMPT) == [
            {"result": "draft", "reason": f"prefilter: duplicate: {REPORT}"}
        ]
        assert await events(session, item, DUPLICATE) == [{"match": REPORT, "candidates": 1}]


async def test_a_repeat_does_not_use_the_daily_cap(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        await thread(session, REPORT)
        await headline(session, source, "/r1", RELIEF)
        capped = settings(feed_ai_daily_items=1)
        await write_news_articles(
            session, adapter(pages("/r1")), Writer(sound(HOST)), capped, NOW, dedup=Check(0)
        )
        other = await headline(session, source, "/o1", ONION)
        writer = Writer(sound(f"{HOST}/o1"))
        run = await write_news_articles(
            session, adapter(pages("/o1")), writer, capped, NOW, dedup=Check(None)
        )
        assert run.skipped_reason is None
        assert [url for _, url in writer.calls] == [f"{HOST}/o1"]
        assert other.status == "published"


async def test_without_a_shared_signal_there_is_no_model_call(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        await thread(session, REPORT)
        item = await headline(session, source, "/o1", ONION)
        check, writer = Check(0), Writer(sound(f"{HOST}/o1"))
        await write_news_articles(
            session, adapter(pages("/o1")), writer, settings(), NOW, dedup=check
        )
        assert check.asks == []
        assert item.status == "published"


async def test_an_unsure_answer_or_a_model_error_keeps_the_item(engine: AsyncEngine) -> None:
    for answer in (None, 5, AiUnavailableError("HTTP 529")):
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            source = await news_source(session)
            await thread(session, REPORT)
            item = await headline(session, source, f"/r{id(answer)}", RELIEF)
            writer = Writer(sound(f"{HOST}/r{id(answer)}"))
            run = await write_news_articles(
                session,
                adapter(pages(f"/r{id(answer)}")),
                writer,
                settings(),
                NOW,
                dedup=Check(answer),
            )
            assert len(writer.calls) == 1, answer
            assert item.status == "published"
            assert run.duplicates == 0
            assert run.duplicate_errors == (1 if isinstance(answer, Exception) else 0)
            await session.rollback()


async def test_a_report_older_than_the_window_is_no_candidate(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        await thread(session, REPORT, age=timedelta(days=8))
        item = await headline(session, source, "/r1", RELIEF)
        check = Check(0)
        await write_news_articles(
            session,
            adapter(pages("/r1")),
            Writer(sound(f"{HOST}/r1")),
            settings(),
            NOW,
            dedup=check,
        )
        assert check.asks == []
        assert item.status == "published"


async def test_two_links_of_one_story_in_one_run_are_written_once(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        first = await headline(session, source, "/r1", RELIEF, age=1)
        second = await headline(session, source, "/r2", REPORT, age=2)
        check, writer = Check(0), Writer(sound(f"{HOST}/r1"))
        run = await write_news_articles(
            session, adapter(pages("/r1", "/r2")), writer, settings(), NOW, dedup=check
        )
        assert [url for _, url in writer.calls] == [f"{HOST}/r1"]
        assert (first.status, second.status) == ("published", "draft")
        assert check.asks == [(REPORT, [RELIEF])]
        assert run.duplicates == 1


async def test_news_written_but_not_threaded_yet_is_a_report(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        written = await headline(session, source, "/w1", REPORT, age=3)
        written.status = "published"
        item = await headline(session, source, "/r1", RELIEF)
        check = Check(0)
        await write_news_articles(
            session, adapter(pages("/r1")), Writer(sound(HOST)), settings(), NOW, dedup=check
        )
        assert check.asks == [(RELIEF, [REPORT])]
        assert item.status == "draft"


async def test_a_headline_in_an_open_batch_is_a_report(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        await headline(session, source, "/r1", REPORT, age=3)
        writer = BatchWriter(sound(f"{HOST}/r1"))
        site = adapter(pages("/r1", "/r2"))
        await write_news_articles(session, site, writer, settings(), NOW, dedup=Check(0))
        assert writer.submits[0][0][0]  # the report went into the batch
        repeat = await headline(session, source, "/r2", RELIEF)
        check = Check(0)
        run = await write_news_articles(session, site, writer, settings(), NOW, dedup=check)
        assert check.asks == [(RELIEF, [REPORT])]
        assert repeat.status == "draft"
        assert (run.duplicates, run.submitted) == (1, 0)


async def test_the_real_check_asks_the_cheap_model_with_the_report_ids() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        text = json.dumps({"match": "T2"})
        return httpx.Response(
            200, json={"content": [{"type": "text", "text": text}], "stop_reason": "end_turn"}
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    check = AnthropicDuplicateCheck(
        AnthropicFeedAi(http, Settings(environment="test", feed_ai_api_key="sk-test-not-real"))
    )
    item = TopicText(RELIEF, None, NOW)
    reports = [TopicText(ONION, None, NOW), TopicText(REPORT, "summary", NOW)]
    assert await check.same_story(item, reports) == 1
    [body] = seen
    assert body["model"] == "claude-haiku-5-5"
    assert body["system"] == DEDUP_PROMPT
    schema = body["output_config"]["format"]["schema"]
    assert schema["properties"]["match"]["enum"] == ["T1", "T2", "new"]
    assert REPORT in body["messages"][0]["content"]

    def unknown(_: httpx.Request) -> httpx.Response:
        text = json.dumps({"match": "T9"})
        return httpx.Response(
            200, json={"content": [{"type": "text", "text": text}], "stop_reason": "end_turn"}
        )

    other = AnthropicDuplicateCheck(
        AnthropicFeedAi(
            httpx.AsyncClient(transport=httpx.MockTransport(unknown)),
            Settings(environment="test", feed_ai_api_key="sk-test-not-real"),
        )
    )
    assert await other.same_story(item, reports) is None


async def test_the_job_passes_the_check_and_reports_duplicates(engine: AsyncEngine) -> None:
    from bagmitra_api.feed.news_job import article_step  # noqa: PLC0415

    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        await thread(session, REPORT)
        await headline(session, source, "/r1", RELIEF)
        written, _ = await article_step(
            session, adapter(pages("/r1")), Writer(sound(HOST)), settings(), NOW, None, Check(0)
        )
        assert written.duplicates == 1
