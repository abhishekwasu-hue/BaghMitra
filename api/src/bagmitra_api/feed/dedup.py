"""Same story, second link (owner 2026-12-14: "duplicate बातम्या थांबवा").

The topic threads (Q139) showed 66 extra articles in 15 days: the same report written again
from another link (another district's copy, another outlet), each a full article call, then
put in one thread. Before the writer, each headline about to be written is now compared with
the recent reports: the news threads of the last DEDUP_WINDOW and the news already written or
sent in a batch that has no thread yet (and the headlines accepted earlier in the same run).
Only reports that share a signal with it (`threads.shares_signal`: a number or two word
stems) are candidates; with none there is no model call. Otherwise one small structured
answer from the cheap model says which report it repeats, or "new".

Quality first: only a repeat of the SAME report with nothing new is a duplicate. A later
development (payment released, deadline extended, a new amount or place) is new, and so is
every unsure answer and every model error: the item is then written as before.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection, Sequence
from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bagmitra_api.feed.ai import AnthropicFeedAi
from bagmitra_api.feed.models import FeedItem, FeedReviewEvent, FeedThread
from bagmitra_api.feed.threads import (
    MAX_CANDIDATES,
    TopicText,
    render_question,
    shares_signal,
    thread_schema,
    topic_text,
)

DEDUP_WINDOW = timedelta(days=7)
# The review event of a headline drafted as a repeat (detail: the report it repeats).
DUPLICATE = "ai_duplicate"

DEDUP_PROMPT = """You check farm news for BaagMitra, an app for Maharashtra farmers, before an
article is written. <document> holds one NEW headline and recent REPORTS (in <thread> blocks),
each with an id (T1, T2, ...), a date, a title and maybe a summary. Decide whether the NEW
headline repeats one report: the SAME event or decision with nothing new, for example the same
announcement published again from another district or by another outlet.
Answer with JSON only: {"match": "<report id>"} when it obviously repeats that report, otherwise
{"match": "new"}.
- A later development of the same matter is NEW: money released after it was announced, a
  deadline extended, a new amount, a new place, a new stage or a new figure.
- A shared broad subject (rain, a crop, a scheme, a department) is NOT enough.
- If you are not sure, answer "new": a missed news item is worse than a repeat."""


class DuplicateCheck(Protocol):
    async def same_story(self, item: TopicText, candidates: Sequence[TopicText]) -> int | None:
        """The index of the report the headline repeats, or None (new). Raises
        AiUnavailableError when the model cannot answer."""
        ...


class AnthropicDuplicateCheck:
    """The question over the feed's Messages API path: the cheap classify model at low effort
    and a structured answer (an enum of the report ids or "new")."""

    def __init__(self, ai: AnthropicFeedAi) -> None:
        self._ai = ai

    async def same_story(self, item: TopicText, candidates: Sequence[TopicText]) -> int | None:
        keys = [f"T{i + 1}" for i in range(len(candidates))]
        answer = await self._ai.ask_small_json(
            DEDUP_PROMPT, render_question(item, candidates), schema=thread_schema(keys)
        )
        match = answer.get("match")
        return keys.index(match) if isinstance(match, str) and match in keys else None


async def recent_reports(
    session: AsyncSession, now: datetime, in_flight: Collection[uuid.UUID], *, written: str
) -> list[TopicText]:
    """The reports a headline may repeat: news threads of the last DEDUP_WINDOW, and news of
    that window without a thread yet that was published, sent for review (`written` attempt
    kind with result review) or is in an open batch (`in_flight`). Newest first."""
    since = now - DEDUP_WINDOW
    reports = [
        TopicText(t.title, t.summary, t.last_item_at)
        for t in await session.scalars(
            select(FeedThread)
            .where(FeedThread.last_item_at >= since)
            .order_by(FeedThread.last_item_at.desc())
        )
    ]
    review = select(FeedReviewEvent.item_id).where(
        FeedReviewEvent.kind == written,
        FeedReviewEvent.detail["result"].as_string() == "review",
    )
    shown = [FeedItem.status == "published", FeedItem.id.in_(review)]
    if in_flight:
        shown.append(FeedItem.id.in_(list(in_flight)))
    items = await session.scalars(
        select(FeedItem)
        .where(
            FeedItem.type == "news",
            FeedItem.thread_id.is_(None),
            FeedItem.published_at >= since,
            or_(*shown),
        )
        .order_by(FeedItem.published_at.desc())
    )
    for item in items:
        text = await topic_text(session, item)
        if text is not None:
            reports.append(text)
    return reports


def similar(item: TopicText, reports: Sequence[TopicText]) -> list[TopicText]:
    """The reports sharing a signal with the headline, at most MAX_CANDIDATES."""
    return [r for r in reports if shares_signal(item.joined(), r.joined())][:MAX_CANDIDATES]
