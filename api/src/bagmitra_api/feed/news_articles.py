"""AI articles for news headlines (spec v1.6, owner Q127).

For each news item still waiting (status in_review, no article attempt that finished), from a
source whose terms are `allowed`: fetch its page politely (robots, spacing, size limit), send
the visible text to the article writer, check the result (`feed.article.check_articles`) and
publish it when nothing fails (FEED_AUTO_PUBLISH), else hold it with the reasons. The page
text is never stored: only its SHA-256 and size. At most FEED_AI_DAILY_ITEMS writer calls per
UTC day; with no writer (FEED_AI_API_KEY empty) nothing happens.

Headline filter (owner 2026-11-13, Q150): before any page is fetched, the waiting headlines
(title, source, language only) go in batches of FILTER_BATCH to the cheap classify model, which
answers per headline relevant / political / reason (structured output). Not relevant or
political: the item goes to `draft` exactly as when the writer judges it so (an ATTEMPT event
with result `draft`, reason "prefilter: ..."), with no writer call and not counted against
FEED_AI_DAILY_ITEMS. Relevant: the writer gets it as before, newest first. Each verdict is a
FILTER review event, so a headline is classified once; at most FEED_AI_FILTER_DAILY_CALLS
filter calls per UTC day (counted from those events). A filter error stops the filter for the
run and is never a verdict: the unclassified headlines wait for the next run, and only items
with a `relevant` verdict reach the writer.

Message Batches (owner 2026-12-14, FEED_AI_BATCH, default on): the writer's requests go
through the Message Batches API at half the price. A run first collects the batches that
earlier runs submitted and have ended (the page is fetched again, as the text is never
stored, and the answer goes through the same checks), then submits the waiting items as one
new batch: one SUBMIT event per item, counted against FEED_AI_DAILY_ITEMS when submitted.
Collected answers carry the batch id on their ATTEMPT event and are not counted again. A
batch request has no refusal fallback, so a refused answer is asked once more as a direct
call (with the fallback); a batch error or expiry leaves the item waiting (not billed).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bagmitra_api.core.settings import Settings
from bagmitra_api.feed.ai import (
    UNUSABLE,
    AiRefusedError,
    AiUnavailableError,
    AnthropicFeedAi,
    BatchArticleWriter,
    BatchResult,
    FeedArticleWriter,
    Usage,
    article_from_message,
    unusable_text,
)
from bagmitra_api.feed.article import ArticleError, ArticleSet, check_articles, parse_articles
from bagmitra_api.feed.dedup import DUPLICATE, DuplicateCheck, recent_reports, similar
from bagmitra_api.feed.extract import html_text
from bagmitra_api.feed.gr_portal import FetchFailedError
from bagmitra_api.feed.models import FeedItem, FeedItemI18n, FeedReviewEvent, FeedSource
from bagmitra_api.feed.news import NewsFeedAdapter
from bagmitra_api.feed.spend import articles_allowed, month_spend, over_budget, save_spend
from bagmitra_api.feed.threads import topic_text

ATTEMPT = "ai_article"
RECHECK = "ai_article_recheck"
# Owner 2026-12-14: an item sent in a Message Batch (detail: batch id). Batches end within
# 24 h; a submission not collected within BATCH_WINDOW makes the item wait again.
SUBMIT = "ai_article_batch"
BATCH_WINDOW = timedelta(days=3)
MAX_PAGE_BYTES = 2 * 1024 * 1024
# Attempts that end the item's AI step (an unavailable model is tried again next run).
FINAL = ("published", "held", "draft", "review")
# Q150 headline filter: its verdict event, headlines per call, answer ceiling (thinking
# included) and the reason prefix of the drafts it makes (kept out of the writer's daily cap).
FILTER = "ai_prefilter"
FILTER_BATCH = 40
FILTER_MAX_TOKENS = 8000
PREFILTER = "prefilter: "
VERDICTS = ("relevant", "dropped")

FILTER_PROMPT = """You screen news headlines for BaagMitra, an app for farmers in Maharashtra
(orange, sweet lime and other fruit growers, field-crop farmers). Only the few big government
news that a common farmer must know are kept. The document is a JSON list of headlines, each
with a "key", its "title", the "source" name and the "lang" code. Judge each headline from its
words only. For every key answer:
- "relevant": true ONLY if the headline reports a policy or a decision of the Maharashtra state
  government or the Government of India (the cabinet, a ministry, a department or a state-wide
  or nation-wide authority) that can benefit common farmers: a new or changed scheme, a
  subsidy, a loan waiver, a relief or compensation package, minimum support prices, government
  procurement, crop insurance rules, fertiliser, seed or pesticide policy, market or trade
  reforms, irrigation or electricity policy for farmers. A state decision for one region of
  Maharashtra (for example relief for Vidarbha or Marathwada farmers) counts.
  NOT relevant: local news of one district, taluka or village (an incident, an order of a
  collector or a local office, a camp, a meeting); events, visits, conferences and awards;
  market price reports; weather and crop advisories; pest and disease advice; farming
  knowledge and success stories; companies; another state's own decisions; politics, crime,
  entertainment, sport and stories about a person.
- "political": true if the news is about party politics, elections or a political
  personality (praise or criticism of a government, minister or person).
- "importance": 1-10, how much the decision matters to common farmers in Maharashtra
  (10 = most farmers gain money or a right directly; 1 = minor). Answer 1 when not relevant.
- "reason": a few English words saying why."""
# Owner 2026-12-22: the rules above replace the earlier relevance / priority rules. A verdict
# carries RULES; one from the earlier rules is no verdict now (the headline is judged again).
RULES = "government-decisions"
IMPORTANCE = range(1, 11)


@dataclass(frozen=True, slots=True)
class Headline:
    key: str
    title: str
    lang: str
    source: str


@dataclass(frozen=True, slots=True)
class Verdict:
    relevant: bool
    political: bool
    reason: str
    importance: int = 1


class HeadlineFilter(Protocol):
    async def judge(self, headlines: Sequence[Headline]) -> dict[str, Verdict]: ...


def filter_schema(keys: Sequence[str]) -> dict[str, Any]:
    verdict = {
        "type": "object",
        "properties": {
            "key": {"type": "string", "enum": list(keys)},
            "relevant": {"type": "boolean"},
            "political": {"type": "boolean"},
            "importance": {"type": "integer", "enum": list(IMPORTANCE)},
            "reason": {"type": "string"},
        },
        "required": ["key", "relevant", "political", "importance", "reason"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"items": {"type": "array", "items": verdict}},
        "required": ["items"],
        "additionalProperties": False,
    }


def parse_verdicts(answer: dict[str, Any], keys: Sequence[str]) -> dict[str, Verdict]:
    """Verdicts by key; a key the answer leaves out gets none and stays waiting (the first
    answer for a repeated key counts)."""
    found: dict[str, Verdict] = {}
    items = answer.get("items")
    for entry in items if isinstance(items, list) else []:
        key = entry.get("key") if isinstance(entry, dict) else None
        if not isinstance(key, str) or key not in keys or key in found:
            continue
        reason = entry.get("reason")
        importance = entry.get("importance")
        known = type(importance) is int and importance in IMPORTANCE
        found[key] = Verdict(
            relevant=entry.get("relevant") is True,
            political=entry.get("political") is True,
            reason=reason.strip()[:200] if isinstance(reason, str) else "",
            importance=importance if known and isinstance(importance, int) else 1,
        )
    return found


class AnthropicHeadlineFilter:
    """The headline filter over the feed's Messages API path: the cheap classify model at low
    effort and a structured-output answer (one verdict per headline key)."""

    def __init__(self, ai: AnthropicFeedAi) -> None:
        self._ai = ai

    async def judge(self, headlines: Sequence[Headline]) -> dict[str, Verdict]:
        keys = [h.key for h in headlines]
        rows = [
            {"key": h.key, "title": h.title, "source": h.source, "lang": h.lang} for h in headlines
        ]
        answer = await self._ai.ask_small_json(
            FILTER_PROMPT,
            json.dumps(rows, ensure_ascii=False),
            schema=filter_schema(keys),
            max_tokens=FILTER_MAX_TOKENS,
        )
        return parse_verdicts(answer, keys)


@dataclass(slots=True)
class FilterRun:
    calls: int = 0
    relevant: int = 0
    dropped: int = 0
    errors: int = 0


@dataclass(slots=True)
class ArticleRun:
    published: int = 0
    held: int = 0
    drafted: int = 0
    retry: int = 0
    skipped_reason: str | None = None
    filter: FilterRun = field(default_factory=FilterRun)
    # Message Batches: items sent this run, and items in batches still processing.
    submitted: int = 0
    pending: int = 0
    # Owner 2026-12-14: headlines drafted as a repeat of a recent report (feed/dedup.py),
    # and duplicate checks the model could not answer (the item was then written).
    duplicates: int = 0
    duplicate_errors: int = 0


def _event(
    item: FeedItem, kind: str, at: datetime | None = None, **detail: object
) -> FeedReviewEvent:
    """`at` stamps the event with the run's clock: the daily model-call cap counts ATTEMPT
    events from the run's day, so they must carry that clock, not the wall clock."""
    event = FeedReviewEvent(
        id=uuid.uuid4(), item_id=item.id, actor_id=None, kind=kind, detail=detail
    )
    if at is not None:
        event.created_at = at
    return event


def _day_start(now: datetime) -> datetime:
    return datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)


async def _calls_today(session: AsyncSession, now: datetime) -> int:
    """Writer calls today: direct calls and items submitted in a batch. The filter's drafts
    (reason "prefilter: ...") made none; a collected batch answer was counted when sent."""
    reason = func.coalesce(FeedReviewEvent.detail["reason"].as_string(), "")
    count = await session.scalar(
        select(func.count())
        .select_from(FeedReviewEvent)
        .where(
            FeedReviewEvent.created_at >= _day_start(now),
            (FeedReviewEvent.kind == SUBMIT)
            | (
                (FeedReviewEvent.kind == ATTEMPT)
                & reason.not_like(f"{PREFILTER}%")
                & FeedReviewEvent.detail["batch"].as_string().is_(None)
            ),
        )
    )
    return int(count or 0)


async def _open_batches(session: AsyncSession, now: datetime) -> dict[str, list[uuid.UUID]]:
    """Item ids by batch id: submitted within BATCH_WINDOW and not collected yet."""
    since = now - BATCH_WINDOW
    batch = FeedReviewEvent.detail["batch"].as_string()
    rows = await session.execute(
        select(FeedReviewEvent.kind, FeedReviewEvent.item_id, batch).where(
            FeedReviewEvent.kind.in_((SUBMIT, ATTEMPT)),
            FeedReviewEvent.created_at >= since,
            batch.is_not(None),
        )
    )
    sent: dict[tuple[uuid.UUID, str], None] = {}
    done: set[tuple[uuid.UUID, str]] = set()
    for kind, item_id, batch_id in rows.tuples():
        if kind == SUBMIT:
            sent[(item_id, batch_id)] = None
        else:
            done.add((item_id, batch_id))
    found: dict[str, list[uuid.UUID]] = {}
    for item_id, batch_id in sent:
        if (item_id, batch_id) not in done:
            found.setdefault(batch_id, []).append(item_id)
    return found


def _oldest(settings: Settings, now: datetime) -> datetime:
    """Owner 2026-12-22: headlines older than FEED_AI_MAX_AGE_DAYS are neither judged nor
    written (no model call for old news)."""
    return now - timedelta(days=settings.feed_ai_max_age_days)


def _writing_run(settings: Settings, now: datetime) -> bool:
    """Owner 2026-12-22: articles are sent only in the runs of FEED_AI_WRITE_HOURS_UTC (e.g.
    "13": once a day, the day's most important headlines together); empty = every run."""
    hours = {int(h) for h in settings.feed_ai_write_hours_utc.replace(" ", "").split(",") if h}
    return not hours or now.hour in hours


async def _filter_calls_today(session: AsyncSession, now: datetime) -> int:
    """Filter calls today: every FILTER event (verdict or error) names its call."""
    count = await session.scalar(
        select(func.count(func.distinct(FeedReviewEvent.detail["call"].as_string()))).where(
            FeedReviewEvent.kind == FILTER, FeedReviewEvent.created_at >= _day_start(now)
        )
    )
    return int(count or 0)


async def _waiting(  # noqa: PLR0913 - one query, keyword options
    session: AsyncSession,
    limit: int,
    *,
    relevant_only: bool = False,
    unclassified: bool = False,
    exclude: Collection[uuid.UUID] = (),
    since: datetime | None = None,
) -> list[FeedItem]:
    """Waiting news items, newest first; `relevant_only`: only those the filter kept under
    RULES (the most important first); `unclassified`: only those it has not judged under RULES;
    `exclude`: items in an open batch; `since`: published at or after (FEED_AI_MAX_AGE_DAYS)."""
    finished = select(FeedReviewEvent.item_id).where(
        FeedReviewEvent.kind == ATTEMPT,
        FeedReviewEvent.detail["result"].as_string().in_(FINAL),
    )
    query = (
        select(FeedItem)
        .join(FeedSource, FeedSource.id == FeedItem.source_id)
        .where(
            FeedItem.type == "news",
            FeedItem.status == "in_review",
            FeedSource.terms_status == "allowed",
            FeedItem.id.not_in(finished),
        )
    )
    if exclude:
        query = query.where(FeedItem.id.not_in(list(exclude)))
    if since is not None:
        query = query.where(FeedItem.published_at >= since)
    order: list[Any] = []
    if relevant_only or unclassified:
        judged = FeedReviewEvent.detail["result"].as_string()
        verdicts = select(FeedReviewEvent.item_id).where(
            FeedReviewEvent.kind == FILTER, FeedReviewEvent.detail["rules"].as_string() == RULES
        )
        if relevant_only:
            query = query.where(FeedItem.id.in_(verdicts.where(judged == "relevant")))
            # The most important first, then the newest.
            importance = (
                select(func.max(FeedReviewEvent.detail["importance"].as_integer()))
                .where(
                    FeedReviewEvent.item_id == FeedItem.id,
                    FeedReviewEvent.kind == FILTER,
                    FeedReviewEvent.detail["rules"].as_string() == RULES,
                    judged == "relevant",
                )
                .scalar_subquery()
            )
            order.append(func.coalesce(importance, 1).desc())
        if unclassified:
            query = query.where(FeedItem.id.not_in(verdicts.where(judged.in_(VERDICTS))))
    order.append(FeedItem.published_at.desc())
    rows = await session.scalars(query.order_by(*order).limit(limit))
    return list(rows)


async def _headlines(session: AsyncSession, items: Sequence[FeedItem]) -> list[Headline]:
    """Title (the first non-empty one stored), its language and the source name; no page."""
    titles: dict[uuid.UUID, tuple[str, str]] = {}
    rows = await session.scalars(
        select(FeedItemI18n)
        .where(FeedItemI18n.item_id.in_([i.id for i in items]))
        .order_by(FeedItemI18n.lang)
    )
    for row in rows:
        if row.title.strip() and row.item_id not in titles:
            titles[row.item_id] = (row.title.strip(), row.lang)
    sources = await session.execute(
        select(FeedSource.id, FeedSource.name).where(
            FeedSource.id.in_({i.source_id for i in items})
        )
    )
    names = dict(sources.tuples().all())
    return [
        Headline(f"H{n + 1}", *titles.get(item.id, ("", "")), source=names.get(item.source_id, ""))
        for n, item in enumerate(items)
    ]


def _judged(item: FeedItem, verdict: Verdict, call: str, now: datetime) -> list[FeedReviewEvent]:
    """The verdict event; a dropped item also gets the writer's draft bookkeeping."""
    keep = verdict.relevant and not verdict.political
    events = [
        _event(
            item,
            FILTER,
            now,
            call=call,
            rules=RULES,
            result="relevant" if keep else "dropped",
            relevant=verdict.relevant,
            political=verdict.political,
            importance=verdict.importance,
            reason=verdict.reason,
        )
    ]
    if not keep:
        item.status = "draft"
        events.append(_event(item, ATTEMPT, now, result="draft", reason=PREFILTER + verdict.reason))
    return events


async def _prefilter(
    session: AsyncSession,
    prefilter: HeadlineFilter,
    settings: Settings,
    now: datetime,
    run: FilterRun,
) -> None:
    room = settings.feed_ai_filter_daily_calls - await _filter_calls_today(session, now)
    if room <= 0:
        return
    pending = await _waiting(
        session, room * FILTER_BATCH, unclassified=True, since=_oldest(settings, now)
    )
    for start in range(0, len(pending), FILTER_BATCH):
        batch = pending[start : start + FILTER_BATCH]
        call = uuid.uuid4().hex
        headlines = await _headlines(session, batch)
        run.calls += 1
        try:
            verdicts = await prefilter.judge(headlines)
            if not verdicts:
                raise AiUnavailableError("filter answered no verdict")
        except AiUnavailableError as exc:
            # Never a verdict: this batch and the rest wait for the next run. The event also
            # counts the call against FEED_AI_FILTER_DAILY_CALLS.
            run.errors += 1
            reason = str(exc)[:300]
            session.add(_event(batch[0], FILTER, now, call=call, result="error", reason=reason))
            await session.flush()
            return
        for headline, item in zip(headlines, batch, strict=True):
            verdict = verdicts.get(headline.key)
            if verdict is None:
                continue  # not answered: judged on a later run
            session.add_all(_judged(item, verdict, call, now))
            if item.status == "draft":
                run.dropped += 1
            else:
                run.relevant += 1
        await session.flush()


async def _page(adapter: NewsFeedAdapter, url: str) -> bytes:
    await adapter.check_robots(url)
    response = await adapter.get(url)
    if response.status_code >= 400:
        raise FetchFailedError("fetch_failed", f"HTTP {response.status_code} for the page")
    if len(response.content) > MAX_PAGE_BYTES:
        raise FetchFailedError("fetch_failed", f"page larger than {MAX_PAGE_BYTES} bytes")
    return response.content


async def _store(session: AsyncSession, item: FeedItem, result: ArticleSet) -> None:
    rows = {
        r.lang: r
        for r in await session.scalars(select(FeedItemI18n).where(FeedItemI18n.item_id == item.id))
    }
    for lang, article in result.articles.items():
        row = rows.get(lang)
        if row is None:
            row = FeedItemI18n(id=uuid.uuid4(), item_id=item.id, lang=lang, title="")
            session.add(row)
        row.title, row.summary = article.headline[:500], article.standfirst
        row.article = article.as_json()


async def _fetched(adapter: NewsFeedAdapter, item: FeedItem) -> str | None:
    """The page's visible text (its hash and size kept, never the text); None when the page
    cannot be read: the item is then held with the reason."""
    try:
        data = await _page(adapter, item.url)
    except FetchFailedError as exc:
        item.status = "held"
        item.check_issues = [{"kind": "fetch", "text": exc.reason[:500], "where": "page"}]
        return None
    item.raw_hash, item.raw_bytes = hashlib.sha256(data).hexdigest(), len(data)
    return html_text(data)


def _unusable(item: FeedItem, exc: Exception) -> str:
    # Billed, and the same request would answer the same: held for a person, not re-sent.
    item.status = "held"
    item.check_issues = [{"kind": "ai", "text": unusable_text(exc), "where": "article"}]
    return "held"


async def _finish(
    session: AsyncSession, item: FeedItem, text: str, result: ArticleSet, settings: Settings
) -> str:
    """The writer's answer checked against the page text: draft, held, review or published."""
    if not result.relevant or result.political:
        item.status = "draft"
        return "draft"
    await _store(session, item, result)
    problems = check_articles(text, result, source_url=item.url, published=item.published_at)
    item.check_issues = [{"kind": "article", "text": p, "where": ""} for p in problems]
    if problems:
        item.status = "held"
        return "held"
    if not settings.feed_auto_publish:
        return "review"
    item.status = "published"
    session.add(_event(item, "auto_published"))
    return "published"


async def _one(  # noqa: PLR0913 - one item of the run (one outcome per step)
    session: AsyncSession,
    item: FeedItem,
    adapter: NewsFeedAdapter,
    writer: FeedArticleWriter,
    settings: Settings,
    now: datetime,
) -> str:
    text = await _fetched(adapter, item)
    if text is None:
        return "held"
    try:
        result = await writer.write_article(text, source_url=item.url)
    except UNUSABLE as exc:
        return _unusable(item, exc)
    except AiUnavailableError as exc:
        session.add(_event(item, ATTEMPT, now, result="retry", reason=str(exc)[:300]))
        return "retry"
    return await _finish(session, item, text, result, settings)


def _count(run: ArticleRun, outcome: str) -> None:
    run.published += outcome == "published"
    run.held += outcome == "held"
    run.drafted += outcome == "draft"
    run.retry += outcome == "retry"


async def _collected(  # noqa: PLR0913 - one batch answer with the run's tools
    session: AsyncSession,
    item: FeedItem,
    answer: BatchResult | None,
    adapter: NewsFeedAdapter,
    writer: FeedArticleWriter,
    settings: Settings,
    now: datetime,
) -> str:
    """One item's batch answer to its outcome. Not succeeded: the item waits again (a batch
    error or expiry is not billed). Refused: asked once more directly, with the fallback."""
    if answer is None or answer.kind != "succeeded" or answer.message is None:
        return "retry"
    try:
        result = article_from_message(answer.message)
    except AiRefusedError:
        outcome = await _one(session, item, adapter, writer, settings, now)
        if outcome != "retry":
            session.add(_event(item, ATTEMPT, now, result=outcome))
        return f"refused:{outcome}"
    except UNUSABLE as exc:
        return _unusable(item, exc)
    text = await _fetched(adapter, item)
    if text is None:
        return "held"
    return await _finish(session, item, text, result, settings)


async def _collect(  # noqa: PLR0913 - the run's tools
    session: AsyncSession,
    adapter: NewsFeedAdapter,
    writer: BatchArticleWriter,
    settings: Settings,
    now: datetime,
    run: ArticleRun,
) -> set[uuid.UUID]:
    """Collect the ended batches; the ids of items still in a processing batch."""
    still: set[uuid.UUID] = set()
    for batch_id, ids in (await _open_batches(session, now)).items():
        try:
            answers = await writer.batch_results(batch_id)
        except AiUnavailableError:
            answers = None  # not reachable now: collected on a later run
        if answers is None:
            still.update(ids)
            run.pending += len(ids)
            continue
        for item in await session.scalars(select(FeedItem).where(FeedItem.id.in_(ids))):
            if item.status != "in_review":  # changed by a person meanwhile: answer unused
                session.add(_event(item, ATTEMPT, now, result="skipped", batch=batch_id))
                continue
            answer = answers.get(item.id.hex)
            outcome = await _collected(session, item, answer, adapter, writer, settings, now)
            if outcome.startswith("refused:"):
                session.add(_event(item, ATTEMPT, now, result="refused", batch=batch_id))
                _count(run, outcome.removeprefix("refused:"))
            elif outcome == "retry":
                reason = f"batch {answer.kind}: {answer.error}" if answer else "batch: no result"
                session.add(
                    _event(item, ATTEMPT, now, result="retry", batch=batch_id, reason=reason[:300])
                )
                _count(run, outcome)
            else:
                session.add(_event(item, ATTEMPT, now, result=outcome, batch=batch_id))
                _count(run, outcome)
            await session.flush()
    return still


async def _submit(  # noqa: PLR0913 - the run's tools
    session: AsyncSession,
    items: Sequence[FeedItem],
    adapter: NewsFeedAdapter,
    writer: BatchArticleWriter,
    now: datetime,
    run: ArticleRun,
) -> None:
    """The waiting items' requests as one Message Batch (pages that cannot be read are held)."""
    requests: list[tuple[str, dict[str, Any]]] = []
    sent: list[FeedItem] = []
    for item in items:
        text = await _fetched(adapter, item)
        if text is None:
            session.add(_event(item, ATTEMPT, now, result="held"))
            run.held += 1
            continue
        requests.append((item.id.hex, writer.article_request(text, source_url=item.url)))
        sent.append(item)
    if not requests:
        return
    try:
        batch_id = await writer.submit_batch(requests)
    except AiUnavailableError as exc:
        for item in sent:
            session.add(_event(item, ATTEMPT, now, result="retry", reason=str(exc)[:300]))
        run.retry += len(sent)
        return
    session.add_all(_event(item, SUBMIT, now, batch=batch_id) for item in sent)
    run.submitted += len(sent)


async def _drop_duplicates(  # noqa: PLR0913 - the run's tools
    session: AsyncSession,
    items: Sequence[FeedItem],
    check: DuplicateCheck,
    now: datetime,
    in_flight: Collection[uuid.UUID],
    run: ArticleRun,
) -> list[FeedItem]:
    """The items to write: a headline that repeats a recent report is drafted without a page
    fetch or writer call (not counted against FEED_AI_DAILY_ITEMS); an unsure answer or a
    model error keeps it."""
    reports = await recent_reports(session, now, in_flight, written=ATTEMPT)
    kept: list[FeedItem] = []
    for item in items:
        text = await topic_text(session, item)
        found = similar(text, reports) if text is not None else []
        index = None
        if text is not None and found:
            try:
                index = await check.same_story(text, found)
            except AiUnavailableError:
                run.duplicate_errors += 1
        if text is None or index is None or not 0 <= index < len(found):
            kept.append(item)
            if text is not None:
                reports.insert(0, text)  # a later headline of this run may repeat it
            continue
        match = found[index].title
        item.status = "draft"
        session.add(_event(item, DUPLICATE, now, match=match[:300], candidates=len(found)))
        session.add(
            _event(
                item, ATTEMPT, now, result="draft", reason=f"{PREFILTER}duplicate: {match}"[:300]
            )
        )
        run.duplicates += 1
    await session.flush()
    return kept


async def write_news_articles(  # noqa: PLR0913 - the run with its clock and optional filter
    session: AsyncSession,
    adapter: NewsFeedAdapter,
    writer: FeedArticleWriter | None,
    settings: Settings,
    now: datetime,
    prefilter: HeadlineFilter | None = None,
    dedup: DuplicateCheck | None = None,
    spent: list[Usage] | None = None,
) -> ArticleRun:
    """With `prefilter` (Q150) the headlines are judged first and only kept ones are written;
    with `dedup` a repeat of a recent report is not written again. A writer that can batch
    collects ended batches first and, with FEED_AI_BATCH, submits. `spent` (the client's
    billed answers) is saved and kept within FEED_AI_NEWS_MONTHLY_BUDGET_USD (feed/spend.py)."""
    run = ArticleRun()
    if writer is None:
        run.skipped_reason = "FEED_AI_API_KEY is not set"
        return run
    await save_spend(session, spent, now)
    budget_left = not over_budget(settings, await month_spend(session, now))
    if prefilter is not None and budget_left:
        await _prefilter(session, prefilter, settings, now, run.filter)
    open_items: set[uuid.UUID] = set()
    if isinstance(writer, BatchArticleWriter):
        # Answers already paid for are collected even when the budget is used up.
        open_items = await _collect(session, adapter, writer, settings, now, run)
    await save_spend(session, spent, now)
    if not _writing_run(settings, now):
        run.skipped_reason = "not a writing hour (FEED_AI_WRITE_HOURS_UTC)"
        return run
    room = settings.feed_ai_daily_items - await _calls_today(session, now)
    if room <= 0:
        run.skipped_reason = "daily AI limit reached"
        return run
    allowed = await articles_allowed(session, settings, now, run.pending)
    if allowed is not None and allowed <= 0:
        run.skipped_reason = "monthly AI budget reached"
        return run
    room = room if allowed is None else min(room, allowed)
    waiting = await _waiting(
        session,
        room,
        relevant_only=prefilter is not None,
        exclude=open_items,
        since=_oldest(settings, now),
    )
    if dedup is not None:
        waiting = await _drop_duplicates(session, waiting, dedup, now, open_items, run)
    if settings.feed_ai_batch and isinstance(writer, BatchArticleWriter):
        await _submit(session, waiting, adapter, writer, now, run)
        await save_spend(session, spent, now)
        return run
    for item in waiting:
        outcome = await _one(session, item, adapter, writer, settings, now)
        if outcome != "retry":
            session.add(_event(item, ATTEMPT, now, result=outcome))
        _count(run, outcome)
        await session.flush()
    await save_spend(session, spent, now)
    return run


async def _saved_articles(session: AsyncSession, item: FeedItem) -> ArticleSet | None:
    """The article set the writer produced for a held item, as saved; None without one."""
    rows = await session.scalars(select(FeedItemI18n).where(FeedItemI18n.item_id == item.id))
    langs = {r.lang: r.article for r in rows if r.article}
    try:
        return parse_articles({"relevant": True, "political": False, "lang": langs})
    except ArticleError:
        return None


async def recheck_held_articles(
    session: AsyncSession, adapter: NewsFeedAdapter, settings: Settings
) -> ArticleRun:
    """Owner 2026-11-09: check the held news articles again with the current checks (e.g. after
    the check learned number words) and publish those that now pass. The saved article is used
    as it is (no model call, no cost); its page is fetched again because the text is never
    stored. Items held before an article existed (page not readable) are left as they are."""
    run = ArticleRun()
    held = await session.scalars(
        select(FeedItem)
        .where(FeedItem.type == "news", FeedItem.status == "held")
        .order_by(FeedItem.published_at.desc())
    )
    for item in list(held):
        articles = await _saved_articles(session, item)
        if articles is None:
            continue
        try:
            data = await _page(adapter, item.url)
        except FetchFailedError as exc:
            session.add(_event(item, RECHECK, result="retry", reason=exc.reason[:300]))
            run.retry += 1
            continue
        item.raw_hash, item.raw_bytes = hashlib.sha256(data).hexdigest(), len(data)
        await _store(session, item, articles)  # saved links in their canonical form
        problems = check_articles(
            html_text(data), articles, source_url=item.url, published=item.published_at
        )
        item.check_issues = [{"kind": "article", "text": p, "where": ""} for p in problems]
        if problems:
            outcome = "held"
        elif settings.feed_auto_publish:
            item.status, outcome = "published", "published"
            session.add(_event(item, "auto_published"))
        else:
            item.status, outcome = "in_review", "review"
        session.add(_event(item, RECHECK, result=outcome))
        run.published += outcome == "published"
        run.held += outcome == "held"
        await session.flush()
    return run
