from __future__ import annotations

from datetime import date
from typing import Any

import httpx
import pytest

from bagmitra_api.core.settings import Settings
from bagmitra_api.market.agmarknet import (
    PAGE_LIMIT,
    REASON_BAD_RESPONSE,
    REASON_NOT_CONFIGURED,
    REASON_UNREACHABLE,
    AgmarknetClient,
    MandiPrice,
    MarketUnavailableError,
    parse_records,
)

# Shape of a data.gov.in "current daily price" response (values made up by hand).
SAMPLE: dict[str, Any] = {
    "status": "ok",
    "total": 2,
    "records": [
        {
            "state": "Maharashtra",
            "district": "Nagpur",
            "market": "Kalamna",
            "commodity": "Orange",
            "variety": "Nagpuri",
            "grade": "FAQ",
            "arrival_date": "24/10/2026",
            "min_price": "2500",
            "max_price": "4200",
            "modal_price": "3600",
        },
        {
            "state": "Maharashtra",
            "district": "Amravati",
            "market": "Warud",
            "commodity": "Orange",
            "variety": "Other",
            "grade": "",
            "arrival_date": "24/10/2026",
            "min_price": "NR",
            "max_price": "4000",
            "modal_price": "3300",
        },
    ],
}


def test_parse_records_reads_rupees_per_quintal_and_skips_unusable_rows() -> None:
    prices = parse_records(SAMPLE)
    assert prices == [
        MandiPrice(
            market="Kalamna",
            state="Maharashtra",
            district="Nagpur",
            commodity="Orange",
            variety="Nagpuri",
            grade="FAQ",
            day=date(2026, 10, 24),
            min_rs_per_quintal=2500,
            max_rs_per_quintal=4200,
            modal_rs_per_quintal=3600,
        ),
        MandiPrice(
            market="Warud",
            state="Maharashtra",
            district="Amravati",
            commodity="Orange",
            variety="Other",
            grade=None,
            day=date(2026, 10, 24),
            min_rs_per_quintal=None,
            max_rs_per_quintal=4000,
            modal_rs_per_quintal=3300,
        ),
    ]
    no_modal = {"records": [{**SAMPLE["records"][0], "modal_price": ""}]}
    assert parse_records(no_modal) == []
    with pytest.raises(MarketUnavailableError, match="records") as bad:
        parse_records({"status": "error", "message": "bad key"})
    assert bad.value.code == REASON_BAD_RESPONSE


async def test_client_filters_by_state_commodity_and_market_with_key() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=SAMPLE)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = AgmarknetClient(
            http, base_url="https://example.test", resource_id="res-1", api_key="k1"
        )
        prices = await client.prices(state="Maharashtra", commodity="Orange", market="Kalamna")

    assert len(prices) == 2
    q = seen[0].url.params
    assert seen[0].url.path == "/resource/res-1"
    assert q["api-key"] == "k1"
    assert q["format"] == "json"
    assert q["filters[state]"] == "Maharashtra"
    assert q["filters[commodity]"] == "Orange"
    assert q["filters[market]"] == "Kalamna"


async def test_client_needs_a_key_and_reports_failures() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("api-key") == "down":
            raise httpx.ConnectError("down", request=request)
        return httpx.Response(403, json={"status": "error"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        no_key = AgmarknetClient(http, base_url="https://x.test", resource_id="r", api_key="")
        with pytest.raises(MarketUnavailableError, match="API key") as no_key_err:
            await no_key.prices(commodity="Orange")
        assert no_key_err.value.code == REASON_NOT_CONFIGURED
        bad = AgmarknetClient(http, base_url="https://x.test", resource_id="r", api_key="k")
        with pytest.raises(MarketUnavailableError, match="403"):
            await bad.prices(commodity="Orange")
        down = AgmarknetClient(http, base_url="https://x.test", resource_id="r", api_key="down")
        with pytest.raises(MarketUnavailableError, match="down") as down_err:
            await down.prices(commodity="Orange")
        assert down_err.value.code == REASON_UNREACHABLE


def test_settings_name_the_markets_and_crop_commodities_as_config() -> None:
    s = Settings()
    assert s.market_api_key.get_secret_value() == ""
    assert s.market_state == "", "all India by default"
    assert "Kalamna" in s.market_local_markets
    assert "Azadpur" in s.market_major_markets
    assert s.market_commodities["santra"] == ["Orange"]


async def test_client_pulls_all_india_by_default_and_pages_until_a_short_page() -> None:
    offsets: list[str] = []
    row = SAMPLE["records"][0]

    def handler(request: httpx.Request) -> httpx.Response:
        assert "filters[state]" not in request.url.params
        offsets.append(request.url.params["offset"])
        full = int(request.url.params["offset"]) == 0
        return httpx.Response(200, json={"records": [row] * (PAGE_LIMIT if full else 3)})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = AgmarknetClient(http, base_url="https://x.test", resource_id="r", api_key="k")
        prices = await client.prices(commodity="Orange")
        capped = AgmarknetClient(
            http, base_url="https://x.test", resource_id="r", api_key="k", max_pages=1
        )
        assert len(await capped.prices(commodity="Orange")) == PAGE_LIMIT

    assert len(prices) == PAGE_LIMIT + 3
    assert offsets == ["0", str(PAGE_LIMIT), "0"]


async def test_client_keeps_only_the_exact_commodity() -> None:
    # data.gov.in matches the filter as free text: "Mousambi(Sweet Lime)" also returned
    # "Sweet Pumpkin" rows on the live pull (2026-11-07).
    base = SAMPLE["records"][0]
    rows = [
        {**base, "commodity": "Mousambi(Sweet Lime)"},
        {**base, "commodity": "Sweet Pumpkin"},
        {**base, "commodity": "mousambi(sweet lime) "},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"records": rows})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = AgmarknetClient(http, base_url="https://x.test", resource_id="r", api_key="k")
        prices = await client.prices(commodity="Mousambi(Sweet Lime)")

    assert len(prices) == 2
    assert all("pumpkin" not in p.commodity.lower() for p in prices)


def test_settings_price_the_owners_fruit_list() -> None:
    # Owner 2026-11-07: santra (default), mosambi and seven more fruits.
    assert set(Settings().market_commodities) == {
        "santra",
        "mosambi",
        "banana",
        "guava",
        "pomegranate",
        "grapes",
        "papaya",
        "lemon",
        "apple",
        # Field crops (Q164): the crop list's field crops.
        "cotton",
        "soybean",
        "tur",
        "gram",
        "moong",
        "urad",
        "mustard",
        "linseed",
        "bajra",
        "jowar",
        "wheat",
        "maize",
    }


def test_a_row_with_an_unreadable_date_is_skipped_not_fatal() -> None:
    """One badly dated row must not stop the scheduled pull (audit 2026-12-31)."""
    rows = [dict(SAMPLE["records"][0]), dict(SAMPLE["records"][0], arrival_date="2026-10-25")]
    prices = parse_records({"records": rows})
    assert [p.day for p in prices] == [date(2026, 10, 24)]


async def test_a_page_that_is_not_json_is_a_bad_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("api-key") == "list":
            return httpx.Response(200, json=["not", "an", "object"])
        return httpx.Response(200, text="<html>maintenance</html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        for key in ("html", "list"):
            client = AgmarknetClient(http, base_url="https://x.test", resource_id="r", api_key=key)
            with pytest.raises(MarketUnavailableError) as err:
                await client.prices(commodity="Orange")
            assert err.value.code == REASON_BAD_RESPONSE
