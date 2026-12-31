from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import ValidationError

from bagmitra_api.core.settings import Settings
from bagmitra_api.main import create_app
from tests.conftest import JWT_SECRET

MR_SECTIONS = [
    "mr-collect",
    "mr-where",
    "mr-share",
    "mr-keep",
    "mr-rights",
    "mr-delete",
    "mr-children",
    "mr-security",
    "mr-ai",
    "mr-changes",
    "mr-contact",
]
EN_SECTIONS = [s.replace("mr-", "en-") for s in MR_SECTIONS]
THIRD_PARTIES = ["Supabase", "Google", "Open-Meteo", "data.gov.in", "Anthropic", "Sentry"]

# Values that must never reach a public page.
SECRETS = {
    "database_url": "postgresql+asyncpg://postgres:db-pass-XYZ123@db.refabc.supabase.co:5432/x",
    "supabase_jwks_url": "https://refabc.supabase.co/auth/v1/.well-known/jwks.json",
    "entitlement_signing_key": "ent-signing-key-QWE987",
    "market_api_key": "market-key-ASD456",
    "weather_api_key": "weather-key-ZXC321",
    "feed_ai_api_key": "feed-ai-key-RTY654",
    "photo_storage_url": "https://refabc.supabase.co",
    "photo_storage_service_key": "photo-service-key-FGH852",
    "sentry_dsn": "https://sentrykey@o1.ingest.sentry.io/42",
}


async def _client(settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_app(settings))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def pages(settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    async for c in _client(settings):
        yield c


async def test_home_page_is_html_and_links_to_privacy(pages: httpx.AsyncClient) -> None:
    resp = await pages.get("/")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert "बागमित्र" in resp.text
    assert "BaagMitra" in resp.text
    assert 'href="/privacy#mr"' in resp.text
    assert 'href="/privacy?lang=en"' in resp.text


async def test_privacy_page_has_both_languages_and_every_section(
    pages: httpx.AsyncClient,
) -> None:
    resp = await pages.get("/privacy")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    body = resp.text
    assert '<section id="mr" lang="mr">' in body
    assert '<section id="en" lang="en">' in body
    assert body.index('id="mr"') < body.index('id="en"')
    for anchor in MR_SECTIONS + EN_SECTIONS:
        assert f'id="{anchor}"' in body, anchor
    for name in THIRD_PARTIES:
        assert name in body, name
    assert "३० दिवसांत" in body
    assert "within 30 days" in body
    assert "Last updated" in body
    assert "शेवटचा बदल" in body


async def test_privacy_page_matches_the_code(pages: httpx.AsyncClient) -> None:
    """P-1..P-7: the statements the audit found untrue now match what the code does."""
    body = (await pages.get("/privacy")).text
    # P-5 / OPS-01: no IP in logs, logs capped.
    assert "address (IP)" not in body
    assert "पत्ता (IP)" not in body
    assert "They do not contain your IP address" in body
    assert "IP पत्ता, query आणि नोंदींचा मजकूर log मध्ये नसतो" in body
    # P-3 / S-10: deletion inside the app; P-2 / S-9: no Android backup; OPS-06: 14 days.
    assert "Delete my account and data" in body
    assert "माझे खाते आणि माहिती काढून टाका" in body
    assert "not included in Android" in body
    assert "kept for 14 days" in body
    assert "१४ दिवस ठेवला जातो" in body
    # P-7 / S-07: rejected changes are not kept in full.
    assert "only a fingerprint (hash)" in body
    # LD-09: the sync history's contents are erased after the configured days.
    assert "erased after 90 days" in body
    assert "९० दिवसांनंतर पुसला जातो" in body
    # P-6: both link lifetimes.
    assert "within two hours" in body
    # P-1 / S-02: the Data API is closed.
    assert "closed to app sign-ins" in body
    assert "by database row-level security" not in body


async def test_privacy_page_says_once_what_the_app_no_longer_repeats(
    pages: httpx.AsyncClient,
) -> None:
    """Owner 2026-11-13: the app stopped repeating "saved on the phone, sent later" lines on
    its screens; the privacy page says it once (docs/design/reassurance-audit.md)."""
    body = " ".join((await pages.get("/privacy")).text.split())
    assert "आधी तुमच्या फोनवर (ॲप ऑफलाइन चालते); इंटरनेट मिळाल्यावर ॲप नोंदी आपोआप" in body
    assert "First on your phone (the app works offline); the app sends your records" in body
    assert "योजनेच्या कागदपत्रांच्या खुणा फक्त फोनवरच राहतात" in body
    assert "the scheme document ticks stay on your phone only" in body
    assert "is not stored anywhere" in body


async def test_privacy_page_covers_crop_photo_analysis() -> None:
    """Q135: one-time consent at signup; AI analysis; kept PHOTO_AI_RETENTION_DAYS; deletable."""
    cfg = Settings(
        environment="test",
        database_url="sqlite+aiosqlite://",
        supabase_jwt_secret=JWT_SECRET,
        photo_ai_retention_days=400,
    )
    async for client in _client(cfg):
        body = (await client.get("/privacy")).text
    assert "then an AI service (Anthropic) analyses it" in body
    assert "AI सेवा (Anthropic) तो फोटो तपासते" in body
    assert "kept for 400 days from the analysis" in body
    assert "तपासणीपासून ४०० दिवस ठेवले" in body
    assert "Delete this photo" in body
    assert "हा फोटो हटवा' बटणाने फोटो पुसता" in body
    assert "not asked again for each photo" in body
    assert "प्रत्येक फोटोसाठी" in body
    assert "(EXIF) are removed first" in body


async def test_privacy_page_covers_bill_reading() -> None:
    """Q136: a bill photo is sent to Anthropic only to read it and is not kept on the server."""
    cfg = Settings(
        environment="test", database_url="sqlite+aiosqlite://", supabase_jwt_secret=JWT_SECRET
    )
    async for client in _client(cfg):
        body = (await client.get("/privacy")).text
    assert "sent to an AI service (Anthropic) only to read the bill" in body
    assert "sent for reading and what is read from it are not kept on the server" in body
    assert "बिल वाचण्यासाठी तो AI सेवेकडे (Anthropic) जातो" in body
    assert "सर्व्हरवर ठेवली जात नाही" in body
    # The bill photo kept with a record follows the scouting photo backup (Q136, app PR).
    assert "bill photos kept with a spray record or an expense" in body
    assert "is backed up only when photo\nbackup is on" in body
    assert "a\nbacked-up copy is erased with the account" in body
    assert "बिलांचे फोटो" in body
    assert "फक्त फोटो बॅकअप चालू असल्यास" in body
    assert "bill photos sent to be read (without EXIF)" in body
    assert "Your signup consent covers this.</li>" in body


async def test_privacy_page_says_ai_text_can_be_wrong(pages: httpx.AsyncClient) -> None:
    """Owner 2026-11-14: news, articles and knowledge articles are written with AI help; AI
    can be wrong; check the official GR / portal or an expert before acting (mr and en)."""
    body = " ".join((await pages.get("/privacy")).text.split())
    assert "AI ने लिहिलेली माहिती</h2>" in body
    assert "या ॲपमधील बातम्या, लेख आणि ज्ञान लेख AI च्या मदतीने लिहिलेले आहेत. AI चूक करू शकते." in body
    assert "या माहितीतील चुकीमुळे झालेल्या नुकसानीस BaagMitra जबाबदार राहणार नाही." in body
    assert "AI-written information</h2>" in body
    assert (
        "news, articles and knowledge articles in this app are written with the help of AI" in body
    )
    assert "AI can make mistakes." in body
    assert (
        "BaagMitra is not responsible for any loss caused by a mistake in this information." in body
    )
    assert body.index('id="mr-ai"') < body.index('id="mr-changes"')
    assert body.index('id="en-ai"') < body.index('id="en-changes"')


async def test_privacy_page_covers_reactions(pages: httpx.AsyncClient) -> None:
    """Q146: reactions are stored per user, used only as totals and erased with the account."""
    body = (await pages.get("/privacy")).text
    assert "The reaction you give after reading an article or an answer" in body
    assert (
        "only the totals are used, who chose what is never shown. Erased\nwith the account." in body
    )
    assert "वाचून तुम्ही दिलेला प्रतिसाद" in body
    assert "खाते काढल्यावर पुसला जातो." in body


@pytest.mark.parametrize(("lang", "present", "absent"), [("en", "en", "mr"), ("mr", "mr", "en")])
async def test_privacy_page_one_language(
    pages: httpx.AsyncClient, lang: str, present: str, absent: str
) -> None:
    resp = await pages.get("/privacy", params={"lang": lang})
    assert resp.status_code == 200
    assert f'<section id="{present}"' in resp.text
    assert f'<section id="{absent}"' not in resp.text
    assert f'<html lang="{lang}">' in resp.text


async def test_unknown_language_shows_both(pages: httpx.AsyncClient) -> None:
    resp = await pages.get("/privacy", params={"lang": "hi"})
    assert resp.status_code == 200
    assert '<section id="mr"' in resp.text
    assert '<section id="en"' in resp.text


async def test_contact_fallback_when_email_unset(pages: httpx.AsyncClient) -> None:
    body = (await pages.get("/privacy")).text
    assert "mailto:" not in body
    assert "not published here yet" in body
    assert "अजून इथे प्रसिद्ध केलेला नाही" in body


async def test_contact_email_from_setting_and_no_other_env_values() -> None:
    settings = Settings(
        environment="test",
        database_url=SECRETS["database_url"],
        supabase_jwt_secret=JWT_SECRET,
        supabase_jwks_url=SECRETS["supabase_jwks_url"],
        entitlement_signing_key=SECRETS["entitlement_signing_key"],
        market_api_key=SECRETS["market_api_key"],
        weather_api_key=SECRETS["weather_api_key"],
        feed_ai_api_key=SECRETS["feed_ai_api_key"],
        photo_storage_url=SECRETS["photo_storage_url"],
        photo_storage_service_key=SECRETS["photo_storage_service_key"],
        sentry_dsn=None,
        privacy_contact_email="privacy@example.org",
        log_level="WARNING",
    )
    async for c in _client(settings):
        texts = [(await c.get(path)).text for path in ("/", "/privacy", "/privacy?lang=en")]
    privacy_body = texts[1]
    assert 'href="mailto:privacy@example.org"' in privacy_body
    assert "not published here yet" not in privacy_body
    for text in texts:
        for value in [*SECRETS.values(), JWT_SECRET, "refabc"]:
            assert value not in text


async def test_pages_need_no_auth_load_nothing_and_skip_openapi(pages: httpx.AsyncClient) -> None:
    for path in ("/", "/privacy"):
        resp = await pages.get(path)
        assert resp.status_code == 200
        assert "<script" not in resp.text
        assert "src=" not in resp.text
        assert "http://" not in resp.text
        assert "https://" not in resp.text
        assert "default-src 'none'" in resp.headers["content-security-policy"]
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["x-request-id"]
        # Raised from 30 000 for the crop photo analysis text (Q135; Marathi is 3 bytes a letter),
        # to 35 000 for the reactions line (Q146), and to 37 000 for the owner's AI-text
        # section (2026-11-14, his Marathi words kept as given), and to 38 000 for the company
        # that runs BaagMitra (2026-12-10, Q166), and to 48 000 for the market link and
        # feedback sections (audit 2026-12-31: the policy must name what the Data safety form
        # declares).
        assert len(resp.content) < 48_000
        head = await pages.head(path)
        assert head.status_code == 200
    spec = (await pages.get("/openapi.json")).json()
    assert "/" not in spec["paths"]
    assert "/privacy" not in spec["paths"]


async def test_cors_headers_still_applied(settings: Settings) -> None:
    settings.cors_origins = ["https://admin.example.org"]
    async for c in _client(settings):
        resp = await c.get("/privacy", headers={"Origin": "https://admin.example.org"})
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == "https://admin.example.org"


def test_contact_email_setting_rejects_markup() -> None:
    with pytest.raises(ValidationError):
        Settings(privacy_contact_email='<b>x</b>@example.org"')
    assert Settings(privacy_contact_email="  a@b.in ").privacy_contact_email == "a@b.in"


async def test_pages_name_the_company_that_runs_baagmitra(pages: httpx.AsyncClient) -> None:
    """Owner 2026-12-10: the company is the owner and the Data Fiduciary (Q166)."""
    for path in ("/", "/privacy"):
        body = (await pages.get(path)).text
        assert "NORTHBOUND TECHNOLOGIES PRIVATE LIMITED" in body, path
        assert "U62013ME2026PTC477968" in body, path
    privacy_body = (await pages.get("/privacy")).text
    assert "Data Fiduciary" in privacy_body
    assert "डेटा फिड्युशियरी" in privacy_body
    # The registered address exactly as on the Certificate of Incorporation (owner 2026-12-10).
    address = (
        "CO SHRI SHANKARRAO BHIMR, RAO GAIGOLE CHAKRADHAR NA, Paratwada, Paratwada, "
        "Amravati- 444805, Maharashtra"
    )
    assert privacy_body.count(address) == 2
    # Tax numbers are not published.
    for value in ("AAMCN3901C", "NGPN07547B"):
        assert value not in privacy_body


async def test_privacy_page_names_the_grievance_officer_when_set(settings: Settings) -> None:
    """Owner 2026-12-10: the grievance officer and number are set on the server (Q166)."""
    async for c in _client(settings):
        unset = (await c.get("/privacy")).text
    assert "तक्रार अधिकारी" not in unset
    assert "Grievance Officer" not in unset
    settings.market_link_grievance_name = "शरयू <b>गायगोले</b>"
    settings.market_link_grievance_contact = "8652091107"
    async for c in _client(settings):
        body = (await c.get("/privacy")).text
    assert "तक्रार अधिकारी: शरयू &lt;b&gt;गायगोले&lt;/b&gt;, संपर्क: 8652091107" in body
    assert "Grievance Officer: शरयू &lt;b&gt;गायगोले&lt;/b&gt;, contact: 8652091107" in body


async def test_privacy_page_covers_the_market_link_and_feedback() -> None:
    """Audit 2026-12-31: the market link is on in production (Q117) and in-app feedback is
    declared in the Data safety form, so the policy names both, in both languages, with the
    erase delay from MARKET_LINK_ERASE_AFTER_DAYS and what is kept after deletion (Q68, Q116)."""
    cfg = Settings(
        environment="test",
        database_url="sqlite+aiosqlite://",
        supabase_jwt_secret=JWT_SECRET,
        market_link_erase_after_days=90,
    )
    async for client in _client(cfg):
        body = (await client.get("/privacy")).text
    flat = " ".join(body.split())
    for text in (
        "Market link (selling your harvest; only if you use it)",
        "never your phone, village, plot or GPS",
        "sees your name, profile phone, village, taluka, district, plot name",
        "one precise GPS reading at registration, to prevent fraud",
        "erased after 90 days",
        "the fingerprint of your phone's push token, and season package payment records",
        "Other BaagMitra users",
        '"Give feedback": only when you tap Send',
        "बाजार जोडणी (माल विक्री; वापरल्यासच)",
        "फोन, गाव, बाग किंवा GPS दिसत नाही",
        "९० दिवसांनंतर पुसली जाते",
        "हंगाम पॅकेज देयकांच्या नोंदी",
        '"अभिप्राय द्या"',
    ):
        assert text in flat, text
    # The old claims that contradicted the market link are gone.
    assert "Read once, only when you mark a plot location" not in flat
