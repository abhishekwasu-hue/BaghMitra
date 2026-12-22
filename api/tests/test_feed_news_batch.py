"""Owner 2026-12-14: news articles through the Message Batches API (half the price). A run
submits the waiting items as one batch; a later run collects the ended batch, fetches each
page again (its text is never stored) and checks the answer as a direct call's. Anthropic and
the source are fakes; nothing leaves the test."""

from __future__ import annotations

import copy
import json
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bagmitra_api.feed.ai import AiUnavailableError, BatchResult
from bagmitra_api.feed.models import FeedItem, FeedReviewEvent
from bagmitra_api.feed.news_articles import SUBMIT, write_news_articles
from tests.test_feed_article import SOURCE
from tests.test_feed_news import HOST, adapter, news_source
from tests.test_feed_news_articles import NOW, Writer, headline, pages, settings, sound


def message(answer: dict[str, Any], stop: str = "end_turn") -> dict[str, Any]:
    text = json.dumps(answer, ensure_ascii=False)
    return {"content": [{"type": "thinking"}, {"type": "text", "text": text}], "stop_reason": stop}


class BatchWriter(Writer):
    """The article writer with the Message Batches side: `answers` is what the batch API
    returns for an ended batch (None: still processing); `submits` the batches sent."""

    def __init__(self, answer: dict[str, Any] | Exception) -> None:
        super().__init__(answer)
        self.submits: list[list[tuple[str, dict[str, Any]]]] = []
        self.answers: dict[str, BatchResult] | None = None
        self.fail_submit: Exception | None = None
        self.fail_results: Exception | None = None
        self.collected: list[str] = []

    def article_request(self, text: str, *, source_url: str) -> dict[str, Any]:
        return {"text": text, "source_url": source_url}

    async def submit_batch(self, requests: Sequence[tuple[str, dict[str, Any]]]) -> str:
        if self.fail_submit is not None:
            raise self.fail_submit
        self.submits.append(list(requests))
        return f"msgbatch_{len(self.submits)}"

    async def batch_results(self, batch_id: str) -> dict[str, BatchResult] | None:
        self.collected.append(batch_id)
        if self.fail_results is not None:
            raise self.fail_results
        return copy.deepcopy(self.answers)


async def events(session: AsyncSession, item: FeedItem) -> list[tuple[str, dict[str, Any]]]:
    rows = await session.scalars(
        select(FeedReviewEvent)
        .where(FeedReviewEvent.item_id == item.id)
        .order_by(FeedReviewEvent.created_at)
    )
    return [(r.kind, dict(r.detail)) for r in rows]


async def test_items_are_submitted_as_one_batch_then_collected_and_published(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        a2 = await headline(session, source, "/a2")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1", "/a2"))

        run = await write_news_articles(session, site, writer, settings(), NOW)
        assert (run.submitted, run.published, run.pending) == (2, 0, 0)
        assert writer.calls == []  # no direct call
        assert len(writer.submits) == 1
        sent = dict(writer.submits[0])
        assert set(sent) == {a1.id.hex, a2.id.hex}
        assert SOURCE in sent[a1.id.hex]["text"]
        assert sent[a1.id.hex]["source_url"] == f"{HOST}/a1"
        assert (a1.status, a2.status) == ("in_review", "in_review")
        assert (SUBMIT, {"batch": "msgbatch_1"}) in await events(session, a1)

        # Still processing: nothing is collected and nothing is sent again.
        run = await write_news_articles(session, site, writer, settings(), NOW)
        assert (run.submitted, run.pending) == (0, 2)
        assert len(writer.submits) == 1
        assert writer.collected == ["msgbatch_1"]

        writer.answers = {
            a1.id.hex: BatchResult("succeeded", message(sound(f"{HOST}/a1"))),
            a2.id.hex: BatchResult(
                "succeeded", message({**sound(f"{HOST}/a2"), "relevant": False})
            ),
        }
        later = NOW + timedelta(hours=6)
        run = await write_news_articles(session, site, writer, settings(), later)
        assert (run.published, run.drafted, run.submitted, run.pending) == (1, 1, 0, 0)
        assert (a1.status, a2.status) == ("published", "draft")
        assert a1.raw_hash is not None
        assert ("ai_article", {"result": "published", "batch": "msgbatch_1"}) in await events(
            session, a1
        )
        # Collected answers are final: the next run neither collects nor sends them again.
        run = await write_news_articles(session, site, writer, settings(), later)
        assert (run.published, run.submitted, run.pending) == (0, 0, 0)
        assert len(writer.submits) == 1


async def test_the_daily_cap_counts_items_when_submitted_not_again_when_collected(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        await headline(session, source, "/a2")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1", "/a2"))
        capped = settings(feed_ai_daily_items=1)

        run = await write_news_articles(session, site, writer, capped, NOW)
        assert run.submitted == 1
        assert [cid for cid, _ in writer.submits[0]] == [a1.id.hex]  # newest first
        writer.answers = {a1.id.hex: BatchResult("succeeded", message(sound(f"{HOST}/a1")))}
        run = await write_news_articles(session, site, writer, capped, NOW)
        assert (run.published, run.submitted, run.skipped_reason) == (
            1,
            0,
            "daily AI limit reached",
        )
        # The next UTC day has room again.
        run = await write_news_articles(session, site, writer, capped, NOW + timedelta(days=1))
        assert run.submitted == 1


async def test_a_batch_error_or_expiry_leaves_the_item_waiting_to_be_sent_again(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1"))
        await write_news_articles(session, site, writer, settings(), NOW)
        writer.answers = {a1.id.hex: BatchResult("expired")}
        run = await write_news_articles(session, site, writer, settings(), NOW + timedelta(days=1))
        assert run.retry == 1
        assert a1.status == "in_review"
        retry = [d for k, d in await events(session, a1) if d.get("result") == "retry"]
        assert retry == [{"result": "retry", "batch": "msgbatch_1", "reason": "batch expired: "}]
        assert run.submitted == 1  # sent again in the same run, in a new batch
        assert writer.submits[1][0][0] == a1.id.hex


async def test_a_missing_result_also_leaves_the_item_waiting(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1"))
        await write_news_articles(session, site, writer, settings(feed_ai_daily_items=1), NOW)
        writer.answers = {}
        run = await write_news_articles(session, site, writer, settings(feed_ai_daily_items=1), NOW)
        assert (run.retry, run.submitted) == (1, 0)
        assert a1.status == "in_review"
        assert {"result": "retry", "batch": "msgbatch_1", "reason": "batch: no result"} in [
            d for _, d in await events(session, a1)
        ]


async def test_a_refused_batch_answer_is_asked_once_directly_with_the_fallback(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1"))
        await write_news_articles(session, site, writer, settings(), NOW)
        writer.answers = {a1.id.hex: BatchResult("succeeded", message({}, stop="refusal"))}
        run = await write_news_articles(session, site, writer, settings(), NOW)
        assert run.published == 1
        assert len(writer.calls) == 1  # the direct call (it has the refusal fallback)
        assert a1.status == "published"
        found = await events(session, a1)
        assert ("ai_article", {"result": "refused", "batch": "msgbatch_1"}) in found
        assert ("ai_article", {"result": "published"}) in found  # counted as a direct call


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (message({}, stop="max_tokens"), "answer cut off at max_tokens"),
        (message({"relevant": True, "lang": {}}), "article JSON"),
    ],
)
async def test_a_billed_unusable_batch_answer_is_held_not_sent_again(
    engine: AsyncEngine, answer: dict[str, Any], error: str
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1"))
        await write_news_articles(session, site, writer, settings(), NOW)
        writer.answers = {a1.id.hex: BatchResult("succeeded", answer)}
        run = await write_news_articles(session, site, writer, settings(), NOW)
        assert (run.held, run.submitted) == (1, 0)
        assert a1.status == "held"
        assert a1.check_issues[0]["kind"] == "ai"
        assert a1.check_issues[0]["text"].startswith("AI answer not usable: ")
        assert error in a1.check_issues[0]["text"]
        assert len(writer.submits) == 1
        assert writer.calls == []


async def test_a_page_gone_at_collection_is_held_like_a_direct_call(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        await write_news_articles(session, adapter(pages("/a1")), writer, settings(), NOW)
        writer.answers = {a1.id.hex: BatchResult("succeeded", message(sound(f"{HOST}/a1")))}
        run = await write_news_articles(session, adapter(pages()), writer, settings(), NOW)
        assert run.held == 1
        assert a1.status == "held"
        assert a1.check_issues[0]["kind"] == "fetch"


async def test_an_unreadable_page_is_held_and_not_put_in_the_batch(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        gone = await headline(session, source, "/gone")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        run = await write_news_articles(session, adapter(pages("/a1")), writer, settings(), NOW)
        assert (run.submitted, run.held) == (1, 1)
        assert gone.status == "held"
        assert [cid for cid, _ in writer.submits[0]] == [a1.id.hex]


async def test_a_failed_submission_sends_nothing_and_the_items_wait(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        writer.fail_submit = AiUnavailableError("HTTP 400: Your credit balance is too low")
        site = adapter(pages("/a1"))
        run = await write_news_articles(session, site, writer, settings(), NOW)
        assert (run.submitted, run.retry) == (0, 1)
        assert a1.status == "in_review"
        assert (
            "ai_article",
            {"result": "retry", "reason": "HTTP 400: Your credit balance is too low"},
        ) in await events(session, a1)
        writer.fail_submit = None
        run = await write_news_articles(session, site, writer, settings(), NOW + timedelta(hours=6))
        assert run.submitted == 1


async def test_an_unreachable_batch_api_keeps_the_batch_open(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1"))
        await write_news_articles(session, site, writer, settings(), NOW)
        writer.fail_results = AiUnavailableError("HTTP 529")
        run = await write_news_articles(session, site, writer, settings(), NOW)
        assert (run.pending, run.submitted) == (1, 0)
        assert a1.status == "in_review"


async def test_an_item_a_person_changed_meanwhile_is_not_overwritten(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1"))
        await write_news_articles(session, site, writer, settings(), NOW)
        a1.status = "draft"
        writer.answers = {a1.id.hex: BatchResult("succeeded", message(sound(f"{HOST}/a1")))}
        run = await write_news_articles(session, site, writer, settings(), NOW)
        assert run.published == 0
        assert a1.status == "draft"
        assert ("ai_article", {"result": "skipped", "batch": "msgbatch_1"}) in await events(
            session, a1
        )


async def test_an_uncollected_submission_waits_again_after_the_batch_window(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1"))
        await write_news_articles(session, site, writer, settings(), NOW)
        recent = settings(feed_ai_max_age_days=7)
        run = await write_news_articles(session, site, writer, recent, NOW + timedelta(days=4))
        assert run.submitted == 1
        assert len(writer.submits) == 2


async def test_batch_off_writes_directly_but_still_collects_open_batches(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(sound(f"{HOST}/a1"))
        site = adapter(pages("/a1", "/a2"))
        await write_news_articles(session, site, writer, settings(), NOW)
        a2 = await headline(session, source, "/a2")
        writer.answers = {a1.id.hex: BatchResult("succeeded", message(sound(f"{HOST}/a1")))}
        run = await write_news_articles(session, site, writer, settings(feed_ai_batch=False), NOW)
        assert (run.published, run.submitted) == (2, 0)
        assert a1.status == "published"  # collected
        assert len(writer.calls) == 1  # a2 written by a direct call
        assert writer.calls[0][1] == f"{HOST}/a2"
        assert a2.status == "published"


async def test_a_refused_answer_whose_direct_call_fails_waits_for_a_later_run(
    engine: AsyncEngine,
) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = await news_source(session)
        a1 = await headline(session, source, "/a1")
        writer = BatchWriter(AiUnavailableError("HTTP 529"))
        site = adapter(pages("/a1"))
        await write_news_articles(session, site, writer, settings(feed_ai_daily_items=1), NOW)
        writer.answers = {a1.id.hex: BatchResult("succeeded", message({}, stop="refusal"))}
        run = await write_news_articles(session, site, writer, settings(feed_ai_daily_items=1), NOW)
        assert run.retry == 1
        assert a1.status == "in_review"
        results = [str(d.get("result")) for k, d in await events(session, a1) if k == "ai_article"]
        assert sorted(results) == ["refused", "retry"]
