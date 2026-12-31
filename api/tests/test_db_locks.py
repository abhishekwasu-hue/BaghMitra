"""Per-owner advisory locks that serialise the paid AI calls behind their daily limits."""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import exc as sa_exc
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bagmitra_api.db.locks import BILL_READ_LOCK, PHOTO_ANALYSIS_LOCK, lock_owner


async def test_no_op_on_sqlite() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    async with async_sessionmaker(engine)() as session:
        await lock_owner(session, PHOTO_ANALYSIS_LOCK, uuid.uuid4())
    await engine.dispose()


@pytest.mark.postgres
@pytest.mark.skipif("POSTGRES_TEST_URL" not in os.environ, reason="needs POSTGRES_TEST_URL")
async def test_second_request_of_the_same_owner_waits_until_the_first_commits() -> None:
    engine = create_async_engine(os.environ["POSTGRES_TEST_URL"])
    make = async_sessionmaker(engine)
    owner, other = uuid.uuid4(), uuid.uuid4()
    async with make() as first, make() as second:
        await lock_owner(first, PHOTO_ANALYSIS_LOCK, owner)
        await second.execute(text("SET LOCAL lock_timeout = '200ms'"))
        # Another owner, or another lock class, does not wait.
        await lock_owner(second, PHOTO_ANALYSIS_LOCK, other)
        await lock_owner(second, BILL_READ_LOCK, owner)
        with pytest.raises(sa_exc.DBAPIError):
            await lock_owner(second, PHOTO_ANALYSIS_LOCK, owner)
        await second.rollback()
        await first.commit()
        await lock_owner(second, PHOTO_ANALYSIS_LOCK, owner)
        await second.commit()
    await engine.dispose()
