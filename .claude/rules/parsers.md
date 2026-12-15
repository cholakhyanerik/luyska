---
paths:
  - "src/luyska/parsers/**"
  - "src/luyska/addresses/**"
  - "tests/parsers/**"
  - "tests/fixtures/**"
---

# Parsers and address matching

Address parsing is the core of the product: a missed outage destroys trust. Target: ≥ 95 % of
addresses resolved correctly on 30 real announcements (checked by a test).

## Sources (checked 2026-12-13)
- **ENA (power)** — `https://www.ena.am/Info.aspx?id=5&lang=N`, `N`: 1 = hy, 2 = en, 3 = ru.
  - *Planned* outages: free text. A lead line with the day ("դեկտեմբերի 14-ին", no year), then
    blocks per Yerevan district / marz; each block `HH:MM–HH:MM` + comma-separated streets and
    buildings. Words to handle: «մասնակի» (partial), «հարակից ոչ բնակիչ-բաժանորդներ»
    (adjacent non-residential subscribers), company names in «».
  - *Emergency/preventive* outages: an HTML table `date | address | subscribers`, e.g.
    `09.12.2026 19:15 | г.ЕРЕВАН, АГАЯН ул. 9 | 153`. Start time only, no end time; a running
    log. Address = settlement type (`ք.`/`գ.`, `г.`/`с.`) + settlement + street + type + house.
    House forms: `30Ա`, `21-23`, `8,10`, `2 туп. 6`, `1/2`, or missing.
  - The same rows exist in hy and ru → align them to learn street name pairs.
  - No RSS/JSON. Customer portal (`customers.ena.am`) has no alert subscription.
- **Veolia Jur (water)** — `veolia.am` answers automated requests with 403. Find another
  channel (public Telegram channel preview, news sites) before writing the parser.
- **Gazprom Armenia (gas)** — announcements reach news sites (arka.am, news.am, armenpress).
- Prefer official sources. Aggregator channels (e.g. «Армения ЖКХ») only for cross-checking.

## Fetching
- Every 30 min from the Cloudflare cron call, never an in-process scheduler.
- `httpx` with 10 s timeout, conditional GET (ETag / Last-Modified), a generic User-Agent
  (no personal email), only allow-listed hosts.

## Address directory (D-032)
- Models: `luyska/models/address.py` — `City` (kind city/village, marz), `District`, `Street`
  (many districts), `StreetAlias` (other spellings, `source` = directory / ena /
  transliteration / manual). Names hy/ru/en; the street's own names are never repeated as aliases.
- `normalize_name()` (`luyska/addresses/normalize.py`) is the one normal form: stored in the
  `norm_*` / `norm` columns and applied to every searched text. Keep it idempotent; after a
  change, the seed re-computes stored norms (LUY-016). Bulk writers (seed, alias learning) take
  names from `name_columns()`, never raw strings; linking a street to a district checks that
  both are in the same city (nothing in the database does).

## Outages (D-033)
- `luyska/models/outage.py`: `Outage` (utility, kind, `starts_at`, optional `ends_at`, original
  text + language + source URL, unique `content_hash`) and `OutageTarget` (city; optional
  district, street, inclusive `house_from`–`house_to` with `house_text`; `partial`). Times go in
  through `yerevan_moment()`; `source_url` must be `http(s)://` (it is rendered as a link).
- The resolver keeps a target's street and district inside its city; nothing else checks it.

## Parsing rules
- Store the raw text + source URL always. Never drop an unparsed line: save it with a reason
  and alert when the unparsed share grows.
- Deduplicate by content hash; repeated fetches must not create duplicates.
- No house number in the announcement → the whole street is affected; mark partial matches as
  "possibly your address" with a link to the original.
- Fixtures: real pages under `tests/fixtures/<source>/<yyyy-mm-dd>-<lang>.html`, never edited by
  hand. Add a fixture for every format change or bug.
- The repo is public: fixtures must hold no personal data (names, phones, comments) and no
  whole news articles. Save only the announcement part of the page (cut, never rewrite) and
  record the source URL next to it.
