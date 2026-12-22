"""News AI monthly budget (owner 2026-12-22: "महिन्याचे जास्तीत जास्त $10").

Every answer of the news job's AI client (`AnthropicFeedAi.spent`: the API's own `usage`
tokens, priced with `ai.PRICES`) is saved as a `feed_ai_spend` row. Before the article step
sends articles, the month's spend (UTC calendar month) plus the expected cost of the articles
still in an open batch is compared with FEED_AI_NEWS_MONTHLY_BUDGET_USD: only as many articles
are sent as fit. An article's expected cost is the dearest article answer of the month, or
FEED_AI_ARTICLE_RESERVE_USD before the first one.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bagmitra_api.core.settings import Settings
from bagmitra_api.feed.ai import Usage
from bagmitra_api.feed.models import FeedAiSpend

JOB = "news"
ARTICLE = "article"


def month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def save_spend(session: AsyncSession, spent: list[Usage] | None, now: datetime) -> None:
    """Saves (and empties) the client's list of billed answers."""
    if not spent:
        return
    session.add_all(
        FeedAiSpend(
            id=uuid.uuid4(),
            job=JOB,
            purpose=u.purpose[:16],
            model=u.model[:64],
            input_tokens=u.input_tokens + u.cache_write_tokens + u.cache_read_tokens,
            output_tokens=u.output_tokens,
            batch=u.batch,
            usd=u.usd,
            created_at=now,
        )
        for u in spent
    )
    spent.clear()
    await session.flush()


async def month_spend(session: AsyncSession, now: datetime) -> float:
    total = await session.scalar(
        select(func.coalesce(func.sum(FeedAiSpend.usd), 0.0)).where(
            FeedAiSpend.job == JOB, FeedAiSpend.created_at >= month_start(now)
        )
    )
    return float(total or 0.0)


async def article_cost(session: AsyncSession, settings: Settings, now: datetime) -> float:
    """The expected cost of one article: the dearest article answer this month, else the
    configured reserve."""
    dearest = await session.scalar(
        select(func.max(FeedAiSpend.usd)).where(
            FeedAiSpend.job == JOB,
            FeedAiSpend.purpose == ARTICLE,
            FeedAiSpend.created_at >= month_start(now),
        )
    )
    return float(dearest) if dearest else settings.feed_ai_article_reserve_usd


def over_budget(settings: Settings, spent: float) -> bool:
    budget = settings.feed_ai_news_monthly_budget_usd
    return budget > 0 and spent >= budget


async def articles_allowed(
    session: AsyncSession, settings: Settings, now: datetime, pending: int
) -> int | None:
    """How many more articles fit in the month's budget; None = no budget set."""
    budget = settings.feed_ai_news_monthly_budget_usd
    if budget <= 0:
        return None
    cost = await article_cost(session, settings, now)
    left = budget - await month_spend(session, now) - pending * cost
    return max(0, math.floor(left / cost)) if cost > 0 else None
