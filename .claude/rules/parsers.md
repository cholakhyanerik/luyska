---
paths:
  - "src/luyska/parsers/**"
  - "src/luyska/addresses/**"
  - "tests/parsers/**"
  - "tests/fixtures/**"
  - "scripts/*street*.py"
  - "scripts/osm_*.py"
  - "scripts/council_*.py"
  - "tests/test_osm_*.py"
  - "data/**"
---

# Parsers and address matching

Address parsing is the core of the product: a missed outage destroys trust. Target: ≥ 95 % of
addresses resolved correctly on 30 real announcements
(`test_95_percent_of_the_planned_places_reach_exactly_their_streets`: 97.7 % of 922, D-074).

## Sources (checked 2026-12-13; ENA's emergency log again 2026-12-16)
- **ENA (power)** — `https://www.ena.am/Info.aspx?id=5&lang=N`, `N`: 1 = hy, 2 = en, 3 = ru.
  - *Planned* outages: free text. A lead line with the day ("դեկտեմբերի 14-ին", no year), then
    blocks per Yerevan district / marz; each block `HH:MM–HH:MM` + comma-separated streets and
    buildings. Words to handle: «մասնակի» (partial), «հարակից ոչ բնակիչ-բաժանորդներ»
    (adjacent non-residential subscribers), company names in «» (some pages write the quotes
    as private-use U+F6B6/U+F6B7, which `normalize_name` keeps), sole traders and owners
    («…» ԱՁ, «սեփականատերեր՝ «Ա. …»»: notes, never streets). Element
    `span#ctl00_ContentPlaceHolder1_attenbody` since 2017; older pages: «։» in times, digits
    split across Word tags, Word's conditional comments, one «Երևան քաղաքում» block.
  - *Emergency/preventive* outages: an HTML table `date | address | subscribers`, e.g.
    `09.12.2026 19:15 | г.ЕРЕВАН, АГАЯН ул. 9 | 153` (`table#ctl00_ContentPlaceHolder1_vtarayin`,
    since 2020). Start time only, no end time; a log, oldest first, from which ENA drops rows
    (2 826 on 2026-12-13, 933 on 2026-12-20, still from 13.02.2025): pages fetched hours apart
    list different rows. Address = settlement type (`ք.`/`գ.`, `г.`/`с.`) +
    settlement + street + type + house. House forms: `30Ա`, `21-23`, `8,10`, `2 туп. 6`,
    `1/2`, or missing. 29.5 % of Yerevan rows have no type word: blocks with houses
    («ՆՈՐԱԳՅՈՒՂ 265», «ԴԱՎԹԱՇԵՆ-4 41» — the trailing token is the house, «-4» is part of the
    name), metro stations («մ/կայ.», no house), a whole district («ԴԱՎԹԱՇԵՆ թաղ.»).
  - The same rows exist in hy, ru and en (same time, house and subscribers). Resolve only the
    **hy** page: ru/en names are letter-by-letter transliterations of ENA's Armenian spelling,
    often a genitive («ШИРАКИ ул.», not «улица Ширака»); some rows lose the street or get other
    initials; the en page mixes in Cyrillic look-alikes («SЕVAKI» with a Cyrillic «Е»). ENA
    also drops first names, uses synonyms and old names. Evidence: `docs/street-sources.md`.
  - No RSS/JSON. Customer portal (`customers.ena.am`) has no alert subscription.
- **Veolia Jur (water)** — `veolia.am` answers automated requests with 403. Find another
  channel (public Telegram channel preview, news sites) before writing the parser.
- **Gazprom Armenia (gas)** — announcements reach news sites (arka.am, news.am, armenpress).
- Prefer official sources. Aggregator channels (e.g. «Армения ЖКХ») only for cross-checking.

## Fetching (D-051, `luyska/parsers/fetch.py`)
- Every 30 min from the Cloudflare cron call, never an in-process scheduler.
- One `Fetcher` per job (`with Fetcher() as fetcher:`), never a bare `httpx` call: one client,
  a generic User-Agent (app and site, no personal email), `identity` only, the body capped
  (`MAX_BODY`, or `limit=`). Its sync API runs an `httpx.AsyncClient` on its own loop so that
  `ATTEMPT_DEADLINE` bounds a whole attempt (connect, TLS, redirects, headers, body): httpx's
  10 s timeouts bound one read each, and a server that sends a byte at a time, or endless
  `100 Continue`, held a sync client forever. Don't call it from inside a running event loop.
- Only `https://` URLs on `ALLOWED_HOSTS` are requested, compared as raw ASCII bytes (never
  `URL.host`: IDNA decoding raises on hostile `xn--` labels and quotes them); a new source adds
  its host there after review; a script run by hand passes its own `hosts=` instead, the app
  never does. Redirects: followed by the fetcher, each `Location` checked by a
  response hook before httpx parses it, no redirect body read.
- 429, 5xx, timeouts and network errors: `ATTEMPTS` with `BACKOFF`, or `Retry-After` up to
  `RETRY_AFTER_MAX` (longer ends the fetch: the next cron run tries again). Other statuses and
  errors of our own request fail at once. Only `FetchError` leaves `get()`, its message only
  our own text, numbers and exception class names.
- Conditional GET: pass the last copy's `Validators`; a 304 gives `content` None
  (`Page.modified`). ENA sends no ETag or Last-Modified (checked 2026-12-19), so nothing is
  stored for it; changes are found per outage (`Outage.content_hash`), never by hashing the
  page (ASP.NET's `__VIEWSTATE`).
- Decode the content yourself: `page.content.decode(page.charset or "utf-8", errors="replace")`,
  and give BeautifulSoup the `str`, never the bytes — given bytes it obeys the page's
  `<meta charset>`, and `punycode` takes hours on 4 MB. `Page.charset` is one of `CHARSETS`.
- `Page.url` (path and query after redirects) and `Page.validators` come from the server:
  never log them; an outage's `source_url` is the URL we asked for.
- Tests use `httpx.MockTransport` (async generators for streamed bodies), and a local socket
  behind `httpx.AsyncHTTPTransport` for what happens before the headers; never the network.
  Close every fetcher a test makes (an open one leaks its event loop).

## Address directory (D-032, D-037, D-042 to D-044)
- Source (D-037): OpenStreetMap. `scripts/fetch_streets.py` fetches a raw snapshot through
  Overpass by hand into git-ignored `data/raw/yerevan-osm.json` (D-038: per district, raw
  elements as Overpass returned them, address tags as server-side counts; identifying
  User-Agent, one connection; the app never calls Overpass).
- Build (D-042): `scripts/build_streets.py` (rules in its docstring) writes
  `src/luyska/addresses/data/yerevan_streets.json` (ODbL, ships in the wheel) from the snapshot
  and `data/street_overrides.json`, which wins. One entry per normalised Armenian name: streets,
  blocks and metro stations (type word in the name), each with ≥ 1 district (slugs of the
  file's `districts` map) and `aliases_hy/ru/en` when it has any. Never hand-edit the built
  file: change the overrides (each says `why`) and rebuild; a test compares the two.
  - A source's name that no entry may be given yet (nothing says which street it is) goes under
    the overrides' `unidentified`, as written, with `seen` and `tried` (LUY-123): labelled `[]`,
    it must match nothing (a test), so a later entry or alias shows it stale. A name the
    evidence proves real is an entry (`districts`, ru and en; why: the rows ENA lists at its
    start, an announcement's district, a published source), never a guess. Renamings and new
    streets come from the council's decisions (D-068: `yerevan.am/hy/elders-decisions/archive/
    <year>/<month>/`, `?page=N`; official documents, free to use): cite number and date in
    `why`; the new name is an alias (`former` only when another entry has it, else
    the build drops it), OSM's stays the entry's own. Newer ones are PDFs `pdftotext` cannot read
    (no Unicode map): open them with the Read tool. A street named for the first time may be a
    road OSM has under another name, which neither the names nor a look at the map show: measure
    the register's line (one name) against OSM's ways. All of the OSM street → an alias, or
    `merge` / `merge_in` when OSM borrowed the name; a part → its own entry, no alias (D-072); an
    old street divided into several that ENA still lists whole → its name `former` on each part
    (Վերին Անտառային, D-077). A name that is found may stand on the wrong road: compare a way's
    earlier names (`openstreetmap.org/api/0.6/way/<id>/history.json`) with the decision's old one
    (OSM had shifted Aygestan's 1st and 2nd, D-077); a name given for the first time has no earlier
    one, so measure the register's line (OSM's Dzorap Street is India Street, D-081), and count the
    entry's ways that lie off the line too: Melkumov Street has two of seven on a lane's. Two entries
    of one street: merge when their houses stand among each other and share no number, but for one
    house entered twice. A way at the city's edge may be a village's street: look where its houses
    are; `drop` it, or name the
    district in `outside` when only that district's way is the village's (D-076), or in `at_edge` when
    the street is Yerevan's all the same (D-080; `edge_streets.py` below lists them). The city's toponym register
    (gis.yerevan.am) is evidence only: look up one name at a time, never read or copy the list
    (the database maker's right, D-068); a previous name there is an alias of the
    street at its place. ENA's archived logs (Wayback Machine, since June 2019; read in memory, they
    may name people) show what stands beside a name at one start and whose houses it has: that
    told «ՀԱՂԹԱՆԱԿԻ փող.» is the block (D-070). Compare those houses with OSM's (one small Overpass query by hand: `addr:street` and
    `addr:housenumber` in a box): that told Nor Shengavit is Nerkin and whose lanes the bare ones are (D-074). Query the register from Python: Git Bash's `curl` mangles Armenian arguments, and
    the empty answer looks like «no such street». Compare the place, not only the name: its
    «Նուբարաշեն Բ-5 թաղամաս» lies 2 km from OSM's Բ-5 microdistrict of Nubarashen (D-065). A
    street's only lane in OSM is ENA's lane with or without «1-ին» (D-061); a way OSM lacks is an
    entry only where a decision or the register has it (ENA's rows alone made two passages
    entries that were renamed streets, D-062).
  - With every `fetch_streets.py`: `uv run python scripts/council_namings.py --since <month of the
    last run>` (D-073) lists the council's decisions that name or rename a street, block or square,
    those that change such a decision, and titles the site cut short; the council names streets
    nearly every month. Open each and settle its names as above. The site has slips (584-Ն twice):
    compare number and link. It stops at a list that may have lost items: never loosen a check to
    get past it, look at the page. A new type word in the directory's names joins its `STREET`.
  - With every `fetch_streets.py`, right after it: `uv run python scripts/edge_streets.py` (D-080)
    lists the entries, and the districts of entries, that look a village's: most of the road or all
    houses beyond the city's boundary. Settle each as above and run it again with `--saved` (no
    request) until it lists nothing. "Not in the answer" on stderr: OSM has changed since the
    snapshot; fetch again, or such a road counts as one far inside. Blocks are not looked at.
  - After a fetch or an override: `--dry-run --limit 0`, read the review list and the diff,
    settle what can be settled in the overrides, then build and commit both files.
  - An old name is an alias only when the whole street carries it and no other entry has the
    name, a longer or a shorter form of it. What the list shows as partial needs a person: accept it
    in the overrides with the evidence.
  - Districts (D-043): the 12 pinned relations and their slugs are
    `fetch_streets.DISTRICT_SLUGS` (slugs never change); names are OSM's unless the overrides'
    `districts` correct them, hy/ru/en all required. English follows yerevan.am: Nork, Kanaker
    (no «q»). Compare district names by `street_key()`: hyphens vary («Նորք Մարաշ»).
    No street takes a district's or the city's name (`Builder.is_settlement`); a test holds
    the 36 names, so a real renaming edits it too.
  - Wording (D-044): `scripts/street_wording.py` rewrites OSM's ru and en names to one form; the
    overrides' `words` hold one spelling per word. Hand-made names are not rewritten: write them
    so already (a test checks every name and that none is missing), people's names declined in
    Russian. A place has one form in its streets and lanes («3-я улица Норк», «2-я улица
    Мушавана»): `_RU_PLACES` there lists the places OSM writes both ways, never single overrides; a
    test names a new one (undeclined, unless nearly all of its series, or the street a lane is of,
    is declined; D-079). After a fetch, read the new names: the rules fix wording, not wrong words.
    English follows the Armenian type word: B-1 Block (թաղամաս) and B-1 Microdistrict (միկրոշրջան) are two places.
  - Slugs stay: an entry keeps its committed slug whatever OSM's English says (URLs; the seed
    updates by slug). To change one, set `slug` in the overrides.
- OSM text is outsider text (anyone can edit OSM): scripts print only checked values (ids,
  counts, strict timestamps, fixed messages) or text through `osm_snapshot.show()` (escaped,
  bounded). `scripts/osm_snapshot.py` (D-041) is the only reader of the raw snapshot:
  structure `fetch_streets.py` never writes raises `SnapshotError` (no OSM text in the
  message); content is cleaned and listed for review — tags outside `TAG_KEYS` dropped
  unread, names through `one_line` plus `normalize.INVISIBLE`, then an allow-list: letters
  of the three scripts, ASCII digits, spaces, `NAME_PUNCTUATION` (no right-to-left, format,
  blank or other-script character reaches a name, an alert or a URL). Kept but listed: names
  cleaning changed, words of two scripts; dropped and listed: other characters, blank, over
  `NAME_LENGTH` (norm included), elements outside `YEREVAN_BOX`. Review lists sort the most
  serious first. Slugs come only from `slugify()`; the build prints `diff_summary()` against
  the committed file. A tag the build needs joins `TAG_KEYS` first; a punctuation mark a real
  name needs joins `NAME_PUNCTUATION` (and `show()`'s plain set) after review.
  `uv run python scripts/osm_snapshot.py [--limit 0]` prints the summary and review list.
- Models: `luyska/models/address.py` — `City` (kind city/village, marz), `District`, `Street`
  (many districts), `StreetAlias` (other spellings, `source` = directory / ena /
  transliteration / manual). Names hy/ru/en; the street's own names are never repeated as aliases.
- Seed (D-045, `luyska/addresses/seed.py`, `flask seed-addresses`): loads `data/settlements.json`
  (by hand: slug, names, kind, marz) and every `data/<settlement>_streets.json`; run it after
  each change of those files or of `normalize_name()`. It matches by slug and keeps ids; rows
  that left the files stay and are listed; the files own the district links and `directory`
  aliases of their streets, aliases of other sources stay. Villages that share a name carry the
  marz in the slug. A new column in the files needs a line in `read_directory()`.
- `normalize_name()` (`luyska/addresses/normalize.py`) is the one normal form: stored in the
  `norm_*` / `norm` columns and applied to every searched text (case, «ё», «և», dashes,
  spaces, invisible characters and stray marks, look-alike letters of another script inside a
  word). Keep it idempotent; after a change, `flask seed-addresses` re-computes stored norms. Bulk
  writers (seed, alias learning) take names from `name_columns()`, never raw strings; linking a
  street to a district checks that both are in the same city (nothing in the database does).
- `street_key()` (same module, D-039) is what the matcher compares, never stored: type words,
  ordinal suffixes and trailing «ի» out, the head type word returned as a `StreetType` and the
  initials apart (they tell same-surname streets apart). A new type word goes in `_TYPE_WORDS`
  in normal form (a test checks), an abbreviation with its period (only ENA's «պող» is listed
  without, and gets no Latin spellings: `_NO_LATIN`); genitive forms also in `_MODIFIERS`
  (an Armenian one modifies the type word after it, so a last one is the name's own type:
  ENA's «Այգեձոր փ. 1-ին նրբանցքի», D-061).
  Latin spellings of Armenian type words («poxota») are generated from `_LATIN_SPELLINGS`,
  never listed (D-047). Two Armenian letters and a period are initials («Հր.», «Գր.»; never a
  type word: «խճ.»); a lone «ի» after a hyphen is a genitive ending («ՀԷԿ-ի»); words that add
  nothing go in `_FILLERS` («անվան», ENA's «ՀԱ»/«ՀԱԹ» of the Southwest massif) (D-059); another
  spelling of a word that stands in many names goes in `_SPELLINGS` («Դավիթաշեն»): an alias on
  one of them makes the word known, and the others, no longer respelled, are lost (D-064; so
  «Մուշական», «Ազատամարտկների»). After
  changing the rules, check the snapshot's names and aliases that share a key and type
  (LUY-124's build lists them): only spelling variants of one street may; and diff every
  fixture place's targets before and after (D-059: only the intended ones may move).
  Comments and docstrings avoid words made only of look-alike letters (RUF002/003); tests
  write mixed-script strings with `\N{…}` escapes (tool input decodes `\u`).
- Matcher (D-046, `luyska/addresses/match.py`): `load_matcher(session, city_id)` once per run,
  then `match(name)` → matches, best first; `sure_match()` is the one street a name certainly
  means. Several matches, or one below `SURE` (a related type, one letter off, a surname with
  other initials), are candidates: alert all as "possibly your address". Order: own name, alias,
  first names missing; last of all (`How.NUMBERED`, D-065) a typed name without its number is each
  of its numbered streets («Կողբի փողոց»), never surely, and none when they are over `_MAX_SERIES`
  (an area's grid: «Նոր Արեշի փողոց»). The resolver puts such guesses behind everything else a
  name means (`_by_number`: the series, a district, a way found by its name), drops them outside
  the address's district and takes no district from them: check every use of `match()` for them. A wrong or missing match is fixed in the data (an alias in the overrides)
  before the rules; an old name that another entry still has goes under `former`, after checking
  that the whole street was renamed (when a council decision says so and OSM's leftover way lies on
  its line, `merge` it instead, its ru and en names as `aliases`: the old name is then sure,
  D-069), and so does ENA's name for a place that another entry
  carries (the announced district chooses, D-061). New ENA spellings join
  `tests/fixtures/ena/yerevan-street-names.json`, labelled by hand, never from the output:
  every Yerevan name of a saved log or announcement must be there, and a name
  labelled with one street must be a sure match of it (tests; the file's `unsure` lists the
  exceptions, each with why). A label is what the name alone may mean: all streets of a shared
  surname (equal ones by slug; the area or district narrows them in the resolver), a district's
  bare name `[]`. Write the labels before looking at the matcher, from the directory, the
  neighbours in ENA's list and the register; a difference is a gap in the data, the rules or the
  label (D-066). OSM's wrong old name of a street goes by giving it by hand (`aliases`) to the
  street it belongs to: the build then refuses it elsewhere; a bare name that is another street's
  in one district goes there by `merge_in` (and `former`, for the alias). When OSM and the
  register disagree on a renaming, compare the lines, and look for an earlier decision (OSM was late with one, D-067, D-077). A
  misspelling one letter off gets an alias; OSM's own typo a corrected name that `merge`s it
  (LUY-123). Before an alias, probe its initials and shortened forms: «Մոնթե Մելքոնյան
  փողոց» took «Մ. ՄԵԼՔՈՆՅԱՆ փող.» from another Մելքոնյան while the directory had one (D-058, D-076); one with
  an area's name is written as an address, with a comma («Վարդանյան փողոց, Հաղթանակ թաղամաս»): the
  matcher finds it whole only, else either word is taken for a first name (D-074). An area's new
  form («Նոր Խարբերդ») goes on its named streets too, not only the numbered ones (D-082). A name without a type
  word is found only whole, never shortened (it fits every type). A text without a type word or
  a number is a street, not its unnumbered lane of the same name («Շարուրի. 12»). A district's
  name with a house reaches a longer name only inside the district («ԱՎԱՆ թաղ. 12» is no Հույսի
  Ավան: `_of_district` in the resolver). An alias ending in a common
  word («… այգեգործական տարածք») needs that word in `_COMMON` (`match.py`). Initials agree when one
  starts the other (ENA's «Գ.», OSM's «Գր. Հարությունյան»). An alias must stay findable by the
  search (`test_every_old_name_finds_its_street`): own names rank first there, but for an alias typed in
  full, word for word, that is no lane's (D-049, D-070), so a
  prefix ENA adds («ՀԱ») is a `_FILLERS` word, not an alias (D-059).
- Houses (D-048, `luyska/addresses/houses.py`): `parse_houses(text)` reads what follows the
  street's type word → `way` (lane or section before the house: match "<street> <way>" first),
  `ranges`, `unread` (store it as an `UnparsedLine`, never drop it). A range is every number in
  it: ENA names no side. New real forms join the lists in `tests/test_houses.py`.
- Search (D-049, `luyska/addresses/search.py`): `load_search(session, city_id)` once per process,
  then `search(query)` for text a person is still typing; `match()` is for ENA's whole names.
  After a change of the order, run the systematic test (every name finds its own street first).
- Transliteration (D-040, `luyska/addresses/translit.py`): `to_latin` (OSM's English scheme,
  for slugs) and `to_cyrillic` (Russian habits; it reproduces ENA's Russian page) only go out
  of Armenian. Spellings in other scripts are compared by `translit_key()` (never stored),
  composed with `street_key()` for full names: `translit_key(street_key(name).key)`. A key
  finds candidates; exact names rank first. Keep it idempotent, keep both transliterations
  keeping the Armenian name's key (tests), and keep it linear on hostile input: per-word
  loops, no regex that can backtrack over a run, folds that settle in a few passes (a fold
  that removes one letter of a run per pass is quadratic: cap runs inside the loop), input
  read up to `MAX_KEY_TEXT`. The transliterations do not clean: pass cleaned names. After
  changing a rule, re-measure against the snapshot (agreement with OSM's `name:ru` /
  `name:en`, keys shared by distinct streets) and fuzz idempotence and the round trip.

## ENA's emergency log (D-053, `luyska/parsers/ena/emergency.py`)
- `parse_emergency(html, language)` → `EmergencyLog` of `EmergencyRow`s (start in UTC,
  `Settlement` kind/name/`region`, `area`, `street`, `houses` = `parse_houses()` of the rest,
  `subscribers`) and `MalformedRow`s (problem: cells, start, subscribers, address, settlement);
  `ParseError` (`luyska.parsers.ena`) when the page lacks one whole table. Page URLs:
  `page_url(language)`.
- Hostile page: only the table's slice reaches BeautifulSoup (≤ `TABLE_LENGTH`, ≤ `MAX_ROWS`
  rows: each is an outage or a line, every run); nested tables or rows-inside-rows raise
  `ParseError` (cell texts would turn quadratic); the table is found
  by `str.find` of its id, never a regex that retries at every `<table`. New guards get a
  timing test (`test_a_table_of_nested_rows_is_refused_quickly`).
- The street ends with the first type word in small letters (ENA: names in capitals); else a
  last token starting with a digit is the house (with «տուն» or «շենք» after it too).
  A closing «հարակից» leaves the address and sets the row's `beside`: what it names, possibly,
  never a whole district (D-078). Capital type words stay in the name; a comma inside or right after the street marks an
  area. New real forms join `FIXTURE_ROWS` in `tests/test_ena_emergency.py`, plausible ones
  `MADE_UP_ROWS`.
- Settlement types are per language (`ք.`/`գ.` hy, `г.`/`с.` ru): a page in the wrong language
  is all malformed, never parsed. Closing scopes by `source_url`: if `page_url()` changes, move
  the stored open outages to the new URL in the same change.
- Only the Armenian page is stored: `outage_values`, `unparsed_values` and `close_unlisted`
  refuse another language. `content_hash` = source tag + start + `_key(address)` (no case, no
  space beside punctuation), nothing else (never the count: ENA lists an address twice with
  other counts, one outage holds both rows). Never change `_key`: stored hashes would not match.
  Stored texts (raw texts, malformed rows) go through `people_mask(())` cell by cell (a name in
  the address must not take the start or the count), cut after it (a mask lengthens: «ԱՁ» →
  «[…]»); the hashes never. An outage's rows are sorted in its raw text: ENA lists the rows
  of one start in another order from fetch to fetch.
- Expiry: open while listed. `close_unlisted(session, log, url, now)` ends (at the fetch's time)
  the page's open emergency outages it no longer lists; never when the log has no row, more than
  `MAX_MALFORMED_SHARE` malformed, or would end over `MAX_CLOSED_SHARE` of the open ones and over
  `CLOSE_FLOOR`, unless `force` (an int: a person who checked the page allows that many, the
  count the refusal logged; a page that drops more is refused again). Refusals log errors, a
  forced close a warning. The upsert reopens a row listed again (same id, `ends_at` None); `store_emergency`
  closes after it, in the same transaction.

## ENA's planned announcement (D-054, `luyska/parsers/ena/planned.py`)
- `parse_planned(html, Language.HY, now=fetch time)` → `PlannedAnnouncement`: `PlannedDay`s (day,
  `preliminary`, lead) of `PlannedSlot`s (`Region` city / district / marz, `Span`s in UTC, places,
  `notes`, `people`, `unread` items, the lines as written) of `PlannedPlace`s (`area` chain,
  `street`, `houses` = `parse_houses()`, `partial`, the item as written, `review`); lines that
  fit nowhere in `unread` (→ `UnparsedLine`, `MALFORMED`): an undated lead, a clock that is no
  slot, a slot without a list. Armenian only; `ParseError` without one whole span or over a limit.
  A slot keeps its region's line as written (`heading`; "" when the lead or the slot's own line
  names Yerevan).
- Outages (D-056): one per slot and span, `PlannedAnnouncement.by_outage()`. Key (`_list_key`,
  never change it): source, day, region, the slot's lines with each time as «#» (`_KEY_TIMES`,
  the key's own copy of `_TIMES`), casefolded, spaces folded, edge marks out (no NFKC); then the
  span's order among the list's outages (`outage_hash`). `match_spans` gives the orders (D-060):
  the stored outage of the span's start (live first), else a live one left that has not begun
  (a moved time), else the lowest order free; nothing stored, the order the spans appear in. A moved time updates
  the outage; a list repeated at the same time is one outage (2022-08-09's preliminary
  section), at other times several (2026-10-12); one that loses a time keeps the other's.
  Never key parsed places: a better parser would make every listed outage new. The parsed day and region and the slot's lines are still in the key: `test_outage_keys_stay`
  pins every fixture's keys; a change that moves them is a decision (CHANGELOG, decisions: the
  listed outages are stored again). `content_hash` stays internal: never in a URL, the API or a
  page (it hashes unmasked text). `outage_values`: raw text = lead and `heading` through
  `people_mask(())` once each, the lines through `people_mask(slot.people)`; the key is the
  unmasked text's. `MAX_SPANS` a slot (a line of more ranges is unread), `MAX_OUTAGES` a page
  (`ParseError`): each span is an outage holding all the slot's rows.
- `people` holds notes naming persons (D-052's markers; a name right before «ընտանիք», glued
  initials included, and initialled names waiting before the note are theirs): personal data.
  A place left by such a note without houses is partial (one home). Storage drops `people` and
  passes every text it keeps through `people_mask(slot.people)` (a safety net, not a guarantee),
  nothing logs it; `notes`, texts and leads may still carry names ENA printed. A street with its house before a quoted company is a place («Կորի փողոց 12 «…»
  ՓԲԸ»: ENA left the comma out).
- Year: the one nearest to `now`; a written year («2019թ.») wins. Times: «:», «։», «.» for the
  colon, «-ից», «ժամը»; an end at or before the start, `24:00` too, lies on the next day; «Ժամը
  … -ն …» lines are slots. Footers (call centre, safety, «տեղեկացնում է նաև») end the reading
  until the next lead or line of stars.
- Hostile page: a streaming `HTMLParser` reads the span only, counting spans as HTML does (never
  a regex over tags: scripts and attributes fooled it), at most `ANNOUNCEMENT_LENGTH` of markup
  and `TEXT_LENGTH` of text; never BeautifulSoup tree edits (they search siblings, quadratic).
  Per item `LINE_LENGTH` characters, per piece of one `MAX_ITEM_STREETS` streets (each keeps the
  shared houses text, its own part goes in `_Named.way`: a copy of the tail per street took 25 s), `_MAX_AREAS` areas, settlement
  nesting capped; per page `MAX_PLACES`, `MAX_ROWS` (houses times spans) and `MAX_OUTAGES`; per slot `MAX_SPANS`; one houses
  text is read once per slot (memo); quotes
  and brackets get separate stand-in ranges and never leave the module. New guards get a case
  in `test_a_hostile_announcement_is_read_quickly`; keep every loop linear.
- Items: commas split, but a piece goes on the item before when it holds houses («, 45,
  47 շենքերը», a misspelt house word) or a way of its street («; 15փ. 1-34», «, 4 փողոց» after
  «2 փողոց», a lane after a street, «, 2 փողոցները»); a name, a type word, a place noun or an
  institution opens an item. «և» splits before a name, a quote, an institution. A place unless a
  note: subscribers and what is nearby («հարակից», «կից», a note ending at «բաժանորդներ»),
  people, institutions and legal forms (`_INSTITUTION`; legal forms in capitals and whole),
  quoted names not followed by a street's type word, lowercase items. Type words come from
  `type_word(strict=True)` with Armenian articles and plurals; settlements («գյուղ», «քաղաք»,
  «համայնք», «բնակավայր», «տարածաշրջան») make the `area`, a smaller one inside a larger.
- Lists of streets: a plural type word gives one street per number («Ավանեսովի 1, 2
  փողոցները», ranges «7-31» and «1-4-րդ»; before a singular word an ordinal range stays unread), per name waiting before it («Ծերենցի, Միքայելյան, Ջիվանի փողոցներ»), or per way
  of the street before it («Սիլիկյան թաղ. 1, 3 փողոցների»); a street opening with its number
  takes the area's name («Ավան 3-րդ փողոց»); a way takes the street's name when it is its lane
  or the street is numbered, else the area's; a lane after a way that is a street is that
  street's («9-րդ փող. 1-ին նրբանցք, 2-րդ նրբանցքի»), after several streets possibly each one's
  («3, 18 փողոցներ, 1-ին նրբանցք», up to `_MAX_LANE_STREETS`); a block before a named street is its area.
- Look-alikes (D-064): «ստորգետնյա անցում», «տպարան» and ENA's feeders («ՆՈՒՇ բջ 14», `_FEEDER`)
  are notes, and what stands around a feeder is read; «2-րդ շենք» in an area is its building; an
  unnumbered street before «; 1փ. …» is partial and carries the `series` name, which the resolver
  tries when the street is unknown; «Շերամի փ. 1, 3 փողոցներ» are ways of the street; a block's
  number after «name,» is that name's only by `_NUMBERED_BLOCKS` (a test compares it with the
  directory). What only the directory can tell (is «Ա-Բ փողոց» one street or two?) is decided in
  the resolver, not by a list of names here. An odd word may be a real street: ask the register
  before calling it a note («2-րդ շրջադարձային»). A new rule is tried on made-up items beside the
  old version, not only on the fixtures: they hold one form of each.
- `partial`: «մասնակի» and parts of a street; a kind of house without numbers («սեփական
  տներ»), a dropped bracketed remark, text `parse_houses` cannot read (the whole street,
  partially, unlike D-048's log; with a number the text also goes to the place's `review`), a
  bare name, «բացառությամբ» (the area partly, the exceptions a note, people among them still
  people); what an item's end says holds for all of it. New real forms join the lists in
  `tests/test_ena_planned.py` (`FOUND_IN_REVIEW` for review findings).

## Resolver (D-055, `luyska/addresses/resolve.py`, `luyska/parsers/ena/resolve.py`)
- One `Resolver(session)` per run: settlements read at once, a settlement's districts, matcher
  and street districts on first use, then kept; lookups cached per run (an area recurs for
  every item). `resolve(Address)` → `Resolved` (target columns without `outage_id`, `Line`s);
  `merge()` dedupes; `target_values()` / `line_values()` give insert rows (a line of an outage
  needs its hash). ENA: `resolve_row(resolver, row)` (one row per `by_outage()` group),
  `resolve_slot(resolver, slot)` (shared by its spans).
- Hostile text: a name over `NAME_LENGTH` or of characters no directory name holds
  (`_NAME_TEXT`) is never normalised. New lookups go through the gate and the cache; timing
  tests: `test_names_no_directory_holds_are_never_normalised`, `test_a_hostile_log_resolves_quickly`.
- "Possibly your address" is `OutageTarget.partial`: candidates (several matches, or one below
  `SURE`) each get the houses' rows, partial, plus an `AMBIGUOUS_STREET` line. A street target
  has no `district_id` (streets cross districts: `street_district`).
- Order: settlement (name + kind; a `region` or two of a name: `UNKNOWN_SETTLEMENT` until
  «Regions»); areas outermost first (district, another settlement, a block's districts; a missing
  settlement is a line; the settlement itself or anything else ignored; a number-only part takes
  the outer name); "<street> <way>" before the street, sure only when it is that street or
  `is_way_of()` the street the name alone surely means, or found by name or alias when the name
  alone finds nothing (in the district it names); a district's name with no type or a block's
  and no house is the district; then the matcher. A district or area narrows several matches,
  keeps a surer one elsewhere (a present name beats another street's `former` one: both,
  possibly, D-067), never drops them all; when none lies inside, `fuller()`'s that do join them,
  all "possibly". A street found shortened outside the address's district by an area's name (a
  district's, or a district's or block's with a number) is "possibly" too (`_elsewhere`, D-082:
  «Աջափնյակի 2-րդ փողոց» is Kharberd's, or a lost name of Ajapnyak); a block («Գ-3 թաղ.») and a
  surname («Ավետիսյան 2 փողոց») are not. Before all of it "<area> <street>" goes first when it
  surely is one street's name or alias (`_in_area`: «Նոր Խարբերդ», «Նալբանդյան փողոց»).
- A lane the directory lacks of a street it has is that street, possibly, with the lane in the
  house text (`_lane`, behind `_readable`).
- A name joining two streets by a dash («Բագրևանդ-Մոլդովական փողոց») that the matcher does not find is
  both, possibly, when each half with the type word is a sure match (`_two_streets`).
- No street: a village or a district whole (a village partially with a house); never a city
  (D-033), nor a district with a house: `UNKNOWN_STREET`. `Houses.unread` and
  `PlannedPlace.review` make one `UNREADABLE_HOUSES` line; the houses read beside it keep their
  targets. Unknown street: a line, no target.
- `house_text` is shown to everyone: `shown_houses()` keeps a house's words up to the first one
  that may name someone (a capital word, an initial, a quote, another script, small letters that
  are no house word of `_HOUSE_LETTERS`: «41-օրինակյանի»; type words and house letters stay); a cut makes the target partial with an `UNREADABLE_HOUSES` line. The
  way is cut the same way where it is shown (beside a street that is not the way: a name before
  «2 նրբ.» reached the house text), but a street's name stays (`_shown_way`: up to three plain
  capital words a type word follows directly, «ՀԵՐՈՍԻ փող.»); a street found by its way is not
  partial for it. Line texts keep the way as read.
- Lines: the emergency row's address cell; a planned place as read (areas, street, way, shown
  houses), never its list item (notes may name people); slot `unread` items as `MALFORMED`.
  Every text goes through `people_mask()` (planned parser: the slot's people notes by first word,
  quoted names with an initial, bracketed remarks and comma/«և» pieces with a marker, with the
  name words beside them → `PEOPLE`; a line break ends a piece and may stand for a space of a
  note); `outage_values` masks raw texts the same way. At most
  `LINE_LENGTH`, never blank, no NUL; the hash covers outage hash (else page), reason, text.
  New name forms join `test_people_are_never_stored` and the `people_mask` table.
- Marz places and villages: one `UNKNOWN_SETTLEMENT` line each (they wait for «Regions»; LUY-031
  leaves the reason out of its share). Slots naming only companies or institutions: no target,
  no line (notes). Measured on the fixtures: Yerevan emergency outages 284 of 284 with a target,
  planned places 1 182 of 1 205 (2026-12-25); the rest are directory gaps and names a person cannot settle yet.
- «Նոր Խարբերդ» in a Yerevan slot is the city's horticultural area (Kharberd's block and
  streets); with «գյուղ» it is Ararat marz's village, a line (D-063). A name that looks like a
  village's under Yerevan: ask the register before calling it one.

## Storing a run (D-056, `luyska/parsers/store.py`, `luyska/parsers/ena/store.py`)
- Source-neutral: `upsert_outages` (one `ON CONFLICT (content_hash) DO UPDATE` of start, end,
  source URL, raw text, language and `updated_at`, only where one differs: an unchanged page
  writes nothing; ids of unchanged rows by a pre-select, and of rows a concurrent run stored
  by a second; values one per hash), `replace_targets` (the run's multiset against the stored
  one by `TARGET_KEYS`: only differing outages are rewritten, duplicates are repaired),
  `insert_lines` (`ON CONFLICT DO NOTHING`: a stored line stays as the
  admin left it). `_insert()` picks the dialect's INSERT. Nothing commits: the caller's
  transaction is the run.
- ENA: `store_emergency(session, resolver, log, url, now, force=)` (upsert, `resolve_row` per
  `by_outage()` group, malformed rows, then `close_unlisted`); `store_planned(session, resolver,
  announcement, url, now, force=)` (`stored_lists` finds each list's stored outages by hash,
  `by_outage(stored)` matches them; `resolve_slot` once per slot, its targets and lines on
  every span's outage; a slot of notes only keeps its outage; `unread` → `MALFORMED` page
  lines; then `withdraw_unlisted`). Both return `Stored` counts for the run's summary. One
  `Resolver` per run.
- Withdrawal (D-060, `withdraw_unlisted`): a live planned outage of the page that starts after
  the fetch, on a day the announcement still announces, and that the run no longer lists gets
  `cancelled_at` (the fetch's time); never deleted; the upsert clears it when it is listed
  again (same id). A day that left the page keeps its outages (a new announcement), and so
  does one that began. Each day is decided alone; it keeps its outages when more than
  `MAX_UNREAD_SHARE` of the announcement is unread, an unread line holding a time lies in it or
  outside any day (`PlannedAnnouncement.unread_days`), it lists no slot, or its losses pass
  `WITHDRAW_FLOOR` and `MAX_WITHDRAWN_SHARE` of its outages stored by the run of the newest
  loss (`created_at` is the run's fetch time for planned outages: a re-keyed page's new ones
  never dilute the base). Losses: its unlisted coming outages, earlier withdrawals included
  unless their run stored an outage of the day at an overlapping time (an edit). Refused days
  go when `force` (`--force-withdraw`) covers all of them. Each refused day logs an error
  (date and counts), every withdrawal a warning. `stored_lists` reads at most
  `MAX_LIST_ORDERS` orders of a list (beyond: an error).
- A new source: a hash that says what one outage is (times out where the source moves them,
  raw text, not parsed fields), texts masked where they are made, then the three calls. A
  repeated run of a fixture returns `Stored(n, 0, 0, 0, 0)` (`tests/test_ena_store.py`).
- Left: a page of new keys every run adds up to `MAX_OUTAGES` rows each time (LUY-031 alerts);
  a relisted mass of old emergency rows reopens with no cap (LUY-063 alerts no one on a flood);
  a whole day ENA cancels leaves the page and is not withdrawn (D-060).

## A run (D-057, `luyska/parsers/ena/job.py`, `flask parse-outages`)
- `run_ena(session, fetcher, force_close=, force_withdraw=, clock=)`: the run's lock, one fetch of the Armenian
  page (`limit=PAGE_LIMIT`, `MAX_BODY`: what both parsers may read), the fetch's time from
  `clock`, then the parts `ena-emergency` and `ena-planned` (`PARTS`), each one transaction:
  commit when stored, roll back alone when it fails (`_rollback` survives a broken
  connection), the other still runs. One `Resolver`, made by the first part. Parsing runs only
  after the lock: a skipped run costs nothing.
- Lock: one transaction-level advisory lock (`pg_try_advisory_xact_lock`, `_LOCK_KEY`) on a
  connection of its own, its transaction open from before the fetch to after the last part
  (`_LOCK_IDLE` ends it when the process is gone). Never a session-level lock (a pooler in
  transaction mode takes and releases it on different server connections), never one lock per
  part (an older page stored after a newer one reopens what the newer closed). Held → every part
  skipped, logged, exit 0. A session bound to one connection (the `db` test fixture) or SQLite
  takes none; `test_the_lock_keeps_a_second_run_out_on_postgresql` covers it on PostgreSQL.
- Each part runs under `_PART_LIMITS` on PostgreSQL (statement, lock and idle timeouts, by
  `set_config(..., true)`: transaction-scoped, bound values).
- Logged as our own text only: `FetchError`/`ParseError` messages (`str(error)`, never the
  object: it keeps the page and the frames, D-028), database errors by class names
  (`IntegrityError (UniqueViolation)`: their text holds the parameters in development),
  anything else by class, place and our innermost line (`_origin`).
- The command: `flask --app luyska parse-outages [--force-close COUNT] [--force-withdraw
  COUNT]`; one line per part on stdout (`Part.summary()`), exit 1 when a part `failed`. The
  force options are never read from the environment (`allow_from_autoenv=False`: Flask reads
  `FLASK_<COMMAND>_<OPTION>`; set once, it would lift the cap every run). The parsers are imported inside it (0.2 s each web worker would
  pay). The job commits per part, unlike other commands (D-057). Tests:
  `tests/test_parse_outages.py`, a page joined from two fixtures behind `httpx.MockTransport`.

## Outages (D-033)
- `luyska/models/outage.py`: `Outage` (utility, kind, `starts_at`, optional `ends_at`, original
  text + language + source URL, unique `content_hash`) and `OutageTarget` (city; optional
  district, street, inclusive `house_from`–`house_to` with `house_text`; `partial`). Times go in
  through `yerevan_moment()`; `source_url` must be `http(s)://` (it is rendered as a link).
- The resolver keeps a target's street and district inside its city; nothing else checks it.
- An open emergency outage (`ends_at` None) is one ENA still lists (D-053); planned ones always
  have an end.
- A withdrawn planned outage (`cancelled_at` set, D-060) is not coming: queries of live outages
  add `Outage.cancelled_at.is_(None)`; LUY-062's cancellation notice reads it.

## Parsing rules
- Store the raw text + source URL always. Never drop an unparsed line: save it with a reason
  and alert when the unparsed share grows.
- Deduplicate by content hash; repeated fetches must not create duplicates.
- No house number in the announcement → the whole street is affected; mark partial matches as
  "possibly your address" with a link to the original.
- Fixtures (D-052): real pages under `tests/fixtures/<source>/<yyyy-mm-dd>-<lang>.html` (the
  Yerevan day the page was served), cut by `scripts/save_fixture.py`, never edited by hand:
  `sources.json` beside them records URL, time, parts and SHA-256, and a test compares. Parts
  are byte-exact slices, CRLF kept (`-text` in `.gitattributes`); the hidden-character scan
  lets only ENA's private-use quotes pass in them. Add a fixture for every format change or bug:
  `uv run python scripts/save_fixture.py save --lang hy ru` (live; `--part planned` or
  `emergency`); old pages: `captures --lang hy --since 2024`, then `save --lang hy --wayback
  <timestamps>` (repeats are skipped; the Wayback Machine often answers 503: it is retried).
- The repo is public: fixtures must hold no personal data (names, phones, comments) and no
  whole news articles. A part that may name people is not saved (`personal_data()`: sole
  traders ԱՁ / ИП, owners, families, citizens and ENA's «քաղ․ “…”», «“…” բաժանորդը», a quoted
  surname with no legal form or place word, phone numbers, Word's author metadata); companies
  and places named after people stay. A test applies the same rules to every fixture: after
  tightening them, `save_fixture.py prune --delete`. Test those forms with made-up names. Save
  only the announcement part of the page (cut, never rewrite).
