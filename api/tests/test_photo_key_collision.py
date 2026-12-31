"""A scouting record cannot reuse a market lot photo's id to get a signed upload URL for
that lot photo's storage key (both are `<owner>/<id>.jpg`): a published lot photo would be
replaced by an unchecked file with its EXIF kept (spec v1.5 §4B)."""

from __future__ import annotations

import uuid
from typing import Any

from tests.test_market_lots_sync import LOTS, StoringStorage, draft, headers, ml, storage
from tests.test_plots_sync import plot_mutation, push
from tests.test_scouting_sync import scouting

__all__ = ["ml", "storage"]


async def test_scouting_upload_url_refused_for_a_lot_photo_id(
    ml: Any, storage: StoringStorage
) -> None:
    grower = uuid.uuid4()
    h = headers(grower)
    lot_id, photos = await draft(ml, h, grower)
    assert (await ml.post(f"{LOTS}/{lot_id}/publish", headers=h)).status_code == 200
    plot_id = uuid.uuid4()
    await push(ml, h, plot_mutation(plot_id), scouting(plot_id, entity_id=photos[0]))
    calls = len(storage.calls)
    r = await ml.post(
        f"/v1/scouting/{photos[0]}/photo-upload-url",
        headers=h,
        json={"content_type": "image/jpeg", "size_bytes": 1000},
    )
    assert r.status_code == 404, r.text
    assert r.json()["error"]["code"] == "scouting_record_not_found"
    assert len(storage.calls) == calls, "nothing was signed"
