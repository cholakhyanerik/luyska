# Tasks

Backlog to **1.0** — the original plan: site + bot with power, water and gas alerts, map,
complaints. Format and rules: `.claude/rules/docs.md`. Finished tasks are deleted (see CHANGELOG).

Sizes: `XS` ≤ 30 min · `S` ≤ 2 h · `M` ≤ half a day. Tag `owner` = only the owner can do it.

## Board

- **In progress:** —
- **Next up:** LUY-144, LUY-132, LUY-145, LUY-143
- **Owner:** LUY-068, LUY-074, LUY-082, LUY-094, LUY-148
- **Next free ID:** LUY-150

---

## 0.4.0 — ENA parser (power)

- **LUY-132** `research` `S` — Which streets are ENA's unidentified names (ԳՈՐԾԿՈՄԻ, ԶԵՅԹՈՒՆԻ 4 and 8, ԷՋՄԻԱԾՆԻ խճ., ՀԱՂԹԱՆԱԿԻ)
  - Done when: each of these names under `unidentified` in `data/street_overrides.json` (D-058) is an alias or entry with its evidence (Yerevan's toponym register on gis.yerevan.am with its previous names, one name at a time, D-068, as for Նեկրասովի, D-061: it lists «Ա. Տիգրանյան փողոց», previously «Զեյթունի 4-րդ փողոց», «Ն. Սուրենյան փողոց», previously «Ներքին Զեյթունի 8-րդ փողոց», «Ծովակալ Իսակովի պողոտա», previously «Էջմիածնի խճուղու հատված» (1983) and «Գ. Դոդոխյան փողոց» and «Օդեսայի փողոց», previously «Հաղթանակի 8-րդ» and «5-րդ փողոց»; «Էջմիածնի հին խճուղի», 1.45 km in Kentron, is an entry since D-067; the council's renaming decisions on yerevan.am since 2009, D-068, older ones on arlis.am, the district's own pages, ENA's ru/en rows of the same start), or its `tried` lists the sources searched; a name settled leaves `unidentified` and gets its label in `yerevan-street-names.json`.
- **LUY-144** `chore` `S` — The streets renamed in 2025–2026 are found by their new names
  - Done when: each of the 31 whole streets renamed by the council's decisions of 2025–2026 (D-068; yerevan.am/hy/elders-decisions, by number: 320, 358, 359, 435, 436, 438, 451, 488, 516, 519, 552–555, 574, 575, 577, 585, 618–623, 626, 627, 629, 649, 663, 665, 692) is reached surely by its old and its new name, its lanes too: an alias in `data/street_overrides.json` with the decision's number and date in `why` (27 new names are missing today, twelve of the 31 are Silikyan's numbered streets); Նիկիտա Սիմոնյան փողոց gets `former` «Հրազդանի կիրճ փողոց» (519: OSM has both, and ENA's «ՀՐԱԶԴԱՆԻ կիրճ» reaches only the leftover); «Տիգրան Իզմիրլյան փողոց» (673: Saralanj from Papazyan to Armenakyan) is an alias of the entry whose ways lie there (`saralanj-highway` has 28 ways, `saralanj-street` 5, one of them in Malatia-Sebastia: compare), and «Ազատության պողոտա» (675) of none, or the avenue's outages stop being sure (D-068); initials and shortened forms are probed first («Կ. Զարյան», «Գ. Խանջյան», «Ա. Սաթյան», «Գ. Եղիազարյան» and «Վ. Բալյան» find another street today, «Ա. Մանուկյան» two); the labels that rightly change are updated by hand («Աճեմյան փ.», «Ավետիսյան փ.», «Խանջյան»); the directory is rebuilt, every fixture place diffed; a table-driven test asks each new full name to be a sure match of its street.
- **LUY-145** `chore` `S` — Streets named in 2025–2026 that OSM lacks
  - Done when: the streets that decisions 372, 489, 576, 584 and 675 name for the first time (14 after people: Էդուարդ Ավագյան, Բորիս Մեհրաբյան, Կամո Ուդումյան, …; Լուկաշինի 4-րդ and 5-րդ, Ներքին Չարբախի 16-րդ to 26-րդ, Նոր Խարբերդի Ձորի թաղամասի 7-րդ to 10-րդ, Նուբարաշենի 21-րդ, Նորագավիթի 15-րդ, and Սարալանջի փողոց of Nork-Marash, another than OSM's; read each decision to its end) are entries with the decision's district, ru and en names in the directory's wording and the decision in `why`, unless OSM has the way under another name (compare the ends the decision gives); lanes only where ENA lists houses on them, else their street is reached, possibly (D-067).
  - Depends: LUY-144
- **LUY-146** `chore` `S` — The council's street namings of 2022–2024 against the directory
  - Done when: the 54 decisions of these years whose titles name streets (16, 32 and 6; listed by LUY-147's script) are read and each new name is found surely, or settled as in LUY-144 and LUY-145; split by year when it takes over 2 h.
  - Depends: LUY-144, LUY-147
- **LUY-149** `chore` `S` — The council's street namings of 2010–2021 against the directory
  - Done when: as LUY-146, for the 24 decisions of these years, and the ones that name blocks (2011's «Վահագնի», 2022's 654-Ա).
  - Depends: LUY-146
- **LUY-147** `feature` `XS` — A script that lists the council's new street namings
  - Done when: `uv run python scripts/council_namings.py --since 2026-12` prints number, date, link and title of the decisions that name or rename a street (archive pages of yerevan.am, all `?page=`s, one connection, page text shown escaped and bounded as in `osm_snapshot.show()`), tested on a saved list page; `.claude/rules/parsers.md` says to run it with every `fetch_streets.py` (the council names streets nearly every month).
- **LUY-148** `ops` `XS` `owner` — Ask the city for permission to use its toponym register
  - Done when: the text of `docs/register-request.md` is sent (yerevan.am's feedback form or the operator's, tmcyc.yerevan.am), and the answer is in `docs/decisions.md`; with a written permission that fits ODbL, a task for a fetch script beside `fetch_streets.py`. Nothing waits for it.
- **LUY-143** `chore` `XS` — Run the test suite in parallel
  - Done when: one command runs every test in under a minute on the owner's computer (157 s in one process on 2026-12-22; 8 processes by hand: 32 s), pytest-xdist or an own runner chosen in `docs/decisions.md`; tests with a tight time limit (`test_a_search_takes_less_than_20_ms` fails beside seven other processes) run alone; the PostgreSQL run works the same way or is documented as serial; the command is in `CLAUDE.md`, and CI uses it if it saves minutes.
- **LUY-133** `chore` `XS` — One Russian form of Nork in the numbered streets' names
  - Done when: the numbered Nork streets and their lanes write the place one way in `name_ru` (today «2-я улица Норк», «15-я улица Норк» beside «3-я улица Норка», «1-й переулок 7-й улицы Норка», «1-й переулок 17-й улицы Норка»; Kanaker's series is undeclined), chosen in `docs/decisions.md` and set through `data/street_overrides.json`, the directory rebuilt; «массив Нор Норка» and «проезд Старого и Нового Норка» are other phrases and may stay; the hand-made «улица Норка» and «1-й переулок улицы Норка» (D-062) follow the choice (the wording rules leave hand-made names alone).
- **LUY-129** `test` `XS` — Planned announcements of the current format from the live page
  - Done when: ≥ 10 Armenian planned announcements of 2026 or later in `tests/fixtures/ena/` (2 on 2026-12-20; most of 2025–2026 name people and are refused, D-052): `uv run python scripts/save_fixture.py save --lang hy ru --part planned` on days ENA's announcement names no one.
- **LUY-031** `feature` `S` — Alert when the unparsed share exceeds 5 % (error log now, Sentry later)
  - Done when: a test with a broken fixture triggers the alert; the emergency log's share is `EmergencyLog.malformed_share` against `MAX_MALFORMED_SHARE` (D-053), plus its unresolved lines; a refused close (`close_unlisted` logs an error) alerts too, and so does a refused withdrawal (`withdraw_unlisted`, D-060); above the share at most a few hundred malformed lines of a page are stored (a garbage page of 37 000 rows must not fill the table); `UNKNOWN_SETTLEMENT` lines (villages, marz places: they wait for «Regions», D-055) and `AMBIGUOUS_STREET` lines (their candidates are alerted) are left out of the share; a run whose new outages are far more than any real run's (`Stored.new`: a page of new keys every run adds up to `MAX_OUTAGES` rows each time, D-056) alerts too, and so do runs that keep failing or skipping (no part stored for over 90 minutes: a skipped run exits 0, D-057).
- **LUY-032** `research` `XS` — Look for fallback ENA channels (Facebook, Telegram, news)
  - Done when: findings recorded in `docs/market.md`.
- **LUY-139** `research` `S` — How ENA's planned announcement changes between versions of one day
  - Done when: Wayback Machine captures of ENA's page hours or a day apart (`scripts/save_fixture.py captures --lang hy`) are compared slot by slot (in memory: pages that name people are not saved, D-052), and `docs/decisions.md` records under D-060 how often ENA withdraws a slot, re-lists one with other streets, moves a time, or drops a coming day before it passes; `WITHDRAW_FLOOR` and `MAX_WITHDRAWN_SHARE` are checked against what was seen; whether the announcement span ever closes before the announcement ends (a stray `</span>`: compare the span's text with the whole page's) and what follows the span on the live page (a check for a cut announcement, D-060); if whole coming days drop, a task to withdraw their outages.

## 0.5.0 — Website MVP

- **LUY-033** `feature` `S` — i18n layer: URL prefixes `/hy` `/ru` `/en`, switcher, `<html lang>`, `hreflang`
  - Done when: library choice recorded (Flask-Babel vs own catalog); a missing-key test fails the build; the catalogue starts from the strings table on `docs/design-system.pdf` p. 24, including `place.follow_short` (Հետևել · Следить · Follow) and `report.no_power_short` (Լույս չկա · Нет света · No power); keys for strings the table lacks (menu items, sign-in, close, share) are written from the glossary in `.claude/rules/i18n.md`, not copied from mockups; day labels (today, tomorrow) and weekday names (the bot's «15.12, երեքշաբթի») are catalogue keys, next to the language-neutral `luyska.times` formatting (D-029).
- **LUY-034** `feature` `S` — Design tokens `src/luyska/static/css/tokens.css` + base CSS (dark only — no light theme, no toggle)
  - Done when: `tokens.css` is page 26 of `docs/design-system.pdf` as is, plus tokens for values p. 27 hard-codes (focus offset, menu slide) and for the p. 17 control heights 40, 56 and 64 (48 is `--tap`; D-020); base CSS covers page 27 (dark `html`, The Line, focus ring, image zoom, dark map tiles) with The Line as on pp. 15 and 27: the same line on hover, `:focus-visible` and `:active`, 2 px for buttons, menu links and the current page, paragraph links turn solid on focus, no line on disabled elements; contrast meets WCAG AA as in the PDF (p. 8) — a test recomputes the ratios from the token hex values.
- **LUY-107** `chore` `S` — Self-host Google Sans: woff2 subsets latin, latin-ext, cyrillic, armenian × 400/500/700 + `OFL.txt`
  - Done when: files in `static/fonts/` next to `OFL.txt`; one `@font-face` per file (subset × weight) with `unicode-range` and `font-display: swap`; a size-adjusted fallback face avoids layout shift; only the Armenian 400 file is preloaded; no request to a font CDN; licence checked at the source (else the D-014 fallback, Noto Sans + Noto Sans Armenian).
  - Depends: LUY-034
- **LUY-035** `feature` `S` — Base layout: header (wordmark «ԼՈՒՅՍ ԿԱ՞», language switch), footer (sources, privacy, contact, reference-only disclaimer)
  - Done when: `base.html` renders in all three languages and follows the page anatomy of `docs/design-system.pdf` p. 11; the footer credits the street data in hy/ru/en — «© OpenStreetMap contributors» linked to openstreetmap.org/copyright, plus a link to openstreetmap.org/fixthemap (D-037; the Overpass terms ask for it); wordmark font size ≥ 16 px (p. 12); the favicon is the bot avatar's mark (Ivory Լ, amber ՞ on Asphalt, p. 12), rendered by `scripts/make_bot_avatar.py`; the header has no primary button — «Ստուգել հասցեն» is an optional secondary (outline) button, never on the home page (p. 13); Jinja filters for `luyska.times` (`format_date`, `format_time`, `format_time_range`), so templates never format times themselves; snapshot test of key elements.
- **LUY-108** `feature` `S` — Top menu (`docs/design-system.pdf` pp. 13–14): hover panels on desktop, «ՄԵՆՅՈՒ» `<details>` panel on phones
  - Done when: one Jinja macro renders both menus; works without JS (`:hover` / `:focus-within`, `<details>`); JS adds Esc (focus returns to the item), outside click and `aria-expanded`; tests check that items with a panel are `<button>` elements and the current page has `aria-current="page"`; the desktop header and the end of the phone panel hold the language switch (sign-in «Մուտք» joins with LUY-054); no «Ստուգել հասցեն» on the home page, and the phone panel never shows it (`docs/design-system.pdf` pp. 13–14; D-020).
  - Depends: LUY-035
- **LUY-036** `feature` `S` — Home page: hero "Power at your address" + address form that works without JS
  - Done when: submitting the form without JS reaches the result page (test); the form's «Ստուգել» is the only primary button on the page and the hero address field is 64 px (`docs/design-system.pdf` pp. 13, 17).
- **LUY-037** `feature` `S` — Street autocomplete (vanilla JS, debounce) on `GET /api/streets?q=` (rate-limited)
  - Done when: API returns ≤ 10 ranked matches in < 50 ms, from `load_search()` (D-049) kept per process and built again after a set time (0.4 s; aliases added by an admin, LUY-102, must appear) without making a request wait; a hit shows the name in the page language and, when an old name matched, that name beside it, as text (`textContent`, never HTML: names come from OSM); `q` longer than 100 characters gets 400 before any normalising (NFKC is quadratic on long compatibility runs, D-040; test with U+FDFA); excess requests get 429; limits key on the real client IP (the Worker overwrites `X-Forwarded-For` with `CF-Connecting-IP`, the app uses `ProxyFix`), and `/healthz` is exempt.
- **LUY-038** `feature` `S` — Address result page: today/tomorrow outages, link to the original text, "Follow this address"
  - Done when: fixture-backed test shows the right outages for a house inside and outside a range, a withdrawn one (`cancelled_at`, D-060) never as coming; layout as `docs/design-system.pdf` pp. 20–21 — "Follow" is the only primary button, chips show state only (source as text), gauge 220 px on phones; on phones Follow sits in the bottom action bar as a 56 px primary with the short label `place.follow_short` (pp. 21, 24); Report joins the bar with LUY-084.
- **LUY-039** `feature` `S` — City → district → street pages with SEO URLs (`/hy/yerevan/kentron/baghramyan`)
  - Done when: every street has a page per language with canonical + `hreflang` built from `SITE_URL`.
  - Depends: LUY-113
- **LUY-040** `feature` `S` — "Outages today / tomorrow in Yerevan" pages per district, refreshed after each parse
  - Done when: pages list current outages, open-ended ones included and withdrawn ones (`cancelled_at`, D-060) left out, and show the last update time (of the parse run: `Outage.updated_at` misses target-only changes); an open emergency outage shows its start date («since 13.02.2025»): ENA keeps some rows for months (D-053).
- **LUY-041** `feature` `XS` — `sitemap.xml` (all languages) + `robots.txt`
  - Done when: sitemap lists all street/district pages; validated against the sitemap schema in a test.
- **LUY-125** `feature` `S` — Public ODbL export of the live street directory (streets, blocks, stations, districts, aliases of every source)
  - Done when: a stable URL serves it as JSON with the ODbL notice and «© OpenStreetMap contributors», built from the database (aliases added in production included) and cached until the directory changes; the footer credit links to it; a test checks the content, the notice and that no user data appears (D-037).
- **LUY-042** `feature` `XS` — Meta + OpenGraph tags; JSON-LD where useful
  - Done when: every page has title, description and OG tags in its language (test).
- **LUY-109** `feature` `S` — OG share image 1200 × 630 per district, street and address result page (`docs/design-system.pdf` p. 23), in `src/luyska/web/og.py`
  - Done when: dark image with wordmark, overline (place · date), status, time, stripe and domain in the page language; colours are the token values; cached until the data changes; test checks size, language and cache hit.
  - Depends: LUY-038, LUY-039, LUY-042, LUY-107
- **LUY-043** `security` `S` — Security headers (CSP, HSTS, nosniff, referrer, frame-ancestors) + CSRF
  - Done when: tests assert headers, `/healthz` included (set app-wide, not per blueprint); POST without token → 400; HTTPS is enforced at the Cloudflare edge, not by an in-app redirect (the container healthcheck uses plain HTTP); no security check is ever switched off by `TESTING` / `app.testing` (a mis-set `LUYSKA_ENV=testing` would switch it off in production).
- **LUY-113** `security` `XS` — `SITE_URL`: the canonical https origin for every link that leaves a request
  - Done when: production refuses to start without an `https://` `SITE_URL`; one helper builds external links (canonical, OG, magic links, alerts sent from cron) from it, never from the request's `Host`; a test with a forged `Host` header still gets the canonical origin.
- **LUY-114** `security` `S` — Proxy and request hardening behind the Worker
  - Done when: `ProxyFix` with the exact hop count (`request.is_secure` true behind the Worker); `TRUSTED_HOSTS` in production (the domain plus the container healthcheck's localhost); app-wide `MAX_CONTENT_LENGTH`; production session cookie named `__Host-session` before login ships; one cookie helper sets `Secure`, `HttpOnly`, `SameSite=Lax`, and a test checks every production `Set-Cookie`.
- **LUY-044** `feature` `XS` — 404 / 500 pages in three languages
  - Done when: tests hit an unknown URL and a forced error in each language.
- **LUY-045** `test` `S` — Accessibility + Lighthouse pass on home and street pages
  - Done when: Lighthouse ≥ 90 for performance, accessibility and SEO; results noted in CHANGELOG.

## 0.6.0 — Accounts and Telegram bot

- **LUY-047** `feature` `S` — `/telegram/webhook` with secret-token check + `flask set-webhook` CLI
  - Done when: wrong or missing secret → 403 (test); with the bot module imported, `TeleBot` records are printed once, masked (`remove_library_handlers`, D-028; test); update bodies and message texts are never logged.
- **LUY-048** `feature` `S` — `/start`: language choice (hy/ru/en) → main menu; user upserted
  - Done when: handler tests for new and returning users in each language; `/start` asks for the language outright (Telegram has no Armenian interface, so `language_code` is rarely `hy`); the profile texts of `scripts/set_bot_profile.py` move into the i18n catalogue; a returning `/start` clears the user's Telegram-blocked mark (LUY-060).
- **LUY-049** `feature` `M` — Add-place dialog: city → district → street (prefix search) → house / whole street → utilities → time
  - Done when: dialog state stored in DB (survives restarts); handler tests for each step; one add-place service, shared with the site (LUY-056), refuses a street or district outside the place's city, an exact duplicate of a place the user follows, and a house `parse_houses()` does not read as one house (one range from = to, nothing unread, and only number, letter and slash parts in its text; it offers the whole street instead), and stores that `house_text`, never the typed text (a flat or phone number must not be kept; test).
- **LUY-050** `feature` `S` — Location share → nearest street via Nominatim reverse geocoding (≤ 1 req/s, cached)
  - Done when: mocked Nominatim test resolves a point to the right street; cache hit skips the request.
- **LUY-051** `feature` `S` — `/places`: list, rename, edit, delete
  - Done when: handler tests cover each action; users only see their own places.
- **LUY-052** `feature` `S` — `/today` and `/check <address>`
  - Done when: fixture-backed tests return outages for a saved place and a one-off address; an address longer than 200 characters is refused before any normalising (D-040).
- **LUY-053** `feature` `XS` — Free limit of 3 places with a clear message
  - Done when: the fourth place is refused in bot and site (tests); the count and the insert run under a lock on the user row (`with_for_update()`), so the bot and the site cannot race to a fourth place.
- **LUY-054** `security` `S` — Site login with the Telegram Login Widget (hash + `auth_date` check)
  - Done when: tampered hash or stale `auth_date` → rejected (tests); sign-in «Մուտք» shows in every desktop header and at the end of the phone menu panel (`docs/design-system.pdf` pp. 13–14, 22) (the bot is already linked to `luyska.com` through `/setdomain`).
- **LUY-055** `security` `S` — Site login by email magic link (signed, 15 min, single use) + SMTP sender
  - Done when: expired and reused links are rejected (tests); SMTP mocked; links built from `SITE_URL`, never from `Host`; the domain's SPF, DKIM and DMARC records allow the chosen mail provider (until then SPF `-all` and DMARC `reject` refuse all mail from the domain); `User.email` is written only when a link is clicked (the signed payload carries `normalize_email`'s form, plus the account id when linking) and mail goes to the stored address, never the typed text (D-034); a link request gets the same answer whether the address has an account or not (tests).
  - Depends: LUY-113, LUY-114
- **LUY-056** `feature` `S` — "My places" page; one account across site and bot (link Telegram + email)
  - Done when: a place added in the bot shows on the site and vice versa (test); linking an email that another account holds is refused (test); place queries filter by the signed-in user (`Place.user_id`), never `db.session.get(Place, id)` alone (test with a second user).
- **LUY-057** `feature` `S` — Delete account and all data (site button + bot command)
  - Done when: after deletion no rows reference the user (test); a session of the deleted account stops working (test).

## 0.7.0 — Notifications

- **LUY-058** `feature` `M` — Matching service: `OutageTarget` ↔ `Place` at house / street / district / city level
  - Done when: partial matches are flagged "possibly your address", and so are house texts with a letter or slash («30Ա» stored as 30–30 also matches 30 and 30Բ); a place's house is parsed by `parse_houses()` and compared in Python after the indexed `street_id` lookup, as is the target's `house_text` (its `way` must equal the place's, else "possibly your address"; `HouseRange.exact` False too; a house on the other side of a range with two odd or two even ends, 18 in «17–41», is also "possibly": ENA names no side, D-048), and one it cannot parse matches at street level as "possibly your address"; a place's district is display only for street and house places (streets cross districts), and district targets reach street places through `street_district`; withdrawn outages (`cancelled_at`, D-060) match only for LUY-062's cancellation notice; table-driven tests.
- **LUY-142** `research` `S` — An outage of a whole block reaches the streets inside it
  - Done when: `docs/decisions.md` records how a block's outage («Նոր Խարբերդ (այգեգործական տարածք)», «Սիլիկյան թաղ.»: today only followers of the block itself match) reaches places on the block's streets as "possibly your address": how many outages of the fixtures name a block without houses, which streets lie in which block (OSM's block outlines, the snapshot holds only their centres; not the city register's polygons, D-068; or names, «Սիլիկյան թաղ. 3-րդ փողոց»), and the additive schema for it; a task for the build and for LUY-058's matching follows.
- **LUY-059** `feature` `S` — Notification composer in hy/ru/en: utility, time, address, source link, share buttons
  - Done when: snapshot tests of the text in three languages, an open-ended outage ("from 09:00") included; format as in `.claude/rules/bot.md` (answer · place · when · kind + source, ≤ 2 inline buttons per row); labels and houses escaped for the chosen parse mode (snapshot with `< & * _` in a label); a place label (user text in any script) sits between FSI and PDI (U+2068, U+2069), and in `<bdi>` on the site, so a right-to-left label cannot reorder the times after it (test with a Hebrew label; directory names are left-to-right only, D-041); one message per user, outage and channel lists every place it hits.
- **LUY-060** `feature` `S` — Telegram sender: ≤ 30 msg/s, 429 retry, 403 → Telegram blocked
  - Done when: tests with a fake Telegram API cover throttling, retry and blocked users; a 403 sets a Telegram-only mark (additive column on `user_account`), never `active`, so email alerts go on (D-034); a 400 is an error, not a block.
- **LUY-061** `feature` `S` — Email sender with a signed unsubscribe link
  - Done when: the unsubscribe link disables email for that place only (test); template and body as the email sample on `docs/design-system.pdf` p. 23 — dark, 600 px, inline styles, bot order (answer · place · time · kind + source), one button, unsubscribe per place; an email subscription stores the address only after its magic link is clicked (D-034).
- **LUY-062** `feature` `S` — `flask send-notifications --slot evening|morning`, idempotent via `Notification`
  - Done when: running a slot twice sends each alert once (test); a message's rows (one per place) are claimed in one transaction with `INSERT … ON CONFLICT DO NOTHING RETURNING` and only claimed places are sent; open alerts (neither `sent_at` nor `failed_at`) are retried after a set delay, a Telegram 400 or a hard bounce sets `failed_at`; an outage moved after its alert gets new alerts that say it moved (the key holds the announced start), and a withdrawn one (`Outage.cancelled_at`, D-060; listed again it is live once more, same id) gets a notice or none, as decided in `docs/decisions.md`, but none where a live outage of the same day still covers the place at an overlapping time (ENA re-listed the slot with another street) (tests, the re-listed case among them).
- **LUY-063** `feature` `S` — Instant alert for new emergency outages (opt-in per place)
  - Done when: a new emergency row for a subscribed street triggers one alert (test); "new" found by an indexed query (a `starts_at` window, or an index on `created_at`); a run whose new outages are far more than any real one (a changed outage key or format: every row new) alerts no one and raises the admin alert (test).
- **LUY-064** `feature` `XS` — "Share with neighbours" / "Add parents' address" deep links in every alert
  - Done when: links open the bot with a prefilled street (test of link format).

## 0.8.0 — Cloudflare deploy and closed beta

- **LUY-065** `ops` `S` — Dockerfile (python:3.15-slim, uv, gunicorn, non-root, healthcheck) + `.dockerignore`
  - Done when: image < 200 MB; `docker run` serves `/healthz` with the real version (not `0+unknown`, which means the project was not installed); `.dockerignore` excludes `.env*`, `.venv`, `instance/`, `*.db`, `data/` (raw OSM snapshot and build inputs; the image needs only the packaged directory file); `HEALTHCHECK` uses the Python stdlib (no curl in the image); debug is off; `CMD` is `gunicorn 'luyska.wsgi:production_app()'` (never `flask run`); `LUYSKA_ENV=production` and `FLASK_SKIP_DOTENV=1` set in the image, no secret in `ENV` / `ARG`; dependencies installed with `--no-dev` (no python-dotenv, so no `.env` is ever read); `.dockerignore` also excludes `.flaskenv`; `docker run` without secrets, and with `-e LUYSKA_ENV=development`, exits non-zero with `ConfigError`; gunicorn's access log stays off (it logs client IPs and query strings; the app logs each request itself, D-028); gunicorn's error log uses the app's `RedactingFormatter` (a `logger_class` in the gunicorn config) and its "Error handling request" line drops the query string (test).
- **LUY-066** `ops` `S` — Edge Worker in `deploy/worker/` routing to the Container; `wrangler.jsonc` without secrets
  - Done when: `wrangler dev` routes `/healthz` and `/telegram/webhook` to the container locally; the Worker never answers or caches `/healthz` itself; `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET` are Cloudflare secrets (`wrangler secret put`), never in the config; once deployed, `https://luyska.com/healthz` answers with a valid certificate (Universal SSL).
- **LUY-067** `ops` `S` — Cron Triggers → `POST /tasks/parse` (every 30 min) and notification slots; secret-header check
  - Done when: crons defined in config; endpoint rejects calls without the secret (test); the parse job runs under a hard wall-clock and memory limit (a hostile 1.5 MB table costs about 0.3 GB, D-053) (e.g. `flask parse-outages` in a child process killed after a few minutes: the fetcher bounds each page, ~2 min worst case with retries (D-051), but not parser CPU on a hostile page) and never overlaps the previous run (`run_ena` takes the run's lock, D-057; a killed child's connection closes and the lock goes with it); the request answers without waiting for the job, or gunicorn's `--timeout` (default 30 s) leaves room for a whole run (test).
- **LUY-068** `ops` `XS` `owner` — Workers Paid plan + managed Postgres account (PlanetScale via Cloudflare or Neon)
  - Done when: plan active; `DATABASE_URL` stored as a Cloudflare secret.
- **LUY-069** `ops` `S` — Migrations on deploy; Postgres settings (SSL required, small pool)
  - Done when: a deploy applies pending migrations, then runs `flask seed-addresses` (idempotent, D-045), before traffic switches; SSL enforced: production sets `sslmode=verify-full` and `sslrootcert=system` in the engine's `connect_args`, which win over URL parameters, so `?sslmode=disable` cannot downgrade it (psycopg's default `prefer` falls back to plaintext; check in the Linux image that `system` finds the CA bundle); small pool with `pool_pre_ping`; the PostgreSQL major version the tests run on (`postgres:18` in the python rules, D-036) is the provider's; tests.
- **LUY-071** `ops` `S` — Deploy path: local `wrangler deploy` script vs Actions (public repo: minutes free; but a Cloudflare API token would live in repo secrets) — decide and implement
  - Done when: decision recorded; one command deploys; README documents it; a pushed security fix can be live within the hour (`/healthz` shows the running version, D-021).
- **LUY-072** `ops` `S` — Sentry, Cloudflare Web Analytics, uptime check on `/healthz`
  - Done when: a test error reaches Sentry without personal data; analytics shows visits; the uptime check requires 200 and `"status": "ok"`; `/healthz` is left out of Sentry traces; Sentry runs with `include_local_variables=False` and `send_default_pii=False` (config frames hold every environment variable); events and log breadcrumbs pass through `luyska.logs.redact` (`before_send`, `before_breadcrumb`): Sentry reads log records before the stdout formatter masks them.
- **LUY-073** `ops` `S` — Database backups (provider PITR or nightly dump to R2) + restore test
  - Done when: a restore into a scratch DB succeeds and is documented.
- **LUY-074** `ops` `XS` `owner` — Closed beta: invite 50 people
  - Done when: 50 invitations sent; feedback collected through LUY-075.
- **LUY-075** `feature` `XS` — `/feedback` bot command + site form, stored in DB
  - Done when: messages from both channels are stored and listed for the admin (test).

## 0.9.0 — Water and public launch

- **LUY-076** `research` `S` — Veolia Jur source: `veolia.am` blocks bots (403); find a fetchable channel
  - Done when: a working channel is recorded in `docs/decisions.md` and `.claude/rules/parsers.md`.
- **LUY-077** `test` `S` — 30 water announcement fixtures
  - Done when: fixtures saved under `tests/fixtures/veolia/`.
- **LUY-078** `feature` `M` — Water parser (planned + emergency; street / area level)
  - Done when: all fixtures parse; accuracy ≥ 95 % in a labelled test.
- **LUY-079** `feature` `S` — Water in the parse CLI, notifications and page filters (power / water)
  - Done when: an end-to-end test sends a water alert; pages filter by utility.
- **LUY-080** `research` `XS` — Capabilities of @anjatumbot and the Veolia Jur bot
  - Done when: `docs/market.md` updated with what each does (or "unverifiable" with the reason).
- **LUY-081** `docs` `S` — Privacy policy + terms (reference info; official sources) in hy/ru/en; consent at first subscription
  - Done when: pages published; subscription is impossible without consent (test); the consent time and policy version are stored (additive columns on `user_account`); the policy states how long accounts that cannot be reached and backups are kept.
- **LUY-121** `feature` `XS` — Delete accounts that stayed unreachable past the retention period
  - Done when: a cron task deletes, with their places, accounts whose bot is blocked and that have no email, once the period LUY-081's policy states has passed (test); period recorded in `docs/decisions.md`.
  - Depends: LUY-060, LUY-081
- **LUY-082** `ops` `XS` `owner` — Contact the «Армения ЖКХ» channel admin about cross-promotion; posts in district chats
  - Done when: outcome noted in `docs/market.md`.
- **LUY-083** `feature` `XS` — Cookieless referral tracking for launch channels (`?ref=`), aggregated only
  - Done when: counts per `ref` stored without personal data (test).

## 0.10.0 — Map and "no power" reports

- **LUY-084** `feature` `S` — "I have no power" / "Power is back" in bot and site → `Report` (1 per hour per account)
  - Done when: a second report within an hour is refused (test); one report service for bot and site requires a street when the city has streets and checks `street.city_id` (tests); on phones Report joins Follow in the address result's bottom action bar with the short label `report.no_power_short` (`docs/design-system.pdf` pp. 21, 24).
- **LUY-085** `feature` `S` — Show an outage after ≥ 3 reports from one street within 1 h; auto-expire
  - Done when: tests cover the threshold and expiry; the count is per utility and counts only accounts with a linked Telegram account or a `Place` on that street, plus a per-IP limit when reporting (kept in memory or KV, never stored) — three new email-only accounts do not reach it (test); street-less reports count only for villages.
- **LUY-086** `feature` `S` — Map page (Leaflet + OSM): ENA emergency outages + aggregated reports; street geocodes cached
  - Done when: the map shows both layers from fixture data; works on mobile; a subscriber count per emergency outage, if shown, comes from an additive column filled by the parser (the raw text holds it, D-053).
- **LUY-087** `feature` `XS` — Map JSON API with 60 s cache and rate limit
  - Done when: repeated calls within 60 s hit the cache; excess requests get 429.
- **LUY-122** `feature` `XS` — Delete reports after the retention period
  - Done when: a cron task deletes reports older than 7 days (the threshold and the rate limit need an hour; history the map or the data API needs is kept as counts per street and day, without accounts) (test); the period stands in the privacy policy (LUY-081).
- **LUY-088** `feature` `S` — Opt-in "outage near you" alert from reports
  - Done when: crossing the threshold alerts subscribed users on that street once (test); these alerts have no `Outage`, so they get their own key table (additive).

## 0.11.0 — Complaints, compensation, partners

- **LUY-089** `research` `S` — Complaint addressees (ENA, PSRC, government e-request) and compensation rules
  - Done when: addressees, formats and legal basis recorded with sources in `docs/`; `Addressee` members confirmed or changed by a migration; government e-request recorded as a delivery channel, not an addressee.
- **LUY-090** `feature` `S` — Complaint generator: hy/ru/en templates filled with outage data
  - Done when: generated text includes address, outage times and source link (snapshot tests); the stored body keeps placeholders for name, apartment and account number, filled in only in the copy the user downloads or copies, never stored (D-035); per-account and per-IP limits on new complaints; complaint queries filter by `Complaint.user_id` (test with a second user).
- **LUY-091** `feature` `S` — Compensation wizard for damaged appliances: steps, documents, generated application
  - Done when: the wizard produces a complete application for a fixture case.
- **LUY-092** `feature` `XS` — Collective complaint per building (residents join one complaint)
  - Done when: joining increments the count once per user (test); members in their own table, deleted with each member's account; the shared body holds no member's personal data.
- **LUY-093** `feature` `S` — Partner block (stabilisers, UPS, power banks) on outage pages; click tracking
  - Done when: partner links come from config; clicks counted without personal data.
- **LUY-094** `ops` `XS` `owner` — Agree commissions with 1–2 local shops
  - Done when: partner links and terms added to config.

## 0.12.0 — Gas

- **LUY-095** `research` `S` — Gas outage sources (Gazprom Armenia notices via news sites) + fixtures
  - Done when: source recorded; ≥ 10 fixtures saved under `tests/fixtures/gas/`.
- **LUY-096** `feature` `M` — Gas parser + notifications, pages and filters
  - Done when: an end-to-end test sends a gas alert; pages filter by gas.

## 1.0.0 — Launch-ready

- **LUY-097** `test` `S` — End-to-end: fixture announcement → parse → match → alert text in three languages
  - Done when: one test covers the full path for power, water and gas.
- **LUY-098** `test` `S` — Load test: 2 000 users per notification slot
  - Done when: a slot completes in < 2 min; cached page TTFB < 300 ms.
- **LUY-099** `security` `S` — Full audit (`security-auditor` agent) + clean `uv audit`
  - Done when: no open critical or high findings.
- **LUY-100** `docs` `S` — Help / FAQ page in hy/ru/en
  - Done when: page live and linked from the footer and the bot menu; the page and the bot's help text credit the street names «© OpenStreetMap contributors» (ODbL, D-037).
- **LUY-101** `feature` `S` — Admin metrics: subscribers, 30-day retention, parse accuracy, unparsed lines
  - Done when: admin-only page shows the four numbers (access test).
- **LUY-102** `feature` `S` — Admin page to review `UnparsedLine` and add street aliases
  - Done when: aliases taken from ENA lines are stored with source `ena` only when an admin confirms them, and the page lists and deletes aliases (a wrong stored alias would repeat its wrong match on every run, D-037); adding an alias re-resolves matching lines by re-parsing their outage's `raw_text` (a line lacks its district header) with a new `Resolver` (D-055), replaces the outage's targets and sets `resolved_at` (test); lines are listed by reason, `UNKNOWN_SETTLEMENT` apart (no alias resolves them); admin-only (tests with an anonymous and a normal user); CSRF on the alias form; line text autoescaped, with control and direction characters shown visibly; aliases go through `normalize_name`; resolved lines and malformed ones older than 30 days are deleted.

---

## After 1.0 (spec v3 — start only after validation: 2 000 subscribers, ≥ 60 % 30-day retention)

Coarse items; split into small tasks before starting.
- Business plan: 10 addresses, history, monthly report, team alerts, payments (4 900 ֏/month) — interview 10 owners first (`owner`).
- HOA plan: building-wide broadcast, collective complaints (9 900 ֏/month per building).
- Regions: marzes and villages.
- Auto-detector: home router / old phone reports power loss.
- Data API for media, developers, real-estate agencies (after 6 months of data).
- Local ads on district pages (after 10 000 visits/month).
