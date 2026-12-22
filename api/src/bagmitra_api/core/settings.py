"""Runtime configuration. Every value comes from the environment (or `.env`)."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_EMAIL = re.compile(r"[^@\s<>\"'&]+@[^@\s<>\"'&]+\.[^@\s<>\"'&]+")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../product.env"), extra="ignore")

    product_name: str = "BaagMitra"
    product_slug: str = "bagmitra"
    environment: Literal["local", "test", "staging", "production"] = "local"
    log_level: str = "INFO"

    database_url: str = "sqlite+aiosqlite:///./bagmitra-local.db"
    # Connection pool for PostgreSQL (audit OPS-10). Production reaches Supabase through the
    # Session pooler, where every open connection holds one of the project's pooler slots, and
    # the cron jobs (`docker compose exec`) open their own pool next to the API's. So the pool
    # stays small: at most db_pool_size + db_max_overflow connections per process. pre_ping
    # drops connections the pooler closed; recycle replaces them before an idle timeout does.
    # Ignored for SQLite (local runs and tests).
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    db_pool_recycle_seconds: int = Field(default=1800, ge=-1)
    db_pool_pre_ping: bool = True

    supabase_jwt_secret: SecretStr = Field(default=SecretStr(""))
    # Supabase signs tokens with asymmetric keys (ES256/RS256) published here, e.g.
    # https://<ref>.supabase.co/auth/v1/.well-known/jwks.json. Empty: only the shared secret.
    supabase_jwks_url: str = ""
    jwt_audience: str = "authenticated"
    # Clock skew allowed on the token's exp / nbf / iat checks (audit LG-04): a VPS clock a
    # few seconds behind Supabase must not turn a just-issued token into a 401. Small on
    # purpose: an expired token stays usable for at most this long.
    jwt_leeway_seconds: int = Field(default=30, ge=0, le=300)
    # Ed25519 seed (URL-safe base64) that signs entitlement snapshots; empty = unsigned (dev).
    entitlement_signing_key: SecretStr = Field(default=SecretStr(""))
    # Google Play subscriptions (addendum §7, runbook docs/runbooks/billing-play.md): one
    # product per role, `<prefix><role>`, each with one monthly base plan. Config, not code.
    play_package_name: str = ""
    play_product_prefix: str = "bagmitra_"
    play_base_plan_id: str = "monthly"
    # Service-account key file, base64 (secret store only); empty = Play not set up.
    play_service_account_b64: SecretStr = Field(default=SecretStr(""))
    play_api_base_url: str = "https://androidpublisher.googleapis.com"
    play_regions_version: str = "2022/02"
    play_timeout_seconds: float = Field(default=20.0, gt=0)
    # Purchase checks per user per hour (addendum §3 security checklist: rate limits on verify).
    billing_verify_rate_limit: int = Field(default=20, ge=1)
    # RTDN push (Pub/Sub): the OIDC audience set on the push subscription and the push service
    # account's email; empty audience = notifications not set up (answered 503).
    play_rtdn_audience: str = ""
    play_rtdn_pusher: str = ""
    google_oidc_certs_url: str = "https://www.googleapis.com/oauth2/v3/certs"

    cors_origins: list[str] = Field(default_factory=list)
    sentry_dsn: SecretStr | None = None

    # Request bodies (S-06): checked from Content-Length, and while streaming, before the body
    # is parsed; over the cap the API answers 413. Admin routes (feed documents up to 20 MB as
    # base64, KB CSV imports) get their own, larger cap.
    max_request_body_bytes: int = Field(default=3 * 1024 * 1024, ge=1024)
    max_admin_request_body_bytes: int = Field(default=40 * 1024 * 1024, ge=1024)

    sync_max_batch: int = 200
    # Sync payload caps (S-07), counted as compact UTF-8 JSON: one mutation over the first is
    # rejected as `payload_too_large`; a batch whose payloads add up to more than the second
    # is refused whole (413). Rejected payloads are stored only as a digest and a size.
    sync_max_payload_bytes: int = Field(default=64 * 1024, ge=256)
    sync_max_batch_payload_bytes: int = Field(default=2 * 1024 * 1024, ge=1024)
    # Rows per pull response; the phone keeps pulling from the returned cursor until empty.
    sync_pull_page_size: int = Field(default=500, ge=1)
    # Retention of the sync audit log (LD-09): the nightly job `bagmitra_api.sync.retention`
    # replaces the payload (farmer records, names, phone) of an applied or stale write older
    # than this with its {sha256, bytes} digest. The row stays (duplicate check, pull cursor);
    # the live records in the entity tables are not touched.
    sync_payload_retention_days: int = Field(default=90, ge=1)
    sync_retention_batch_size: int = Field(default=500, ge=1)

    # Weather (M4): free Open-Meteo endpoint by default; the commercial endpoint
    # (customer-api.open-meteo.com) needs WEATHER_API_KEY (OPEN_QUESTIONS Q25).
    weather_base_url: str = "https://api.open-meteo.com/v1"
    weather_api_key: SecretStr = Field(default=SecretStr(""))
    # Plots within one cell (lat/lon rounded to this many decimals, about 1 km) share a pull.
    weather_cell_decimals: int = 2
    weather_max_age_hours: int = 6
    weather_past_days: int = 7
    # Days pulled and served for the forecast screen (owner: 15 days, Q134; Open-Meteo's
    # limit is 16). The risk rules read only the first `weather_alert_forecast_days` of them.
    weather_forecast_days: int = Field(default=15, ge=1, le=16)
    weather_alert_forecast_days: int = Field(default=7, ge=0, le=16)
    # The current reading for the home header (Q140) is kept in memory per cell this long,
    # so growers on nearby plots share one provider call.
    weather_current_cache_minutes: int = Field(default=30, ge=1)

    # Market prices (M5): Agmarknet "current daily price" resource on data.gov.in. The key is
    # issued free on data.gov.in registration and stays out of git (OPEN_QUESTIONS Q26).
    market_api_base_url: str = "https://api.data.gov.in"
    market_resource_id: str = "9ef84268-d588-465a-a308-a864a43d0070"
    # "Variety-wise Daily Market Prices" archive: read only by the one-off history backfill
    # (market/backfill.py, OPEN_QUESTIONS Q130); same base URL and key.
    market_archive_resource_id: str = "35985678-0d79-46b4-9ed6-6f13308a1d24"
    market_api_key: SecretStr = Field(default=SecretStr(""))
    # Empty = all India (owner, 2026-10-26: prices from all major mandis in the country).
    market_state: str = ""
    market_max_pages: int = 20
    # APMCs near the santra belt (SPEC_v1 §2), shown first. Matched as whole words in the
    # Agmarknet mandi name; the Kalamna yard is Nagpur APMC and is printed "APMC Nagpur"
    # (live pull 2026-11-07), so "Nagpur" is listed with it.
    market_local_markets: list[str] = Field(
        default_factory=lambda: ["Kalamna", "Nagpur", "Warud", "Katol", "Morshi", "Amravati"]
    )
    # Big terminal markets shown next (OPEN_QUESTIONS Q27: spellings to confirm on the first
    # live pull). Every other reporting mandi is still listed after these.
    market_major_markets: list[str] = Field(
        default_factory=lambda: [
            "Azadpur",
            "Mumbai",
            "Pune",
            "Nagpur",
            "Bangalore",
            "Chennai",
            "Hyderabad",
            "Kolkata",
            "Ahmedabad",
            "Jaipur",
            "Lucknow",
            "Indore",
            "Bhopal",  # owner 2026-11-07
        ]
    )
    # Every mandi in these states counts as major too (owner 2026-11-07: "kerala, karnataka
    # येथील mandi"); matched against the state Agmarknet prints, ignoring case and spaces.
    market_major_states: list[str] = Field(default_factory=lambda: ["Kerala", "Karnataka"])
    # Stored prices count as current while the last successful scheduled pull (BG-04, cron
    # every 6 h: one missed run still stays inside) is younger than this.
    market_max_age_hours: int = 12
    # Per request to data.gov.in; one pull makes at most market_max_pages requests per commodity.
    market_timeout_seconds: float = Field(default=15.0, gt=0)
    # The 90-day archive (backfill, Q130) answers 1000-row pages more slowly than the daily feed.
    market_archive_timeout_seconds: float = Field(default=90.0, gt=0)
    # data.gov.in answers 502 to the default "python-httpx" User-Agent (seen from the VPS on
    # 2026-11-06; curl and other agents get 200 in under a second), so the pull names itself.
    market_user_agent: str = Field(
        default="BagMitra/1.0 (+https://bagmitra.aialgodesk.org)", min_length=1
    )
    market_window_days: int = 14
    # Our crop key -> Agmarknet commodity names.
    # Other fruits (owner 2026-11-07: prices for banana, guava, pomegranate, grapes, papaya,
    # lemon and apple; santra stays the default in the app). Names are Agmarknet commodity
    # names, matched exactly; "Banana" was seen on the live feed 2026-11-07, the others are
    # to be confirmed on a later pull (a wrong name only yields no rows, never other crops).
    market_commodities: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "santra": ["Orange"],
            "mosambi": ["Mousambi(Sweet Lime)"],
            "banana": ["Banana"],
            "guava": ["Guava"],
            "pomegranate": ["Pomegranate"],
            "grapes": ["Grapes"],
            "papaya": ["Papaya"],
            "lemon": ["Lemon"],
            "apple": ["Apple"],
            # Field crops (Q158 other crops, Q164): names as the Agmarknet feed prints them,
            # to be confirmed with `python -m bagmitra_api.market.list_commodities` on the VPS.
            "cotton": ["Cotton"],
            "soybean": ["Soyabean"],
            "tur": ["Arhar (Tur/Red Gram)(Whole)"],
            "gram": ["Bengal Gram(Gram)(Whole)"],
            "moong": ["Green Gram (Moong)(Whole)"],
            "urad": ["Black Gram (Urd Beans)(Whole)"],
            "mustard": ["Mustard"],
            "linseed": ["Linseed"],
            "bajra": ["Bajra(Pearl Millet/Cumbu)"],
            "jowar": ["Jowar(Sorghum)"],
            "wheat": ["Wheat"],
            "maize": ["Maize"],
        }
    )

    # Knowledge base (addendum v1.3 §5-§6): review validity and licence span limit.
    kb_review_months_default: int = 12
    kb_review_months_chemical: int = 6
    kb_max_verbatim_words: int = 12
    # Our crop key -> crop names as written on CIB&RC labels, and crop groups used by
    # gazette restrictions (OPEN_QUESTIONS Q15, owner-confirmed: orange = santra/mandarin,
    # sweet lime = mosambi; WP4 owner order: mosambi also = sweet orange). Acid lime / lemon
    # are other crops. Unmapped label names never match, so the gate stays closed.
    kb_crop_label_aliases: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "santra": ["citrus", "mandarin", "orange", "santra"],
            "mosambi": ["citrus", "sweet orange", "sweet lime", "mosambi"],
        }
    )
    # Reviewer roles accepted on a card review (addendum §6).
    kb_reviewer_roles: list[str] = Field(
        default_factory=lambda: ["agronomist", "plant_pathologist", "entomologist"]
    )
    kb_crop_groups: dict[str, list[str]] = Field(
        default_factory=lambda: {"santra": ["fruit_eaten_raw"], "mosambi": ["fruit_eaten_raw"]}
    )

    # Government feed (addendum v1.4). The AI summariser / classifier stays off unless
    # FEED_AI_API_KEY is set; the key is a secret and never leaves the environment.
    feed_ai_api_key: SecretStr = Field(default=SecretStr(""))
    feed_ai_base_url: str = "https://api.anthropic.com"
    feed_classify_model: str = "claude-haiku-5-5"
    feed_summarise_model: str = "claude-sonnet-5-5"
    feed_ai_max_tokens: int = 2000
    # Spec v1.6: one article set (mr / hi / en with sections, facts, charts) per news item.
    feed_article_max_tokens: int = 16000
    # Three languages with thinking take minutes; the HTTP read waits this long.
    feed_article_timeout_seconds: float = 300.0
    # At most this many article requests to the model per UTC day (cost bound).
    feed_ai_daily_items: int = Field(default=30, ge=0)
    # Owner 2026-12-14: news articles go through the Message Batches API (half the price);
    # a run submits the waiting items and a later run collects the answers (up to 24 h).
    # false = one direct call per item, answered in the same run.
    feed_ai_batch: bool = True
    # Q150: headline filter calls (FEED_CLASSIFY_MODEL, ~40 news headlines each) per UTC day
    # before the article writer; counted apart from FEED_AI_DAILY_ITEMS. Reached = the
    # unclassified headlines wait for the next day (none is written unclassified).
    feed_ai_filter_daily_calls: int = Field(default=50, ge=0)
    # Owner 2026-12-22: only big government decisions are written (the headline filter's
    # rules), the most important first; headlines older than this many days are neither
    # judged nor written.
    feed_ai_max_age_days: int = Field(default=3, ge=1)
    # Owner 2026-12-22: the UTC hours of the news runs that send articles (comma list, e.g.
    # "13" = once a day with the 13:23 UTC run); empty = every run. Batches are collected and
    # headlines judged in every run.
    feed_ai_write_hours_utc: str = Field(
        default="", pattern=r"^ *((1?[0-9]|2[0-3]) *(, *(1?[0-9]|2[0-3]) *)*)?$"
    )
    # Owner 2026-12-22: the news job's AI spend per UTC calendar month at list price (every
    # answer's billed tokens, feed/spend.py); at the limit no more articles, headline checks or
    # topic threads that month. 0 = no limit. Before the month's first article answer, one
    # article is expected to cost FEED_AI_ARTICLE_RESERVE_USD.
    feed_ai_news_monthly_budget_usd: float = Field(default=10.0, ge=0)
    feed_ai_article_reserve_usd: float = Field(default=0.15, gt=0)
    # Owner Q127: a checked article is published without review; false = human approval.
    feed_auto_publish: bool = True
    # Knowledge articles (owner 2026-11-11, Q141): the daily job's kill switch; the same
    # CRON_FEED_KNOWLEDGE in deploy/.env also removes its cron line. No weekly cap (owner).
    cron_feed_knowledge: bool = True
    # Official portals (owner 2026-11-12, Q145): the portal job's kill switch; the same
    # CRON_FEED_PORTALS in deploy/.env also removes its cron line.
    cron_feed_portals: bool = True
    # Legacy-font official PDFs read by the model (owner 2026-11-13, Q152), from their page
    # images (Q155, 20 pages per request). Empty model: the summariser's (FEED_SUMMARISE_MODEL).
    # At most FEED_PDF_TRANSCRIBE_DAILY requests per UTC day, counted apart from
    # FEED_AI_DAILY_ITEMS; larger PDFs stay held. MAX_TOKENS and the timeout are per request.
    feed_pdf_transcribe_model: str = ""
    feed_pdf_transcribe_daily: int = Field(default=10, ge=0)
    feed_pdf_transcribe_max_pages: int = Field(default=30, ge=1)
    feed_pdf_transcribe_max_tokens: int = 64000
    feed_pdf_transcribe_timeout_seconds: float = 900.0
    feed_ai_timeout_seconds: float = 60.0
    # Source text sent to the model is cut to this many characters (cost bound).
    feed_ai_max_source_chars: int = 60_000
    # Polite fetching: at least this long between two requests to one host, one try only.
    feed_fetch_min_interval_seconds: float = 5.0
    feed_fetch_timeout_seconds: float = 30.0
    feed_fetch_user_agent: str = "BagMitra-Feed/1.0 (+manual review; contact via repository)"
    feed_page_size: int = 50
    # "Check this message" (G3): requests per signed-in user per window (in memory, per API
    # process). The pasted text is never stored.
    feed_check_rate_limit: int = Field(default=20, ge=1)
    feed_check_rate_window_seconds: float = 3600.0
    # OCR for uploaded PDFs whose text layer is missing or broken Marathi (QG2). Off unless
    # set AND `tesseract` (with the language below) and `pdftoppm` are installed; local only.
    feed_ocr_enabled: bool = False
    feed_ocr_lang: str = "mar"
    feed_ocr_dpi: int = 300
    feed_ocr_max_pages: int = 40
    feed_ocr_timeout_seconds: float = 120.0
    # Mean word confidence (0-100) under which OCR text is flagged for the reviewer.
    feed_ocr_min_confidence: float = 70.0
    # Scheme names the output check knows (canonical -> other spellings). From addendum §3
    # secondary pages; spellings to be confirmed against the GRs (OPEN_QUESTIONS QG3).
    feed_scheme_glossary: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "Namo Shetkari Mahasanman Nidhi": ["नमो शेतकरी महासन्मान निधी"],
            "Mukhyamantri Baliraja": ["मुख्यमंत्री बळीराजा"],
            "Bhausaheb Fundkar Falbag Lagvad": ["भाऊसाहेब फुंडकर फळबाग लागवड"],
            "PM-KISAN": ["PM KISAN", "पीएम किसान", "प्रधानमंत्री किसान सन्मान निधी"],
            "PMFBY": ["Pradhan Mantri Fasal Bima Yojana", "प्रधानमंत्री पीक विमा योजना"],
            "MIDH": ["Mission for Integrated Development of Horticulture"],
            "PMKSY": ["Per Drop More Crop", "प्रधानमंत्री कृषी सिंचाई योजना"],
        }
    )

    # Scouting photo backup (OPEN_QUESTIONS Q34): off unless all of URL and service key are
    # set. Photos go to a private Supabase Storage bucket through short-lived signed URLs only;
    # the service key never leaves the API and is never logged.
    photo_storage_url: str = ""
    photo_storage_bucket: str = "scouting-photos"
    photo_storage_service_key: SecretStr = Field(default=SecretStr(""))
    photo_max_bytes: int = Field(default=2 * 1024 * 1024, ge=1)
    photo_download_expiry_seconds: int = Field(default=300, ge=10)
    photo_storage_timeout_seconds: float = 15.0

    # Crop photo analysis (owner Q135, stage 2): off unless PHOTO_AI_API_KEY or, failing that,
    # FEED_AI_API_KEY is set. The per-farmer photo limits are admin settings in the database
    # (billing settings and role plans, `photo_ai/limits.py`), not environment settings.
    photo_ai_api_key: SecretStr = Field(default=SecretStr(""))
    photo_ai_model: str = "claude-opus-5-5"
    # Adaptive thinking counts towards this; the JSON answer itself is short.
    photo_ai_max_tokens: int = Field(default=8000, ge=1000)
    photo_ai_timeout_seconds: float = 120.0
    # Training samples (row and photo) older than this are deleted by a nightly job
    # (`python -m bagmitra_api.photo_ai.retention`); the privacy policy states the same period.
    photo_ai_retention_days: int = Field(default=730, ge=1)

    # Public privacy policy page (`GET /privacy`): the address people write to for access,
    # correction or deletion requests. Empty: the page says the contact is not published yet.
    privacy_contact_email: str = ""

    # Account deletion (`DELETE /v1/me`, S-10): the sign-in account itself lives in Supabase Auth
    # and needs the service role key to remove. Unless both are set, the API erases everything
    # it holds and leaves a follow-up row (account_deletions) for the owner to finish by hand.
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = Field(default=SecretStr(""))
    supabase_admin_timeout_seconds: float = 15.0
    # Admin web (OPS-02): the Flutter web build served by this API at `/admin/` (same origin,
    # so no CORS). Empty dir or no index.html there: `/admin/` answers 404. The Supabase
    # project URL and its public anon (publishable) key are handed to the page at runtime by
    # `/admin/config.json`, so the build itself holds no environment values. Never the
    # service role key: the page runs in the browser.
    admin_web_dir: str = ""
    admin_web_supabase_url: str = ""
    admin_web_supabase_anon_key: str = ""
    # App update path (audit BG-06; runbooks release-apk.md and vps-deploy.md). The app asks
    # `GET /v1/app/version` on start: below the latest it shows an "update available" notice,
    # below the minimum a blocking screen. 0 = not set (no notice). `GET /app` serves
    # APP_DOWNLOAD_DIR/bagmitra.apk (a host folder mounted read-only). APP_DOWNLOAD_URL
    # overrides the link the app opens; empty = this API's own `/app`.
    app_latest_version_code: int = Field(default=0, ge=0)
    app_latest_version_name: str = ""
    app_min_version_code: int = Field(default=0, ge=0)
    app_download_dir: str = "/srv/bagmitra-apk"
    app_download_url: str = ""
    # Push alerts (audit BG-01, OPEN_QUESTIONS Q32; runbook docs/runbooks/push-notifications.md):
    # off unless FCM_PROJECT_ID and a service-account key are both set. The key is the
    # downloaded JSON file, base64-encoded in FCM_SERVICE_ACCOUNT_B64 (wins), or a path the API
    # can read in FCM_SERVICE_ACCOUNT_FILE. Never logged.
    fcm_project_id: str = ""
    fcm_service_account_b64: SecretStr = Field(default=SecretStr(""))
    fcm_service_account_file: str = ""
    fcm_base_url: str = "https://fcm.googleapis.com"
    fcm_timeout_seconds: float = Field(default=15.0, gt=0)
    # Update pushes (owner 2026-11-12, OPEN_QUESTIONS Q147; push/updates.py): new articles,
    # market price changes and sudden weather changes. CRON_PUSH_UPDATES=off stops the job
    # (and deploy.sh removes its cron line); each kind has its own switch as well.
    cron_push_updates: bool = True
    push_articles: bool = True
    push_market: bool = True
    push_weather_change: bool = True
    # What a grower without a saved choice gets (Settings -> सूचना switches).
    push_topic_articles_default: bool = True
    push_topic_market_default: bool = True
    push_topic_weather_default: bool = True
    # Shared push budget (owner 2026-11-14, OPEN_QUESTIONS Q157; push/budget.py): at most
    # push_daily_max pushes per farmer per India day from all push jobs together, the most
    # important first; the same topic not again within push_repeat_days days.
    push_daily_max: int = Field(default=2, ge=0, le=20)
    push_repeat_days: int = Field(default=3, ge=0, le=30)
    # Articles: at most this many pushes of new articles and the weekly digest together per
    # grower per India day (several new articles go in one push; Q157: 1); an article
    # published longer ago than the look-back is not pushed.
    push_article_daily_max: int = Field(default=1, ge=0, le=10)
    push_article_lookback_hours: int = Field(default=48, ge=1, le=168)
    # Market: a change of at least this many per cent OR rupees per quintal between the two
    # latest published days of a mandi series; the latest day at most this many days old;
    # at most this many market pushes per grower per India day (series combined).
    push_market_min_pct: float = Field(default=10.0, gt=0)
    push_market_min_rs: int = Field(default=500, gt=0)
    push_market_max_age_days: int = Field(default=3, ge=0)
    push_market_daily_max: int = Field(default=1, ge=0, le=10)
    # Weather: thresholds of a sudden change for today and the next days (push_weather_days in
    # all, 2 = today and tomorrow); at most push_weather_daily_max pushes per plot per day.
    push_weather_rain_prob_high: float = Field(default=60.0, ge=0, le=100)
    push_weather_rain_prob_low: float = Field(default=30.0, ge=0, le=100)
    push_weather_rain_mm: float = Field(default=10.0, gt=0)
    push_weather_temp_jump_c: float = Field(default=5.0, gt=0)
    # Same values as the heat_fruit_drop (35 °C) and cold_wave (4 °C) risk rules.
    push_weather_heat_c: float = 35.0
    push_weather_cold_c: float = 4.0
    push_weather_gust_kmh: float = Field(default=40.0, gt=0)
    push_weather_days: int = Field(default=2, ge=1, le=7)
    push_weather_daily_max: int = Field(default=1, ge=0, le=5)
    # Stored forecast days older than this are not compared (no pull ran).
    push_weather_fresh_hours: int = Field(default=26, ge=1)
    # Market linkage legal gate (spec v1.5 §5, decision j): off unless MARKET_LINK_ENABLED is
    # set. Off, every /v1/market-link/* endpoint answers 404. Production stays off until the
    # owner records the legal and CA opinions.
    market_link_enabled: bool = False
    # Real orchard check (spec v1.5 §4C): how far outside the mapped plot a lot photo may be
    # taken and still count as "near" (OPEN_QUESTIONS Q76 default).
    market_link_orchard_near_m: float = Field(default=200.0, gt=0)
    # Documents a user accepts before a market-link role is used (spec v1.5 §4C): the current
    # version of each. Raising one asks every user to accept again before that role writes.
    market_link_terms_version: str = Field(default="1", min_length=1, max_length=20)
    market_link_privacy_version: str = Field(default="1", min_length=1, max_length=20)
    market_link_disclaimer_version: str = Field(default="1", min_length=1, max_length=20)
    # The full terms of use page (the lawyer's text, spec §5 c, Q84). Empty: the app shows its
    # short points and the privacy page only.
    market_link_terms_url: str = ""
    # Grievance officer shown in the app (IT Rules 2021, spec §4C). Empty: the company that owns
    # BaagMitra (Q166), reached at PRIVACY_CONTACT_EMAIL. TODO(Q83): an admin-editable record in
    # the admin web.
    market_link_grievance_name: str = Field(default="", max_length=120)
    market_link_grievance_contact: str = Field(default="", max_length=120)
    # Trust and safety (spec v1.5 §4C, IT Rules 2021): a report or appeal is acknowledged
    # within these hours and closed within these days (the admin list flags an overdue one);
    # a deleted account's market-link data is erased after these days (Q68); photos per
    # report or appeal (optional).
    market_link_ack_hours: int = Field(default=24, ge=1)
    market_link_close_days: int = Field(default=15, ge=1)
    market_link_erase_after_days: int = Field(default=180, ge=1)
    market_link_report_max_photos: int = Field(default=3, ge=0)
    # L7 (spec §4, §4C). A passed check older than this goes on the admin's re-check list
    # (yearly re-check). A new registration whose GPS fix lies within this distance of a
    # suspended profile's fix goes to the admin before any badge (Q101). A pair is flagged when
    # one side has at least this many completed deals, every one with the other side (Q100).
    market_link_recheck_days: int = Field(default=365, ge=1)
    market_link_returning_km: float = Field(default=1.0, gt=0)
    market_link_pair_min_deals: int = Field(default=3, ge=1)

    @property
    def push_enabled(self) -> bool:
        has_key = bool(
            self.fcm_service_account_b64.get_secret_value().strip()
            or self.fcm_service_account_file.strip()
        )
        return bool(self.fcm_project_id.strip()) and has_key

    @property
    def photo_storage_enabled(self) -> bool:
        return bool(self.photo_storage_url and self.photo_storage_service_key.get_secret_value())

    @property
    def photo_ai_key(self) -> str:
        """PHOTO_AI_API_KEY, or FEED_AI_API_KEY when that is empty ("" = analysis off)."""
        return self.photo_ai_api_key.get_secret_value() or self.feed_ai_api_key.get_secret_value()

    @property
    def auth_admin_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key.get_secret_value())

    @model_validator(mode="after")
    def _min_not_above_latest(self) -> Settings:
        # A minimum above the latest would block every phone, even one on the newest APK.
        if self.app_min_version_code > self.app_latest_version_code:
            raise ValueError("APP_MIN_VERSION_CODE must not be above APP_LATEST_VERSION_CODE")
        return self

    @field_validator("privacy_contact_email")
    @classmethod
    def _plain_email(cls, value: str) -> str:
        value = value.strip()
        if value and not _EMAIL.fullmatch(value):
            raise ValueError("PRIVACY_CONTACT_EMAIL must be one plain email address")
        return value

    @field_validator("supabase_jwt_secret")
    @classmethod
    def _secret_long_enough(cls, value: SecretStr) -> SecretStr:
        if value.get_secret_value() and len(value.get_secret_value()) < 32:
            raise ValueError("SUPABASE_JWT_SECRET must be at least 32 characters")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
