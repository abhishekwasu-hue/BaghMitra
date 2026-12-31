"""Per-owner advisory locks (Postgres; a no-op on SQLite, which runs one writer at a time)."""

from __future__ import annotations

import uuid
from typing import Final

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Lock classes (first key of pg_advisory_xact_lock); the sync engine uses its own class.
PHOTO_ANALYSIS_LOCK: Final = 0x50484F54  # "PHOT"
BILL_READ_LOCK: Final = 0x42494C4C  # "BILL"


async def lock_owner(session: AsyncSession, lock_class: int, owner_id: uuid.UUID) -> None:
    """Waits for, then holds until the transaction ends, the owner's lock of `lock_class`.

    Used so a daily limit check, the paid AI call and the row that counts it run one at a
    time per owner: parallel requests otherwise all see the old count. A key collision only
    makes two owners queue."""
    if session.get_bind().dialect.name != "postgresql":
        return
    key = int.from_bytes(owner_id.bytes[:4], "big", signed=True)
    await session.execute(
        text("SELECT pg_advisory_xact_lock(:cls, :key)"), {"cls": lock_class, "key": key}
    )
