# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog 1.1](https://keepachangelog.com/en/1.1.0/) · Versioning: [SemVer](https://semver.org/).

## [0.3.34] - 2026-12-25

### Added
- The 1st to 4th streets of the Dzor block in Kharberd, its Ajapnyak block and that block's 2nd
  street are in the directory; the Ajapnyak block's 1st street is found as OSM's «Աջափնյակ փողոց
  Խարբերդ» (LUY-152, D-082).
- «Աջափնյակի 1-ին փողոց» and «7-րդ», names of Ajapnyak until 1966, find Arzumanyan and Sisakyan
  streets; the 1st is possibly Kharberd's too, unless the district says which.

### Changed
- A numbered street of a block or district, found by the end of its name only, is "possibly" yours
  when it lies outside the district ENA files it under («Ձոր-3» under Davtashen: Kharberd's).

### Fixed
- Outages on Kharberd's named streets as the city writes them («Նոր Խարբերդ… Կենտրոնական
  փողոց», Antarayin, Nalbandyan, Yeghbayrutyan) reached no one: only the numbered streets had «Նոր».
- A street listed under its area («Նոր Խարբերդ՝ Նալբանդյան փողոց») was a street of that name
  elsewhere, for sure, and «Նոր Խարբերդ՝ Աջափնյակ թաղամաս» the whole district of Ajapnyak.
- A range of streets with an ordinal («1-4-րդ փողոցներ») in ENA's announcement was read as one
  street of no name and reached no one; it is each street of the range, as «1-4 փողոցներ» was.

### Security
- A hostile announcement can no longer make hundreds of thousands of rows (`MAX_ROWS`: 20 000 on a
  page; the largest real one has 606) or slow the parser with lanes after a list of streets; an item
  of too many streets is stored up to its type word, so that no name after it is.

## [0.3.33] - 2026-12-25

### Added
- The streets Yerevan's council named or renamed in 2010–2021 are found by their new names:
  «Լևոն Շանթի» in the Vahagni block (OSM: Vahan Teryan), Shahamir Shahamiryan (Nerkin Shengavit 9th),
  «Սուրբ Գրիգոր Լուսավորչի», Grigor Harutyunyan by his full name, and others (LUY-149, D-081).
- New in the directory: Kasakh, Grigor Tatevatsi, Varaga and Geghama Mountains streets of the Vahagni
  block, Sergey Parajanov Street and Argentina Square.

### Changed
- Nerkin Shengavit's 9th street and Shahamiryanner, and Lepsius 2nd and Usub Bek Temuryan, are one
  street each, no longer two: an outage by either name is surely that street's.
- An outage on «Ձորափի փողոց» is possibly India Street's too: most houses of the old name stand there.
  One on «Շահամիրյանների փողոց» is possibly Hrant Vardanyan Street's, which had the name until 2021.

### Fixed
- Hrazdan Street of Shengavit had a street of Ajapnyak's Vahagni block in it, which is Kasakh Street.

## [0.3.32] - 2026-12-25

### Added
- `scripts/edge_streets.py` lists the streets of villages at the city's edge that a fetch of
  OpenStreetMap brought into the directory; the overrides' new `at_edge` keeps one that is Yerevan's
  all the same (LUY-155, D-080).

### Fixed
- Gevorg Chaush Street is Ajapnyak's alone: Davtashen had it through a street of the village of
  Kasakh.

## [0.3.31] - 2026-12-25

### Changed
- The Russian names of streets and lanes write their place one way: «10-я улица Норагавит», «1-й
  переулок 34-й улицы Нор Ареш», «2-я улица Мушавана» (49 names in Noragavit, Nor Aresh, Nerkin
  Shengavit, Shengavit, Jrashen, Mushavan, Kanaker, Aygestan and Aygedzor, and lanes of Arin Berd and
  Sevan streets and Artsakh Avenue). The search finds either form (LUY-154, D-079).

### Fixed
- `scripts/street_wording.py`: a name with a hyphen that joins nothing («Новый - - тупик») was worded
  otherwise on a second pass, so a build with one would have failed the directory's test.

## [0.3.30] - 2026-12-25

### Added
- Victory Park (Kanaker-Zeytun) and the Nor Marash block (Nork-Marash) are in the directory: ENA's
  «ՀԱՂԹԱՆԱԿ զբոսայգի» and «ՆՈՐ ՄԱՐԱՇ թաղ.» reached no one (LUY-153, D-078).

### Fixed
- A row of ENA's log that ends in «հարակից» (beside the address) reaches the street, lane or place
  it names, as "possibly your address"; without a house number it reached no one.
- A name without a type word and a house («ԴԱՎԹԱՇԵՆ 5», «ԿԻԵՎՅԱՆ 5») no longer means the bridge of
  that name.

## [0.3.29] - 2026-12-25

### Added
- The streets Yerevan's council named or renamed in 2022–2024 are found by the new and the old name:
  Yuri Yerznkyan and Azat Sherents (Davtashen 7th and 8th), Perch Zeytuntsyan, Aghasi Ayvazyan and
  Ghukas Sirunyan (Kanaker 2nd, 3rd and 8th), Ashot Ghulyan (Shahumyan 6th), Stepan and Ruzan
  Kyurkchyan (Nork 15th), Maria Jacobsen by «Արաբկիր 51», the lanes of renamed streets and others
  (LUY-146, D-077).
- New in the directory: Aleksandr Mikayelyan, Emil Dilanyan, Hovhannes Badalyan and Nikol Aghbalyan
  streets, and Nork 2nd Street's 2nd lane.

### Changed
- An outage on «Վերին Անտառային» is possibly each of the seven streets it was divided into: ENA still
  uses the old name, and the followers of the new ones got nothing.
- «Արմենուհի Տիգրանյան» is Arabkir's 41st street (its name in 2023–2026) or Nerkin Shengavit's 14th;
  the announced district chooses.
- Kanaker's 14th and Mkrtich Sargsyan, Silikyan's 10th and Sahak Partev, Nork's 3rd and Tereza
  Mirzoyan are one street each, no longer two.

### Fixed
- Aygestan's 1st street was not found, and OSM's roads of the 1st and 2nd were taken for others.
- «Առաջին նրբանցք» ("first lane") without a street surely meant a lane of Tserents Street.
- The session report of `.claude/` also runs after `/clear`.

## [0.3.28] - 2026-12-25

### Removed
- 33 streets of villages around Yerevan (Argavand, Parakar, Kasakh, Arinj, Jrvezh, Aynthap …) that
  only touch the city's edge, their houses outside it: «Կենտրոնական փողոց», «1-ին փողոց», nine
  streets of Jrvezh's Bagrevand block and others. They come back with «Regions», as the villages'
  (LUY-151, D-076).

### Fixed
- «Բաղրամյան փողոց», «Մաշտոցի փողոց» and «Մելքոնյան փողոց» in Yerevan reach the avenues: each surely
  meant a village's street before, which the search listed first, too.
- «ՄՈՆԹԵ ՄԵԼՔՈՆՅԱՆ փող.» surely is Monte Melkonyan Avenue.
- Zoravar Andranik Street is no longer in Davtashen, nor Paruyr Sevak Street in Ajapnyak.

## [0.3.27] - 2026-12-25

### Changed
- The current Russian names of Nork's and Nerkin Charbakh's streets and lanes write the place one way,
  undeclined: «3-я улица Норк», «1-й переулок 10-й улицы Неркин Чарбах» (15 names). The search
  finds either form, and «улица Норк» now finds Nork Street first (LUY-133, D-075).

### Fixed
- An old name with a number, typed in full, finds its street first: «8-я улица Норк» listed a
  street of Nor Nork's 8th block before Eduard Isabekyan Street.

## [0.3.26] - 2026-12-25

### Added
- ENA's names around Haghtanak reach their streets: «ՀԱՂԹԱՆԱԿԻ 1–4 նրբ.» (lanes of the block's 1st
  street), «ՀԱՂԹԱՆԱԿԻ ՆՈՐԻԿԻ / ՎԱՐԴԱՆՅԱՆ / ԴԵՂՈՅԱՆ փող.» and the summer houses «ՀԱՂԹԱՆԱԿԻ
  ԱՄԱՌԱՆՈՑԱՅԻՆ 1 / 2 տար.». New in the directory: the 1st street's 4th and 5th lanes, the 1st
  Dacha Block and Griboyedov Street's 1st lane (LUY-150, D-074).
- «Նոր Շենգավիթ» in ENA's announcements is Nerkin Shengavit, all 16 streets.
- Old names of two more streets: Zeytun's 2nd (Aram Cholakyan) and Nerkin Shengavit's 5th
  (Mkrtich Sedrakyan); ENA's «Պ. Սաֆարյան անցուղի» is Pavel Safyan Passage.

### Fixed
- A house word after the number of an address without a type word («… 1 տար. 322 տուն») hid the
  house, and the outage reached no one.
- A lane listed after several streets («3, 18 փողոցներ, 1-ին նրբանցք») is possibly each one's; it
  was looked for under the area's name alone.
- Haghtanak's 1st street in Russian: «1-я улица Ахтанака», as its neighbours.

### Security
- A surname in small letters after a house number («41-օրինակյանի») is no longer shown in the
  house text of an outage; the house stays, as "possibly".

## [0.3.25] - 2026-12-24

### Added
- `uv run python scripts/council_namings.py --since 2026-12` lists the decisions of Yerevan's council
  that name or rename a street, block or square, with number, date, link and title, those that
  change such a decision (625-Ն renamed Arabkir's 41st street that way), and titles the site cut
  short. A list that may have lost items stops the run. Checked on all 3 113 decisions of 2009–2026:
  the street directory already has the namings of 2025–2026 (LUY-147, D-073).

### Changed
- The parsers' `Fetcher` takes `hosts=` for scripts run by hand; the app's own list stays ENA only.

## [0.3.24] - 2026-12-24

### Added
- The streets Yerevan's council named for the first time in 2025–2026 are found by their new
  names in ENA's texts and in the search (hy, ru, en): 14 after people (Էդուարդ Ավագյան, Կամո
  Ուդումյան, …) and 20 others in Ajapnyak, Nork-Marash, Nubarashen and Shengavit. Four are new
  names of streets the directory had (the Ulnetsi–Rubinyants and New highways, Kharberd's Dzor
  Street, a lane in Noragavit), so followers of either name get the same alerts (LUY-145, D-072).
- «Ս. Լուկաշինի 1-ին փողոց», as the council writes the Lukashin streets, is a sure match.
- Kharberd's Dzor block, for the outages of its streets the directory lacks.

### Changed
- An outage on «Սարալանջի փողոց» surely reaches the New Highway under Nork-Marash or Erebuni and the
  Saralanj highway under Arabkir; under Kentron it is possibly either.
- «Համբարձումյան փ.» and «Մ. Գրիգորյան փ.» alert each street of that name, possibly, unless the
  announced district holds only one.
- Noragavit's 13th street lane is now its 15th street; the lane's old name still reaches it.

### Fixed
- Argavand village's Saralanj Street was listed as a street of Malatia-Sebastia (the slug
  `saralanj-street` goes), and OSM's road beside Pirumyanner Street as a part of that street.
- «Ձորի թաղամաս» in Shengavit alerted the Korean Gorge block of Arabkir.
- A street name without a type word («Սարալանջի 5») that is one street's own name and another's old
  one alerts both, possibly.

## [0.3.23] - 2026-12-24

### Added
- `uv run python scripts/run_tests.py` runs every test in 43 s instead of 120 s (62 s on
  PostgreSQL): on up to 8 processes with pytest-xdist, then the 26 tests that measure time, marked
  `timed`, alone. CI uses it too (LUY-143, D-071). `uv run pytest` works as before.

### Fixed
- Tests: one that builds the production app left the log on stdout, so four tests of
  `parse-outages` failed when they ran after it; logging is now put back after every test.

### Security
- Logs mask the value of `password=`, `sslpassword=` and `oauth_client_secret=` in a connection
  text or URL; only `user:password@` was masked.
- `TEST_DATABASE_URL` refuses every password or secret in its query, not only `password`: a
  traceback of a connection error would print it.

## [0.3.22] - 2026-12-24

### Added
- ENA's old and short names reach their streets (LUY-132, D-070): «Զեյթունի 4», «5» and «8» are Armen
  Tigranyan, Mkrtich Yaghubyan and Nazaret Surenyan streets, «ՀԱՂԹԱՆԱԿԻ փող.» is the Haghtanak
  block, and «ԷՋՄԻԱԾՆԻ խճ.» is possibly Admiral Isakov Avenue or Ejmiatsin Old Highway, unless the
  announced district holds only one of them. Zeytun's 4th is the least certain. Every Yerevan
  outage of the saved emergency logs now reaches a street, block, station or district.

### Changed
- Street search: an old name typed in full comes before numbered streets nobody asked for
  («Հաղթանակի փողոց», «Արցախի փողոց», «Nork 17th»).

### Fixed
- «ՄԿՐՏԻՉ ՅԱՂՈՒԲՅԱՆ փող.», as ENA writes Yaghubyan Street, reached no one.
- Typing «Արմենուհի Տիգրանյան» in full listed Armen Tigranyan Street first.

## [0.3.21] - 2026-12-24

### Changed
- psycopg 3.3.11 (bug fixes: closed cursors release their results, malformed binary values raise
  `DataError`) and Pygments 2.21.1.

### Fixed
- The README's status line could lag behind the version (0.3.9, 0.3.15): a test compares them.

## [0.3.20] - 2026-12-23

### Added
- The 31 streets Yerevan's council renamed in 2025–2026 are found by their new names, with 19 of
  their lanes, in ENA's texts and in the search (hy, ru, en); 27 were unknown (LUY-144, D-069).

### Changed
- Amiryan Street is King Pap Street and Hrazdan Gorge Street is Nikita Simonyan Street: one street
  each, so an outage under the old name surely reaches the whole street (the slugs
  `amiryan-street` and `hrazdan-gorge-street` go).
- Surnames that two streets now share («Զարյան փ.», «Աճեմյան փ.», «Երզնկացու փ.», «Բաղդասարյան փ.»)
  alert both, possibly, unless the announced district holds only one of them.

### Fixed
- «Կ. Զարյան», «Գ. Խանջյան», «Ա. Սաթյան», «Գ. Եղիազարյան» and «Վ. Բալյան» pointed to other people's
  streets, possibly.
- Saralanj: an outage on «Սարալանջի փողոց» missed the followers of the highway, which is the same
  road in Kentron; it now reaches them, possibly.

## [0.3.19] - 2026-12-23

### Added
- Decision on Yerevan's toponym register (LUY-141, D-068): it has no licence and the law protects
  databases, so it is not imported; single lookups stay as evidence. The council's decisions,
  official documents listed on yerevan.am since 2009, are the source of renamings: 31 streets
  renamed in 2025–2026, 27 of them unknown to the directory by their new names (LUY-144 to LUY-147, LUY-149).
- `docs/register-request.md`: a letter asking the city for permission, for the owner to send
  (LUY-148).

### Changed
- Rules for street data: where renamings come from, how the register may be used, and that an
  official new name is an alias until OSM changes the street's own.

## [0.3.18] - 2026-12-22

### Added
- The product's target is a test (LUY-030, D-067): at least 95 % of the planned announcements'
  places in Yerevan reach exactly the streets a person labelled their names with. Today 97.0 %:
  894 of 922 on 35 announcements of 2017–2026; 26 of the others are names nobody could identify.
- Hand labels for the 350 Yerevan names of the planned fixtures of 2022–2026: 928 names in
  `yerevan-street-names.json`, and a test that a new page's names are labelled too.
- Street directory: Ejmiatsin Old Highway (Kentron), which OSM lacks; «Ավանի 1-ին փողոց»
  (Acharyan), «Երևանցու», «Օգանովի», «Սպենդարյան», «Տալբուխինի», «Զարուբյան», «Ս. Տարոնցի» and
  «Ֆ. Նանսենի» as other names of their streets; the city's name «Մուշական» for Mushavan.
- `scripts/build_streets.py`: `merge_in` gives a name's ways in one district to another entry.

### Changed
- A lane the directory lacks («Նորագավիթ 9-րդ փող. 2-րդ նրբանցքի») alerts its street, possibly,
  with the lane in the house text; it reached no one.
- Shahumyan 16th Street is Vakhtang Ananyan Street (renamed in 2023); the slugs
  `shahumyan-16th-street`, `azatamartikner-street` and `armenuhi-tigranyan-street` go.

### Fixed
- «Արմենուհի Տիգրանյան փողոց» was surely Arabkir's 41st street: OSM swapped two renamings of
  2026-09-08. It is Nerkin Shengavit's 14th; the 41st is N. Musheghyan Street.
- «Ազատամարտիկների փ.» reached one short way beside Azatamartikner Avenue, for sure, and not the
  avenue's followers.
- «Հովհաննիսյան փ.» under Nor Nork reached Shengavit's street, for sure, and not Ashot Hovhannisyan
  Street: now either, possibly, and Shengavit's alone under Shengavit.
- When several streets of a name all lie outside the announced district, one of a fuller name
  inside it is a candidate too (it was only beside a single match).
- Planned announcements: in «9-րդ փող. 1-ին նրբանցք, 2-րդ նրբանցքի» the second lane is the 9th
  street's; it was read as a lane of the 2nd street. A block's numbered street takes its lanes too
  («Նորագավիթ թաղ. 9 փողոց 5, 2-րդ նրբ. 3»), and «Նորագավիթ թաղ. 10 փողոց 1-ին նրբանցքի» reaches
  the 10th street, not only the block.

## [0.3.17] - 2026-12-22

### Added
- Hand labels for the 297 Yerevan names of the planned fixtures of 2017–2021 that had none
  (LUY-138, D-066): 578 names in `yerevan-street-names.json`, and a test that none is missing.
  Of the 391 places of those years without an area or a lane, 390 reach exactly their streets.
- Street directory: V. Surenyants Street (Kentron), which OSM lacks (the city's toponym
  register); «Արցախի փողոց», «Գայի փողոց», «Երկաթգծի», «Կատովսկու», «Իսրաել Օրու» and «Դ. Մալյան
  նրբանցք» as other names of their streets, now sure matches.

### Changed
- Tashkent, Odessa and Parseghov Streets carry their official Armenian names; OSM's misspelt ones
  stay aliases. Tashkent Street's slug is `tashkent-street` (was `tashkend-street`, its lane too).
- «Ներքին Շենգավիթ 9 փողոց» also reaches Shahamiryanner Street, possibly: the city joined the two
  in 2021, OSM still maps both.
- A name without a type word («Շարուրի. 12, 14», «Վաղարշյան 1-3», «Հ. ՀԱԿՈԲՅԱՆ 12») no longer means
  the street's unnumbered lane too: the street alone is meant, for sure when nothing else has the
  name.

### Fixed
- «Սուրենյանց փ. 1-30» of Kentron reached Nazaret Surenyan Street in Kanaker-Zeytun, possibly.
- «ԱՎԱՆ թաղ. 12» was the Huysi Avan block of Davtashen for sure, and «ԱՎԱՆ թաղ. 4 փող. 12» only
  possibly Avan's 4th street: a district's name with a house now reaches a longer name only
  inside that district.
- «Արաբկիր 33 փողոց» also reached Svetlana Grigoryan Street, once the 35th: OSM's old name of it
  is wrong.

## [0.3.16] - 2026-12-22

### Added
- Street matcher (LUY-140, D-065): a name ENA writes without its number («Կողբի փողոց»,
  «Արհեստավորների փ.», «Տիգրան Մեծի նրբ.») reaches each numbered street or lane of its words and
  type as "possibly your address", never as a sure match, and only in the announced district. A
  name with more than 6 numbered streets («ՀԱՂԹԱՆԱԿԻ փող.», 16) is an area's and stays a line for
  review.
- Street directory: «Նուբարաշենի Բ թաղամաս» is an alias of Nubarashen's ten Բ microdistricts.
- 7 names labelled by hand; they leave the overrides' `unidentified`.
- Task LUY-143 (the test suite in parallel).

### Changed
- The planned fixtures' Yerevan places reaching a street: 1 166 → 1 174 of 1 205.
- A lane named without its number after its street («Արտաշատի խճուղու նրբանցք») also reaches the
  street's numbered lanes, possibly; only the street's own followers were alerted.
- `test_a_sure_match_is_never_wrong` asks 98 % of the names of one street (was 95 % of all names
  with a street: a name of several is never sure).

## [0.3.15] - 2026-12-22

### Added
- Street directory (LUY-137, D-064): the 2nd Shrjadardzayin Street of Nor Nork's 8th block, which
  OSM lacks (the city's toponym register); «Նոր Արեշի 1-ին փողոց», Rostovyan Street's name until
  1977, as its alias.
- 8 planned names labelled by hand.

### Changed
- The planned fixtures' Yerevan places reaching a street: 1 154 of 1 210 → 1 166 of 1 205 (five
  "places" fewer: notes, and a district's name that heads its block).

### Fixed
- Planned announcements (LUY-137): underpasses («ստորգետնյա անցումներ»), a printing house and ENA's
  own feeders («ՆՈՒՇ բջ 14») were read as streets; they are notes. The place after a feeder's
  number («ՆՈՒՇ բջ 6 Նոր Խարբերդ …») was lost.
- «Նոր Նորք 7-րդ զանգ.՝ 2-րդ շենք» is the block's building 2; «Նոր Արեշ փ. 1-62; 1փ. 6-15; 4փ. 1-59»
  reaches Nor Aresh (possibly) and its 1st and 4th streets; «Բագրևանդ-Մոլդովական փողոցներին» both
  streets (possibly, with a line for review: the resolver splits a name the directory lacks when
  each half surely is a street); «Շերամի փ. 1, 3, 5 … փողոցներ» Sheram Street, possibly; «Դավիթաշեն, 2-րդ թաղամաս, 13»
  Davtashen's 2nd block.
- «Վարդաշեն 2 փողոց 11-35, 4, 5 փողոցները» lost the 2nd street and made a street of each of its
  houses.
- ENA's spelling «Դավիթաշեն» is Davtashen in every name: alone it reached only the followers of
  Davtashen Bridge, and its blocks only possibly.

### Security
- Planned announcements (LUY-137's audit): two made-up pages took 8 to 12 s to parse (thousands
  of numbers under one long name, a long run of digits); under 2 s now.
- Names of people: a family named right after a place without a comma («Դավիթաշեն Ա. …ի, Բ. …ի
  ընտանիքներ») reached a stored line, and a double surname with a hyphen stayed in the stored raw
  text; both go to the people's notes and are masked.

## [0.3.14] - 2026-12-22

### Added
- Street directory (LUY-136, D-063): Yerevan's own «Նոր Խարբերդ». Kharberd's block and its 1st to
  28th streets answer to the city's official names («Նոր Խարբերդ այգեգործական տարածք» and its
  numbered streets) and to ENA's forms («Նոր Խարբերդ 7 փողոց», «Նոր Խարբերդ այգեգործական 30
  փողոց», «Ներքին Խարբերդ»); new entries: Kharberd 29th to 33rd Streets, which OSM lacks.
- 27 planned names labelled by hand.

### Changed
- The planned fixtures' Yerevan places reaching a street: 1 125 → 1 154 of 1 210
  (`test_most_places_in_yerevan_reach_a_street` asks 95 %, was 92 %).

### Fixed
- Planned outages of Yerevan's Nor Kharberd (its area, 2020-09-21; streets 7 to 31, 2022-08-09;
  Nerkin Kharberd, 2025-04-02) reached no one. Only «Նոր Խարբերդ գյուղ» is the village of Ararat
  marz, which still waits for «Regions».
- Street matcher: common words alone («Այգեգործական 3-րդ փողոց», «Բնակելի թաղամաս») are no longer
  taken for the end of a street's or block's name.
- The house parser's speed test no longer fails at random on a busy computer: it times the best
  of 20 readings, not their sum.

## [0.3.13] - 2026-12-21

### Added
- Street directory (LUY-135, D-062): the planned fixtures' numbered streets settled from
  Yerevan's toponym register (official names, previous names, council decisions). Old names as
  aliases: Nerkin Shengavit's 2nd, 3rd, 4th, 7th and 8th streets (Norayr Karganyan, Benik
  Petrosyan, Levon Hayrapetyan, Koryun Hakobyan, Evgeny Bayburdyan), Avan's 7th street and its
  lanes (Marshal Khudyakov), Aygestan's 6th (Shara Talyan), Arabkir's 35th (Svetlana
  Grigoryan), Zeytun's 10th (Davit Anhaght), Nor Aresh's 26th (Sofia), Nor Aresh 41/1 (the 41st
  street's lane), Sari Tagh's 5th and 6th rows, Noragavit 1st Street's numbered «նրբանցք» (its
  1st to 5th dead ends). New entries: Vardashen 2nd Street, Nork Street, Nork Street 1st Lane, H. Adamyan
  Street.
- 19 more names under the overrides' `unidentified`, each with what was tried (Aygestan 12th,
  the numbered Avanesov streets, Erebuni 11, Nar-Dos 2, Shahumyan 8, Nor Shengavit's and the
  Nor Ugi collective farm's streets); 39 planned names labelled by hand.

### Changed
- LUY-134's entries the register disproves are gone: Tumanyan's 1st passage is Avag Petrosyan
  Street and Baghramyan's 1st passage Silva Kaputikyan Street (aliases now); Nork's lanes take
  the names of 2026-11-17 (H. Adamyan Street keeps its old name as `former`: ENA's «Նորքի 1-ին
  նրբանցք» is possibly either). Slugs `tumanyan-1st-passage`,
  `marshal-baghramyan-avenue-1st-lane`, `nork-1st-lane` and `nork-2nd-lane` are gone (a
  database seeded before keeps their rows: delete them).
- Lvovyan's lane is the register's name of OSM's dead end (an alias; it left `unidentified`);
  Moskovyan's 1st lane also answers to its register name, the 1st dead end.
- The planned fixtures' Yerevan places reaching a street: 1 101 → 1 125 of 1 210
  (`test_most_places_in_yerevan_reach_a_street` asks 92 %); `test_a_sure_match_is_never_wrong`
  counts the names of a directory street (unidentified names are never sure).
- An untyped «Նորքի 122-152» now reaches the Nork block and Nork Street as candidates; a bare
  «ԱԴԱՄՅԱՆ» has a third candidate (H. Adamyan Street); matcher cases pin these.
- `test_a_sure_match_is_never_wrong` asks 95 % (was 85 %) of the names of a directory street.

### Fixed
- Marshal Baghramyan Avenue's 2nd Dead End lies in Arabkir only (it had Kentron too).
- ENA's misspelt lane words «նրբանք» and «նրբանցի» were read as a house: «1-ին փողոցի 3-րդ
  նրբանք» alerted house 3 of the street for sure; `street_key()` now knows them as lanes, and
  the lane is reached (found in review).

## [0.3.12] - 2026-12-21

### Added
- Street directory (LUY-134, D-061): entries OSM lacks, from the city's toponym register, the
  council's 2018 annex or ENA's own rows with houses: Dushanbe Street (Avan), Groghner and
  Arhestavorner 1st and 2nd Streets (Kentron), Jahangir Agha Street (Shahinyan Street's 4th
  lane, renamed in 2016), Malatia Block, Marshal Baghramyan Avenue's 1st Lane and 2nd Dead End,
  Tumanyan 1st Passage, Aram Khachatryan Street's 2nd Lane, Aygedzor Street's 1st Dead End, Nork
  1st and 2nd Lanes, Kocharyan Lane.
- Aliases for ENA's other forms of mapped streets: «Օրբելի» (Orbeli Brothers), «Սև Քարեցի
  Սաքոյի», «Նազարբեկյան փողոց» (the block), «Դանիել Վարուժան թաղամաս», «Նեկրասովի» (Loris-Melikov
  Street's old name), «Անդրանիկ Մանուկյան» and ENA's misspelt «Ա. Մաներկյան», «Սուրբ Աբգար
  թագավորի»; a street's only lane with or without «1-ին» (Glinka, Nansen, Koryun, Moskovyan);
  Nerkin Shengavit 11th Street's dead ends as its «1, 2 նրբանցք».
- 12 more names under the overrides' `unidentified`, each with what was tried (unnumbered names
  of numbered streets, Nubarashen's «Բ» group, a Kond lane, Parakar's street, the Babajanyan
  gardens); 41 planned names labelled by hand in `yerevan-street-names.json`.
- Tasks LUY-140 (a name without its number reaches each numbered street as a candidate) and
  LUY-141 (the city's toponym register as a directory source).

### Changed
- `street_key()`: an Armenian genitive type word with no type word after it is the name's own
  type, not a modifier: ENA's «Այգեձոր փ. 1-ին նրբանցքի» is a lane; five planned ways now reach
  their lane instead of the street with «1-ին նրբանցքի» as house text.
- `former` in the overrides also takes a source's name for a place another entry carries: the
  announced district chooses between them.
- The planned fixtures' Yerevan places reaching a street: 1 067 → 1 101 of 1 210
  (`test_most_places_in_yerevan_reach_a_street` asks 90 %).
- The slug `artashes-shahinyan-street-4th-lane` became `jahangir-agha-street` (no page uses
  slugs yet; a database seeded before keeps the old row: delete it).
- «Ա.ՄԱՆՈՒԿՅԱՆ» was Alek Manukyan Street for sure; with Andranik Manukyan's name on
  Malatia-Sebastia's Manukyan Street it is either (found in review, kept: both exist).

### Fixed
- ENA's «Դ. Վարուժանի փողոց» under Avan (and «Ավան՝ Դ.Վարուժան փ.») reached Daniel Varuzhan
  Street in Malatia-Sebastia for sure; it is Avan's Varuzhan block. Without a district both are
  now candidates, the full «Դանիել Վարուժանի» too; Malatia-Sebastia's heading keeps the street
  alone (tested in review).

## [0.3.11] - 2026-12-21

### Added
- Withdrawn planned outages (LUY-131, D-060): `Outage.cancelled_at` (additive migration),
  set at the fetch's time on each coming planned outage of a day the page still announces
  that the run no longer lists; never deleted, and live again (same id) when listed again. A
  day that left the page and an outage that began are never withdrawn. Each day is decided
  alone: it keeps its outages when more than 5 % of the announcement is unread, a line holding
  a time is unread in it, it lists no slot, or it would lose more than 2 and more than a
  quarter of its coming outages (earlier withdrawals counted, edits not), unless `flask
  parse-outages --force-withdraw COUNT` allows that many (the count the refusal logged; never
  read from the environment). Refused days are logged as errors, withdrawals as warnings.
- `PlannedAnnouncement.unread_days`: the day of each unread line holding a time.
- New planned outages take the run's fetch time as `created_at`.
- `Stored.withdrawn`; each part's summary line ends with ", N withdrawn".

### Changed
- A planned list's times are matched to its stored outages by start, then a moved time to a
  live one left that has not begun, then a new outage (`match_spans`); outage keys of a first
  run are unchanged (`test_outage_keys_stay`).
- `tests/test_db.py` reads a CREATE TABLE's parts at the commas outside brackets: SQLite puts a
  column `ADD COLUMN` adds after the last one. The migration uses plain ALTERs, not batch mode.
- `store_planned` takes the fetch's time and `force` (both optional: old calls still work).

### Fixed
- A list repeated at two times that lost one gave the remaining time the lost one's outage (a
  false "moved") and kept its own; a list that gained an earlier time moved its outage there.
- A slot ENA re-listed with other streets kept its old outage beside the new one.
- A list's moved time could take an outage that had already begun, rewriting what happened
  (found in review).

## [0.3.10] - 2026-12-21

### Changed
- `street_key()` (LUY-130, D-059): two Armenian letters and a period are initials («Հր.Քոչարի»,
  «Եր. Քոչարի», «Եզ. Կողբացի»; never a type word such as «խճ.»); a lone «ի» after a hyphen is a
  genitive ending («Քանաքեռ ՀԷԿ-ի»); «անվան» and ENA's «ՀԱ»/«ՀԱԹ» of the Southwest massif go;
  ENA's «պող» without its period is an avenue (no Latin spellings).
- The matcher: initials agree when one starts the other (ENA's «Գ.», OSM's «Գր.»).
- The planned fixtures' Yerevan places reach a street 1 067 of 1 210 times (1 056); no other
  place or log row changed its targets.

### Fixed
- «Գր. Լուսավորչի փող.» found no street; it is Grigor Lusavorich Street.
- A name of a lone abbreviated type word («թաղ.», «նրբ.») was Սարի Թաղ թաղամաս or a lane
  «… նրբ» for sure; it matches nothing now (found in review).

## [0.3.9] - 2026-12-21

### Added
- Street directory (LUY-123, D-058): Freedom Square and the Circular Park (Kentron), Zakaria
  Kanakertsi Street (Kanaker-Zeytun) and Nork Block (Nork-Marash), which OSM lacks (evidence:
  the rows ENA lists at the same start, its announcements, and for Zakaria Kanakertsi news
  reports); aliases for ENA's spellings «Բագրատունյանց», «Սասունցի Դավթի», «Արամ Չոլաքյան» and
  «Ռուսթավելի». 1 354 entries.
- `data/street_overrides.json` has an `unidentified` section: names a source writes that no
  entry may be given yet, each with where it was seen and what was tried (ԳՈՐԾԿՈՄԻ, ԶԵՅԹՈՒՆԻ
  4 and 8, ԷՋՄԻԱԾՆԻ խճ., ՀԱՂԹԱՆԱԿԻ); `scripts/build_streets.py` reads and checks it.
- Tests: every Yerevan name of the saved emergency logs is labelled by hand in
  `yerevan-street-names.json` (17 names added) and reaches a target unless unidentified; a
  row without area or way reaches exactly its labelled streets; a name labelled with one street
  is a sure match, but for the labels' `unsure` list («ՄՈՆԹԵ ՄԵԼՔՈՆՅԱՆ փող.», «ՀՈՎՀԱՆՆԻՍՅԱՆ
  Հ. փող.», each with its reason); a name labelled without one is a whole district or
  unidentified, and an unidentified one matches nothing.

### Changed
- The 2026-12-20 log's Yerevan outages reach a target 283 of 284 times (279 before), 11 more
  of them sure; the planned fixtures' Yerevan places 1 056 of 1 210 (1 052).

### Fixed
- OSM's «Ֆիզկուլտուրնիկերի փողոց» is shown as «Ֆիզկուլտուրնիկների փողոց»; the misspelling
  stays an alias (same slug).
- The matcher no longer finds a name without a type word by its last words: a bare «ՃԱՌԱԳԱՅԹ»
  was Հյուսիսային ճառագայթ for sure, and «ԱՅԳԻ» would have been the Circular Park's (found in
  review).

## [0.3.8] - 2026-12-20

### Added
- `flask parse-outages [--force-close COUNT]` (LUY-029, D-057): fetches ENA's Armenian page once
  and stores its emergency log and planned announcement, each part in its own transaction (a
  failed part rolls back alone; the other still runs); one line per part on stdout, exit 1
  when a part failed. Service: `luyska.parsers.ena.job.run_ena()`, for the cron endpoint too.
- The run's lock: one transaction-level PostgreSQL advisory lock on a connection of its own,
  from before the fetch to after the last part; a run that finds it held stops before the fetch
  and exits 0. Statement, lock and idle timeouts on each part; an idle timeout on the lock.
- `--force-close COUNT`: after checking the page, a person lets up to COUNT unlisted emergency
  outages end at once beyond D-053's cap (the refusal logs the count); never read from the
  environment.
- `emergency.MAX_ROWS`: at most 10 000 rows in ENA's emergency table.

### Changed
- `close_unlisted(force=…)` and `store_emergency(force=…)` take a count instead of a flag; a
  forced close is logged as a warning.

### Fixed
- ENA lists the rows of one start in another order on every fetch: an outage holding several
  rows counted as changed every other run. Its rows are sorted in the raw text (found running
  against the live page).

## [0.3.7] - 2026-12-20

### Added
- Storing a run (LUY-028, D-056), `luyska.parsers.store`: `upsert_outages()` (one
  `INSERT … ON CONFLICT (content_hash) DO UPDATE` of start, end, source URL, raw text and
  language, only where one differs, `updated_at` set by it), `replace_targets()` (an outage's
  targets rewritten only when the run's differ: an alias learned since, a better parser) and
  `insert_lines()` (`ON CONFLICT DO NOTHING`); `Stored` counts for a run's summary. PostgreSQL
  and SQLite.
- ENA's runs, `luyska.parsers.ena.store`: `store_emergency()` (an emergency row listed again
  reopens its outage, same id; `close_unlisted()` after the upsert, same transaction) and
  `store_planned()` (a slot resolved once, its targets and lines on each span's outage; lines
  that fit nowhere stored as `MALFORMED` lines of the page). Three runs on the same page store
  nothing new.
- Planned outages: `PlannedAnnouncement.by_outage()` and `planned.outage_values()`. An outage is
  a slot's span, keyed by the day, the region and the slot's lines without their times, so a
  time ENA moves updates the stored outage; a list repeated at the same time (a day both
  announced and in the preliminary section) is one outage, at other times several. Its raw text
  is the day's lead, the region's line and the slot's lines, so it can be read again (LUY-102).
- `PlannedSlot.heading`: the region's line as written. `MAX_SPANS` (8 a slot) and
  `MAX_OUTAGES` (1 000 a page) in the planned parser. `resolve.TARGET_KEYS` (public).
- `test_outage_keys_stay`: a digest of every Armenian fixture's outage keys, so a change that
  would store every listed outage again cannot pass unnoticed.

### Changed
- Stored texts of ENA's pages go through `people_mask()` (D-052): a planned outage's raw text
  (the lead and the region's line on their own, the lines with the slot's people notes), the
  emergency log's raw texts and malformed rows cell by cell; hashes stay those of ENA's text.
- `people_mask()`: a line break ends a piece, and a note may span one.

### Fixed
- A module-level mask of the emergency log's addresses kept every address it ever masked (a
  leak in a long-lived worker); each row gets its own.
- A name before a lane (««…» ԱՁ 2 նրբ. 6» in the log) reached `OutageTarget.house_text`, which
  everyone sees: the way is cut before such a word as house texts are (partial, with an
  `UNREADABLE_HOUSES` line), where it is shown; a street's name in it stays («ԱԵՐԱՑԻԱ թաղ.
  ՀԵՐՈՍԻ փող. 5»).

### Security
- One planned line of thousands of time ranges multiplied a slot's targets, lines and text into
  gigabytes per run: at most 8 spans a slot (more: the line is unread) and 1 000 outages a page
  (`ParseError`).
- A malformed emergency row that masking made longer than `LINE_LENGTH` would have failed every
  run while ENA listed it: masked texts are cut after masking.

## [0.3.6] - 2026-12-20

### Added
- Resolver (LUY-027, D-055), `luyska.addresses.resolve`: an address as a source names it →
  `OutageTarget` columns and `UnparsedLine`s with a reason. One `Resolver` per run reads each
  settlement's districts, street matcher and street districts once. A sure street gets its
  houses; several matches, or one below sure, are each "possibly your address" (`partial`) with
  an `AMBIGUOUS_STREET` line. A lane or dead end («ԱՃԱՌՅԱՆ փող. 2 փակ. 6») is matched before the
  street, and sure only when it is a way of the street the name surely means (or the name alone
  finds nothing and the way is found by its own name). A district's name
  without a house («ԴԱՎԹԱՇԵՆ թաղ.») is a district-level target, compared by `street_key()`
  («Նորք Մարաշ» = «Նորք-Մարաշ»), never a station or road of that name. The announced district
  or an area narrows several matches, keeps a surer one elsewhere and never drops the only one; a
  sure bare surname outside it is only possible when a fuller name lies inside (Վարդանյան,
  Գևորգ Վարդանյան). Unknown settlements (all villages for now, and any named with a region),
  unknown streets and unreadable houses become lines; a whole village may be hit, a whole city
  never.
- ENA's adapters, `luyska.parsers.ena.resolve`: `resolve_row()` for an emergency row,
  `resolve_slot()` for a planned slot (in Yerevan, in the heading's district; a marz's places are
  `UNKNOWN_SETTLEMENT` lines until «Regions»; a place's line is the place as read). On the
  fixtures, 279 of the 284 Yerevan outages of the 2026-12-20 log and 1 052 of the 1 210 planned
  places in Yerevan reach a target; the rest are directory gaps (LUY-123, LUY-130).
- `StreetMatcher.fuller()` (the streets a name may mean with first words before it) and
  `StreetMatcher.is_way_of()` (whether a lane belongs to a street, by its names).
- `people_mask()` in the planned parser: what storage puts every text of a slot through.

### Changed
- `PlannedPlace.review` holds house text with a number the planned parser could not read; it
  was in the slot's `unread`, which now holds only items that could not be read at all.

### Fixed
- Planned announcement: a street and its house before a quoted company with no comma between
  («Կորի փողոց 12 «…» ՓԲԸ») were a note, so the street had no outage; a name right before
  «ընտանիք» («Արամ …ի ընտանիք», glued initials too) stayed in the houses; initialled names
  listed before a note on people were places; people among the exceptions of «բացառությամբ»
  were plain notes; «եւ» inside one name of two people became «և». A place left after a note
  on one family's home is partial, not the whole street.

### Security
- A target's house text, shown to everyone, never holds a name: it stops before any word that
  may name someone («12 Ա.Օրինակյանի», «12 «…» ԱՁ»: D-048 keeps what follows a number), and the
  cut text goes to review instead (D-055).
- Stored lines leave people out (D-052): lines of planned places are the place as read, and every
  line passes `people_mask()` (notes the parser found, quoted names with an initial, remarks,
  pieces with a marker of people and the names beside them), in time linear in the text.
- The resolver never normalises a name longer than any in the directory or made of characters
  none holds (NFKC is quadratic on some runs, D-040), and looks each text up once per run: a page
  of 1 000 places under areas of U+FDFA took 51 s, now under 0.2 s.

## [0.3.5] - 2026-12-20

### Added
- Parser for ENA's planned announcement (LUY-026, D-054), `luyska.parsers.ena.planned`:
  `parse_planned()` reads the Armenian text into days (the year nearest to the fetch; the
  preliminary section's days flagged), regions (Yerevan, its districts since 2026, marzes), time
  slots (an end past midnight or at `24:00` on the next day; several ranges in one slot) and per
  slot places, notes and, apart, notes naming people. A place is a street, block or settlement
  with its area (a block of Yerevan, a settlement, a block before a street) and `parse_houses()`
  of the rest; lists of streets become one street each with the name before them («Ավանեսովի
  1, 2 փողոցները», «Սիլիկյան թաղ. 1, 3 փողոցների», «Արեշ 4փ. …; 15փ. …»); «մասնակի», parts of
  a street, kinds of house without numbers and «բացառությամբ» make places partial.
- The old formats of the fixtures read too: «։» in times, digits split across Word's runs,
  Word's conditional comments, one block for all of Yerevan, a year in the lead, private-use
  quotes, an empty announcement. All 35 announcements parse: 70 days, 722 slots, 3 153 places
  (1 211 in Yerevan), 841 notes; what fits nowhere is kept as unread, never dropped.
- ENA's planned abbreviations «փ.», «զանգ.», «անց.», «միկրո.» are street type words for
  matching; `type_word(strict=True)` wants an abbreviation's period.
- House numbers read the planned announcement's forms: the article («շենքերը», «տները») and the
  kind of house («սեփական», «բնակելի», «բազմաբնակարանային»), dormitories and barracks.

### Fixed
- «16 շենքի 7-13 մուտքերը» was read as houses 7 to 13; it is house 16 (an article on the word
  for entrances).
- A one-letter abbreviation without its period is no type word: the emergency log's capital
  «ԱՂԱՅԱՆ Փող.» stays one word, and a leading «Փ.» stays an initial.

### Security
- The planned announcement is hostile input (reviewer and security-auditor agents, two passes
  each): a streaming `HTMLParser` reads only the span and ends where HTML ends it (a script or
  an attribute holding `<span>` fooled a pattern), within 2 MB of markup and 300 000 characters
  of text; per item 2 000 characters and 60 streets, per page 5 000 places; a houses text is
  read once per slot (one short item fanned out into thousands of reads: minutes and GBs on a
  300 KB page); the area is read once, type words are checked before normalising (NFKC makes 18
  characters of one U+FDFA), loops replace recursion, the lists of numbers in house texts are
  bounded; people's names go to a field of their own (`people`) so that storage can drop them.

## [0.3.4] - 2026-12-20

### Added
- Parser for ENA's emergency log (LUY-024, D-053), `luyska.parsers.ena.emergency`:
  `parse_emergency()` reads the table into rows — start (Yerevan time, stored in UTC),
  settlement with its type and old district, an area inside it, the street, block or station,
  and `parse_houses()` of the rest, so a lane, dead end or street inside a block stays apart as
  the `way`; blocks without a type word take their last number as the house («ԴԱՎԹԱՇԵՆ-4 41»),
  glued type words are set apart. All 2 235 rows of the four fixture logs parse; a row that
  does not fit becomes an unparsed line, a page without the whole table raises `ParseError`.
- `outage_values()` and `unparsed_values()`: one outage per start and address of the Armenian
  page (an address ENA lists twice at one start is one outage holding both rows), one line per
  distinct malformed row, keyed so the next fetch finds them.
- Expiry of open-ended outages (D-053): `close_unlisted()` ends, at the fetch's time, each open
  emergency outage the log no longer lists, through the index on `ends_at`; a page that lists
  nothing or more than 5 % malformed rows closes nothing.
- `luyska.parsers.ena`: `page_url()` per language and `ParseError`.

### Security
- The emergency log is hostile input (reviewer and security-auditor agents): settlement types
  per language, so a Russian page read as Armenian stores and closes nothing; an outage key
  without case or spaces beside punctuation, so a respaced page changes no outage; closing more
  than half of the open outages (and over 200) at once needs `force` and logs an error, so a
  paged or cut page cannot tell everyone that power is back; only the table's own slice is
  parsed (≤ 1.5 MB), nested tables and rows are refused (they made parsing quadratic), and
  years outside 2010–2099 are malformed (ASP.NET's empty date crashed the parse).

## [0.3.3] - 2026-12-20

### Added
- ENA fixtures (LUY-023, D-052) in `tests/fixtures/ena/`: 34 distinct Armenian planned
  announcements from 2017 to 2026 (Wayback Machine captures and today's page) and 2 Russian
  pages; emergency logs of hy and ru fetched together on 2026-12-20 (933 rows each) and older hy
  logs of 2020-01-31 and 2025-03-25. `sources.json` records each file's source URL, time,
  parts and SHA-256; tests check the hashes, names, parts, ≥ 30 announcements and that hy and
  ru list the same rows.
- `scripts/save_fixture.py`: `save` cuts the announcement parts out of the live page (through
  the app's fetcher) or a raw Wayback capture, byte for byte, names the file by the Yerevan day,
  skips repeats and existing files; `captures` lists the Wayback Machine's captures; `prune`
  lists (and deletes) fixtures that newer rules refuse. Its Wayback client follows a redirect
  only to the same capture, bounds each request in wall-clock time, refuses compressed answers
  and retries a busy archive (503s skipped 30 of 70 captures on the first run).
- LUY-129: collect current-format announcements from the live page.

### Changed
- ENA fixtures keep their CRLF line endings (`-text` in `.gitattributes`).
- The hidden-character scan lets ENA's private-use quotes (U+F6B6, U+F6B7) pass in recorded
  ENA fixtures only, and now also flags control characters other than a tab (ESC, BS, C1, a CR
  outside CRLF).

### Security
- No personal data in the public repo (D-052): ENA's announcements name sole traders, owners
  and citizens, so a page part that may name people, give a phone number or carry Word's author
  metadata is not saved, and a test applies the same rules plus a word list of its own to every
  fixture. The reviewer and security-auditor agents found 9 such pages the first marker list
  missed (ENA's short «քաղ․», names with no marker word, words split by Word's tags); all were
  removed before the first commit.

## [0.3.2] - 2026-12-19

### Added
- Fetcher for the parsers (LUY-022, D-051), `luyska.parsers.fetch.Fetcher`: one client per job;
  only `https://` URLs on an allow-list (`www.ena.am`), redirects followed and checked by us;
  conditional GET (`Validators` → a 304 gives no content); 429, 5xx, timeouts and network
  errors retried 3 times with backoff or `Retry-After` up to 30 s; a 20 s wall-clock limit per
  attempt (connect, TLS, redirects, headers and body: an `httpx.AsyncClient` under
  `asyncio.timeout`); 4 MB cap, `identity` only; charsets from a fixed table; only
  `FetchError`, with our own text, leaves it. ENA sends no ETag or Last-Modified and no
  compression (checked 2026-12-19).

### Fixed
- Tests left SQLite connections of the apps they build open until garbage collection
  ("ResourceWarning: unclosed database", 7 per run): an autouse fixture disposes their engines.

### Security
- The reviewer and security-auditor agents' findings on the fetcher, each with a regression
  test: an `xn--` host (also in a redirect) raised an IDNA error quoting it, past every handler;
  headers sent a byte at a time or endless `100 Continue` responses held a synchronous client
  forever; a malformed `Location` was retried; a server-named codec (`punycode`) or charset
  name could cost hours of CPU or grow a process-wide cache; a handshake cut by the deadline
  left its socket open, and a log record holding the exception kept it so.

## [0.3.1] - 2026-12-19

### Changed
- ruff 0.17.7 → 0.17.8 (lower bound raised); transitive: soupsieve 4.1.5 → 4.1.6. `uv audit` finds
  no known vulnerabilities in the 45 locked packages; no open Dependabot alerts; both pinned
  Actions are the latest releases.

### Fixed
- `[build-system]` allows `uv_build` 0.14 (`>=0.14.0,<0.15.0`, D-050). uv 0.14.0 was installed
  while the range stopped below it, so uv fetched an older backend from PyPI instead of using its
  bundled one: a build without network or cache failed ("uv-build was not found in the cache").
- The session report names a uv outside that range (`uv_build_note()`, D-050); it compared uv
  only with the newest release, so uv 0.14.0 arrived unreported. A range it cannot read, or two
  `uv_build` entries, give a note too; a pyproject.toml it cannot read (not UTF-8, nested too
  deep) is skipped and never costs the rest of the report.

## [0.3.0] - 2026-12-17

Closes the milestone "Address directory (Yerevan)".

### Added
- Street search (LUY-021, D-049), `luyska.addresses.search`: the beginning of a name in Armenian,
  Russian or Latin letters → streets, best first, in about a millisecond. «Баг», "Bagh", «Բաղ»
  and "Bagramian" find Բաղրամյան; words in any order, old names, type words that only choose the
  order, unfinished digraphs ("Z" of "Zh") and whole addresses («г. Ереван, ул. Абовяна, д. 5»)
  are understood; a first name the directory lacks («Ованес Туманян») does not stop it.
- `translit_prefixes()`, `name_words()`, `has_ordinal()` and `starts_type_word()`, its helpers.

## [0.2.15] - 2026-12-17

### Added
- House-number parser (LUY-020, D-048), `luyska.addresses.houses.parse_houses()`: houses, letters,
  slashes, lists and ranges as ENA writes them and people type them in three languages, a lane or
  section before the house («2 փակ. 6»), rooms and flats (personal data) left out, and whatever is no house
  (a kiosk) kept as unread. `target_columns()` gives the columns of `OutageTarget`. Of the 788
  rows with a street type in ENA's log of 2026-12-17 all but 6 kiosks are read.
- `normalize.type_word()`: the street type one word names, with or without its period.

## [0.2.14] - 2026-12-17

### Added
- `street_key()` knows Armenian type words typed in Latin letters (LUY-127, D-047): "Baghramyan
  poghota", "Baghramyan poxota", "Komitasi poghots" and "Saryan nrbancq" get the key and type of
  the Armenian names; so do genitives ("Gogoli poxoci nrbancq"), "1-in" and "9-i" for «1-ին» and
  «9-ի», "nrb." and "pak.", and apostrophes inside a Latin word ("p'oghots'").

## [0.2.13] - 2026-12-17

### Added
- Street matcher (LUY-019, D-046), `luyska.addresses.match`: an Armenian name as ENA writes it →
  the streets it may mean, best first, each with a confidence. It knows old names, dropped first
  names, initials, missing type words and words one letter off; several or unsure matches are
  candidates, never a silent pick. All 149 real spellings of
  `tests/fixtures/ena/yerevan-street-names.json` (labelled by hand) come out right, the nine that
  are no street of the directory included.
- `former` in `data/street_overrides.json`: an old name that a leftover segment still carries.
  ENA's «ԱՄԻՐՅԱՆ» reaches Ամիրյան and Պապ Թագավորի.
- Aliases Ծովակալ Իսակովի, Գյուլիքևխյան, Զարյան, Սիլիկյան խճուղի (the old and the new highway)
  and Հովհաննես Բաղրամյան, as ENA shortens or words them.

### Changed
- `street_key()` folds the genitive «ու» of names in «ի» (Երևանցու = Երևանցի), separates a block's
  letter and number («Գ1» = «Գ-1») and knows «մ/շ» and «մկշ.» (microdistrict). No two streets of
  the directory share a key because of it, and the built directory is the same.
- The build lists a new entry whose name shortens or extends another's, which would take the short
  form ENA uses from it.

### Security
- An OSM `old_name` without a type word («Մաշտոցի») passed the build's check for short forms of
  other streets without a review line: one hostile way could have drawn the alerts of Մեսրոպ
  Մաշտոցի պողոտա. Found by the security-auditor agent; the committed directory held no such alias.

## [0.2.12] - 2026-12-17

### Added
- `flask seed-addresses` (LUY-016, D-045) loads Yerevan, its 12 districts, 1 350 streets, blocks
  and stations and 260 aliases into the database. It may run any number of times: rows are
  matched by slug, keep their ids and are written only when something differs. What left the
  directory stays and is listed; aliases learned from other sources stay; every stored norm is
  recomputed, so a run after a change of `normalize_name()` leaves none stale.
- `src/luyska/addresses/data/settlements.json`: cities and villages by slug, with names, kind and
  marz. Villages that share a name carry their marz in the slug (checked).
- `luyska/cli.py`, the home of the app's commands.

### Fixed
- The `luyska` command pointed to `flask --app luyska --help`, which printed a traceback instead
  of the app's commands; it names `flask --help` now.

## [0.2.11] - 2026-12-17

### Fixed
- CI was red since LUY-014: a test expected the JSON parser to give up on 100 000 nested
  brackets, which it does on Windows only; Linux reads them and refuses the answer as no object.
  `/finish-task` now looks at the last CI run before it pushes.

## [0.2.10] - 2026-12-17

### Added
- One wording for the English and Russian names of the street directory (LUY-128, D-044):
  `scripts/street_wording.py` rewrites OSM's names. English: one word per type, capitalised
  ("Koryun Street Dead End", not "street deadlock"), right ordinals ("3rd", not "3nd" or "3-rd"),
  the Armenian word order ("Kharberd 10th Street"). Russian: type words in full and in small
  letters, «1-й» / «1-я», type first («1-й переулок 4-й улицы Аван»).
- `words` in `data/street_overrides.json`: one spelling per place or person (Kanaker, Davtashen,
  Sari Tagh, Nerkin …); the build lists a spelling that no name has.
- Every entry has a Russian and an English name (28 and 10 were missing).
- `street_key()` knows "dead end", "dead-end", "deadend" and "cul de sac".

### Changed
- 363 slugs, rebuilt from the new names before any is public (`kanaker-5th-street`,
  `nor-nork-1st-block`); from now on they stay. Streets, districts and Armenian names are the same.
- Names set by hand follow the same wording (a test checks the whole directory).

### Fixed
- About 200 names corrected by hand in `data/street_overrides.json`, each with its reason:
  wrong or missing parts (Athens Street was «Atenk», lanes of an avenue called a street's, the 8th
  lane of Sari Tagh called a lane of its 8th street), established spellings (Budapest, Barbusse,
  Henri Verneuil), undeclined or wrongly declined people's names in Russian.

### Security
- Found before release by the security-auditor agent: rewording would have left OSM's own
  spelling of a street's name free for another street's `old_name`, without a review line. Every
  spelling of a current name is protected now, names corrected by hand included, and reworded
  names pass the loader's checks (characters, script, length) again.

## [0.2.9] - 2026-12-17

### Added
- Yerevan's 12 districts (LUY-015, D-043): `yerevan_streets.json` has a `districts` map (slug →
  Armenian, Russian and English name). The slugs are pinned beside the OSM relation ids in
  `scripts/fetch_streets.py`; names are OSM's unless `data/street_overrides.json` corrects them
  in its new `districts` section (Nor Nork, Nork-Marash, Kanaker-Zeytun, «Аджапняк»).
- The build stops when a district lacks a name in one of the languages or shares one with another
  district, and prints what changed in the districts before the streets.

### Changed
- Streets in the directory, and `districts` in the overrides, name districts by slug instead of
  OSM relation id; the links, names, slugs and aliases of all 1 350 entries are the same.

### Security
- A district's or the city's name in OSM can no longer become a street's alias or its Russian or
  English name, in any language, spelling (OSM's, ours, the committed one) or wording
  («վարչական շրջան», «район»); only the current Armenian names were checked. No entry was
  affected. A district cannot take the city's name either.

## [0.2.8] - 2026-12-17

### Added
- Yerevan's street directory (LUY-124, D-042): `src/luyska/addresses/data/yerevan_streets.json`,
  shipped in the wheel — 1 350 entries (1 242 streets, 98 blocks, 10 metro stations) with
  Armenian, Russian and English names, slugs, districts and 262 aliases (old names, spelling
  variants), under the ODbL, © OpenStreetMap contributors. 40 of the 50 ENA names of
  `docs/street-sources.md` resolve by key alone, «Լենինականի» among them.
- `scripts/build_streets.py` builds it from the OSM snapshot and `data/street_overrides.json`
  (hand-made corrections, each with its reason) and prints a review list and the difference from
  the committed file; `--dry-run` writes nothing. Entries keep their slugs when OSM changes a
  name.
- 165 tests: every rule of D-037, the overrides file, the command, and the committed directory.
- `osm_snapshot.language_of()`: the language whose script a name is in.

### Changed
- `osm_snapshot.diff_summary()` lists removed and changed entries before added ones, shows what a
  list gained and lost, and cuts nothing with `limit=0`; `character_problem()` is public.
- README: the licence section says the street data is ODbL. CI also runs for changes in `data/`.
- TASKS: LUY-128 (one wording for street names, before slugs are public) is new; LUY-015,
  LUY-016, LUY-019 and LUY-123 follow the directory's format.

### Security
- Found before release by the reviewer and security-auditor agents: a one-segment way in OSM
  could take the alerts of a major street or a whole district through `old_name`, or rename a
  block; the diff could hide such an alias; invented names took quadratic time; overrides
  accepted invisible characters. Also fixed: a merged stray way silenced a street's old name.

## [0.2.7] - 2026-12-17

### Changed
- uv 0.13.16 → 0.13.17; `uv_build` lower bound raised to 0.13.17. Transitive updates:
  multidict 7.2.1 → 7.3.0, urllib3 2.8.0 → 2.8.1. `uv audit` finds no known vulnerabilities in
  the 45 locked packages; both pinned Actions are the latest releases.

## [0.2.6] - 2026-12-16

### Added
- `scripts/osm_snapshot.py` (LUY-126, D-041): the one loader of the raw OSM street snapshot
  for the directory build (LUY-124), which treats it as untrusted input. Structure that
  `fetch_streets.py` never writes stops the load with an error naming only ids and limits
  (non-integer ids, non-string tags, coordinates out of range or not numbers, address counts
  outside 1 to 100 000, oversized files and districts, another district set, impossible
  timestamps). OSM content is cleaned and put on a review list: tags allow-listed, names
  cleaned (controls, invisible and direction characters) and then allowed only Armenian,
  Cyrillic and Latin letters, ASCII digits, spaces and common punctuation; names that cannot
  be stored, odd class values and elements outside Yerevan are dropped and listed.
- `show()` prints OSM text escaped and bounded next to element ids, `slugify()` writes
  `[a-z0-9-]` only, `diff_summary()` compares a new build with the committed directory
  (bounded, entry shapes checked), and `uv run python scripts/osm_snapshot.py [--limit 0]`
  prints a summary and the review list, most serious first. On the 2026-12-16 snapshot it keeps
  12 districts, 5 546 elements and 1 352 address values and lists 14 items (13 doubled spaces,
  one Latin letter in an Armenian word).
- 204 table tests with hostile snapshots: escape, direction and invisible characters, huge
  and negative counts, coordinates outside Yerevan, non-string tags, smuggled variation
  selectors, and a snapshot written by `fetch_streets.py` itself.

### Changed
- `normalize.INVISIBLE` (public now, was `_INVISIBLE`) holds every default-ignorable code
  point, adding the Mongolian variation selectors and the shorthand and musical format
  controls; no norm is stored yet (LUY-016). `models.address.SLUG` is public (was `_SLUG`).
- The repository's hidden-character test also finds variation selectors, joiners, Hangul
  fillers, non-ASCII spaces, private-use and unassigned characters (tool input had written
  escapes as such characters); a no-break space in a test and a variation selector in
  `docs/market.md` are gone.
- TASKS: LUY-124 reads the snapshot only through the loader and prints its review list and
  diff; LUY-059 isolates place labels (FSI/PDI, `<bdi>`) so a right-to-left label cannot
  reorder an alert's times. `rules/parsers.md` and `rules/python.md` describe the loader and
  how to write escapes through tool input.

### Security
- Found before release by the reviewer and security-auditor agents: the first loader trusted
  `str.isprintable()` and a block list, so variation selectors could carry hidden bytes into a
  review line, a Mongolian variation selector or Braille blank stayed unlisted in a name and
  broke its match with ENA's spelling, and right-to-left punctuation could reorder alert
  text; both now use allow-lists. The diff summary was unbounded on nested or many-field
  entries, and address values that clean alike were counted apart (LUY-126).

## [0.2.5] - 2026-12-16

### Added
- `luyska.addresses.translit` (LUY-018, D-040): `to_latin()` writes Armenian as OSM's English
  street names do («Բաղրամյան» → "Baghramyan", «Երևան» → "Yerevan", «ՉԱՐԲԱԽ» → "CHARBAKH");
  `to_cyrillic()` writes it with Russian habits (Ho dropped, «յ» joined to its vowel: «Ованнисян»,
  «Мясникян», «Аэрация», «София») and reproduces ENA's own Russian page for 39 of the 42 paired
  rows of `docs/street-sources.md`.
- `translit_key()`: one key for a name's spellings in Armenian, Russian and Latin script, never
  stored — «Բաղրամյան», «Баграмяна», "Baghramyan", "Bagramian" share `bagramyan`; ENA's
  «ШИРАКИ», "SASUNCI DAVITH", "VRTHANES PHAPHAZYAN" and chat Latin "Xorenaci" meet OSM's names.
  Spelling variants are folded to a fixed point, genitive endings dropped (Armenian «ի», «ու»,
  Russian «а», «я», «ы»). Composed with `street_key()` for full names. On the 2026-12-16
  snapshot it agrees word by word with OSM's English for 1 056 of 1 165 words and Russian for
  925 of 1 119; both transliterations of all 1 385 Armenian names keep the name's key; all
  4 272 names keep their key when keyed again (LUY-018).
- Fixed before release from the reviewer agent: a lone Ho (an initial) and «ՀՀ» keep their
  letter in Russian and their key; marks inside a word («Ո՞ւր») and Ukrainian or Belarusian
  letters no longer split or unsettle a key; caps lock's «ԵՐևԱՆ» stays in capitals; doubled
  vowels stay two, so «Վահան» is not «Վան» and "Mahari" not «Մառ» (LUY-018).
- 583 tests: the task's round trip, OSM and ENA spellings that share a key, names that must not,
  every Armenian and Cyrillic letter, idempotence, a seeded round trip over 9 000 random words,
  and timed hostile inputs.

### Changed
- TASKS: LUY-124 takes slugs from `to_latin()`; LUY-021 also finds names by `translit_key()`
  prefixes, a last word cut inside a digraph included; LUY-037 and LUY-052 refuse over-long
  text before normalising it; new LUY-127 (Armenian type words typed in Latin, found by the
  reviewer agent). `rules/parsers.md` and `rules/i18n.md` point to the module and its
  invariants; `rules/security.md` asks for user text to be capped before any text work.

### Security
- `translit_key()`, `to_latin()` and `to_cyrillic()` take bounded time on hostile input (search
  text will reach them, LUY-021, LUY-037), found before release by the reviewer and
  security-auditor agents: a regex ending strip backtracked (20 000 characters: 8 s) and is a
  loop; two per-letter copies were quadratic; a vowel run lost one letter per fold pass
  (20 000 characters: 13 s) and now folds to two inside the loop, whose passes are bounded;
  NFKC is quadratic on long compatibility forms (U+FDFA × 166 000: 4.6 s), so a key reads its
  first `MAX_KEY_TEXT` (1 000) characters. Regression tests time each case (LUY-018).
- `normalize_name()` and `street_key()` still read all they get: the search and `/check`
  boundaries cap user text first (LUY-037, LUY-052, `rules/security.md`).

## [0.2.4] - 2026-12-16

### Added
- `luyska.addresses.normalize.street_key()`: the key the street matcher (LUY-019) compares,
  never stored, with the name's `StreetType` (street, avenue, lane, dead end, highway, square,
  alley, bridge, passage, row, block, station) and its initials beside it. It drops type words
  in Armenian, Russian and English at any position (full words, genitives, and abbreviations
  with their period: «փող.», «ул.», "str.", «մ/կայ.») and returns the head one, so «ՄԱՐՇԱԼ
  ԲԱԲԱՋԱՆՅԱՆ փող.» keeps apart from its lane and «Ազատության պողոտա նրբանցք» is a lane; returns
  initials apart («Գ.ՆԺԴԵՀԻ», "QOCHAR V."); reduces ordinals to their number («2-րդ», «1ին»,
  «2-й», «13th»); splits hyphens; drops a word's final «ի» (with a vowel stem's «յ»), so ENA's
  «ԴԱՎԹԱՇԵՆ-4», «ՍԻԼԻԿՅԱՆ 13 փող.» and «ՏԻԳՐԱՆ ՊԵՏՐՈՍՅԱՆ» meet OSM's «Դավթաշենի 4-րդ
  թաղամաս», «Սիլիկյան թաղամաս 13-րդ փողոց» and «Տիգրան Պետրոսյանի» (D-039, LUY-017).
- Type words come from the 2026-12-16 OSM snapshot (OSM's own words included: "deadlock",
  «միկրոշրջան», «շարքեր») and ENA's log. Over the snapshot's hy, ru and en names, names that
  share a key and type are spelling variants of one street (9 hy pairs, Շովրոյան /
  Շովրոյանի), every key is its own key; 9 µs per name (LUY-017).
- Table tests: ENA's Armenian, Russian and English spellings, OSM's names, pairs that must
  share a key, same-named objects the type tells apart (street and lane, station and street),
  initials, and a check that every type word is in normal form with one type (LUY-017).

### Changed
- `normalize_name()` folds look-alike letters of another script inside a word into the
  word's script (OSM's Armenian name with a Latin «L», ENA's English names with a Cyrillic
  «E», typed text; a tie or a letter without a look-alike changes nothing), turns dashes into
  a hyphen (Armenian hyphen, en and em dash, minus) and drops combining marks NFKC could not
  join to a letter. Stored norms change for such names: the seed (LUY-016) computes them.
- TASKS: LUY-019 builds on `street_key()` (a row without a type takes any type, an empty key
  matches nothing, initials prefer a matching first name); LUY-124 finds spelling variants by
  a shared key and refuses aliases that equal another street's key, not only its norm.

### Fixed
- README's status line named 0.2.2 after 0.2.3 shipped.

### Security
- Invisible characters: names drop the grapheme joiner, Hangul fillers, variation
  selectors, tag characters, U+061C and lone surrogates (a surrogate failed the lookup's
  encoding; the others hid a difference and split words, defeating the script fold); user
  text (`luyska.models.text`) drops those emoji never need. A test keeps the name set a
  superset of the user-text set (security-auditor agent, LUY-017).
- A combining mark after a look-alike letter joined it one call later, so a norm changed when
  normalised again; such marks go first now (security-auditor agent, LUY-017).

## [0.2.3] - 2026-12-16

### Added
- `scripts/fetch_streets.py`: a raw OpenStreetMap snapshot of Yerevan for the street
  directory, run by hand (never by the app) into git-ignored `data/raw/yerevan-osm.json`. One
  query lists the 12 districts (their relation ids pinned), then one query per district area
  returns named highways with centres, blocks, metro stations and the address street and
  block names as counts grouped on the server, so no address object is downloaded (D-038,
  LUY-014). First snapshot (OSM data of 2026-12-16): 3.5 MB, 1 315 street names, 10 metro
  stations, 114 block elements; both servers answered after the usual 502/504 retries.
- Overpass manners: a User-Agent naming the app and its site, one connection, backoff with
  `Retry-After`, the other server on failure and the last good server asked first;
  `--attempts` for busy days (LUY-014).
- Answer checks: a `remark` (Overpass's partial "runtime error" answers), malformed elements,
  NaN, lone surrogates, loose timestamps, a changed district set or a district without
  streets or centres get the other server's turn, never into the file; unknown element keys,
  out-of-range coordinates, deep nesting, stacked compression, more than 16 MB per answer or
  64 MB of accepted answers per run and slow attempts are refused (LUY-014).
- Tasks: new LUY-126 loads and validates the snapshot as untrusted input before LUY-124
  builds from it; LUY-065's `.dockerignore` excludes `data/`.

### Security
- OSM text never reaches the terminal: districts are named by relation id, server remarks by
  a fixed word and timestamps only when they match strictly, so escape sequences or
  instructions edited into OSM cannot reach a terminal or a Claude session (LUY-014
  security review).
- `--out` inside the repository is refused outside `data/raw/`, so raw data cannot land in
  the package or a tracked folder (LUY-014 security review).

## [0.2.2] - 2026-12-16

### Added
- Street source chosen: OpenStreetMap, fetched through Overpass by a script run by hand and
  built into a directory file inside the package; no usable municipal street list exists
  (decision N 383-Ն names no streets, the Cadastre register has no public access, yerevan.am
  publishes none). Of 50 names drawn from ENA's emergency log, OSM has 44, 1 in part, 5 not
  at all (D-037, LUY-013).
- `docs/street-sources.md`: the candidates, the 50-name comparison in hy/ru/en and its
  findings — resolve ENA's Armenian page, the type word separates a street from its lane,
  blocks and metro stations carry addresses, OSM's address-only and old names need filtering
  (LUY-013).
- Tasks: LUY-124 builds the directory from the snapshot and an overrides file, with the
  filters the review asked for; LUY-125 offers the live directory as a public ODbL export.

### Changed
- Tasks: LUY-014 fetches only the raw snapshot (identifying User-Agent, one connection, counts
  computed on the server); LUY-015 and LUY-016 build on LUY-124 and load blocks and stations;
  LUY-017 returns the type word, folds a final «ի», «ԴԱՎԹԱՇԵՆ-4» and mixed scripts; LUY-019
  ranks a street's own name over other aliases and uses the type word; LUY-024 resolves only
  the Armenian page and splits rows without a type word; LUY-027 sends whole-district rows to
  the district; LUY-102 stores ENA aliases only after an admin confirms them and can delete them;
  LUY-123 covers every Yerevan name in the fixtures; LUY-035 and LUY-100 credit OpenStreetMap.
- Parser rules: what ENA's rows and ru/en pages really contain, the street source and files;
  they now also load for the street scripts and `data/`.
- README: the design-system line is shorter, to keep the docs list within the README's
  paragraph limit.

### Removed
- LUY-025 (align hy/ru rows into aliases): ENA's ru/en names are transliterations nothing
  resolves, and storing automatic matches would repeat a wrong one on every run; confirmed
  aliases come from LUY-102.

## [0.2.1] - 2026-12-16

### Changed
- uv 0.13.15 → 0.13.16; `uv_build` lower bound raised to 0.13.16. Packages current; `uv audit`
  finds no known vulnerabilities in the 45 locked packages.

## [0.2.0] - 2026-12-16

Milestone 0.2.0 (foundation) is complete.

### Added
- The test suite runs on PostgreSQL when `TEST_DATABASE_URL` names a server (local Docker
  `postgres:18`): the run creates its own databases there, with sessions in Yerevan time, and
  drops them at the end; the database in the URL is never changed. CI stays on SQLite
  (LUY-120).
- `test_migrations_build_the_schema_of_the_models`: a migrated database matches one built
  from the models, definition by definition, CHECK constraints and partial-index WHERE
  included, which `flask db check` skips (LUY-120).
- Index tests run on PostgreSQL as well, partial indexes included, through one shared
  `assert_uses_index` fixture that follows joins and subqueries (LUY-120).
- A PostgreSQL run stops with one line when the role may not create databases, and warns
  about databases a killed run left behind (LUY-120).
- Tests that store NUL-carrying scraped texts, names, house texts and user labels through
  the database (PostgreSQL refuses NUL), and that times read back in UTC from a session in
  Yerevan time (LUY-120).

### Changed
- Migration tests take their empty databases from the `empty_database_app` fixture (an
  SQLite file, or a PostgreSQL database with `TEST_DATABASE_URL`); the CHECK-only comparison
  became the whole-schema test (LUY-120).
- `/finish-task` runs the suite on PostgreSQL when models, migrations or SQL change; the
  python rules say how (D-036).
- Tasks: LUY-069 also makes the tests' PostgreSQL major version the provider's.

### Fixed
- NUL characters are removed from street, district, city and alias names (`name_columns`)
  and from outage house texts, and source URLs refuse control characters: on PostgreSQL one
  NUL would have failed a whole parser batch (LUY-120 review).
- Index tests accepted a read of the whole index (SQLite's `SCAN … USING COVERING INDEX`);
  now only a lookup by the index's first column, or a partial index, passes (LUY-120 review).

### Security
- `TEST_DATABASE_URL` must not hold a password (`PGPASSWORD` or `~/.pgpass` instead): a
  connection error printed it in pytest's tracebacks. A bad URL stops the run with a usage
  error that never echoes it; test ids carry no URLs; child `flask` processes no longer
  inherit it (LUY-120 security review).

## [0.1.24] - 2026-12-15

### Added
- `Notification`: one row per alert — place, outage, channel (Telegram, email), slot
  (evening, morning, instant, back on) and the outage start it announced, unique together,
  so a slot that runs twice sends each alert once and a moved outage gets new alerts;
  `sent_at` / `failed_at` (never both) and a partial index on alerts still open (LUY-011).
- `Report`: an account's "no power" / "power is back" for a utility on a street (or a
  village), indexed for the hourly rate limit, the per-street threshold and the map (LUY-011).
- `Complaint`: addressee (ENA, Veolia Jur, Gazprom Armenia, PSRC), language, body (at most
  5 000 characters, cleaned), status (draft, sent, answered), the outage it is about; it
  keeps its text when the outage goes (LUY-011).
- `UnparsedLine`: a line a parser could not read or resolve, with reason, source, the outage
  it belongs to, a unique hash for repeated fetches and `resolved_at`; at most 2 000
  characters; a partial index lists the open ones (LUY-011).
- `luyska.models.text`: one cleaning for user text, a line (labels, houses) or a block
  (complaints) (LUY-011).
- A test that walks the schema: every row that points into a user's data is deleted with it
  (LUY-011).
- A test that refuses invisible and direction-changing characters in tracked files (LUY-011).
- Tasks: LUY-122 (delete reports after 7 days); review notes added to LUY-062, LUY-084,
  LUY-085, LUY-088 to LUY-090, LUY-092, LUY-102 and LUY-120.

### Changed
- The `yerevan` test fixture lives in `tests/conftest.py` (LUY-011).
- `.claude/rules`: report threshold and complaint abuse limits, owner filters (security);
  cascades, text cleaning, escapes in source, server-detail masking (python) (D-035).

### Fixed
- The label and house cleaning regex held its invisible characters literally instead of as
  escapes; an editor that dropped them would have broken it unseen (LUY-011).
- Scraped text loses NUL characters, which PostgreSQL refuses (one would fail a whole batch)
  (LUY-011).

### Security
- Logs mask PostgreSQL's DETAIL and CONTEXT texts wherever they appear: a value spanning lines
  (a complaint body in "Failing row contains (…)") was printed after its first line (LUY-011).

## [0.1.23] - 2026-12-15

### Added
- `User` (table `user_account`): sign-in by Telegram id, email or both (at least one; each
  unique), language (default Armenian), plan (free, business), an account-wide `active`
  switch and the creation time; migration included (LUY-010).
- `Place`: an address a user follows — a city, optionally a district, a street and the
  user's house text («30Ա») — with an optional label, the utilities followed (power, water,
  gas; at least one) and the evening and morning alert slots; `level` (city, district,
  street, house) is derived from what is set and works in Python and in queries (LUY-010).
- Indexes for sign-in by Telegram id and email and for places by user, city, district and
  street; deleting a user deletes their places, and a test checks that every foreign key to
  `user_account` cascades (LUY-010).
- Tasks: LUY-121 (delete accounts that stay unreachable past the retention period); review
  notes added to LUY-011, LUY-048, LUY-049, LUY-053, LUY-055 to LUY-061 and LUY-081.

### Changed
- `.claude/rules`: a blocked bot marks Telegram only, never the account (bot); user text is
  escaped for the parse mode (bot); verified emails and owner-filtered queries (security);
  email writes (python) (D-034).

### Fixed
- Model tests match PostgreSQL's `not-null` wording as well as SQLite's `NOT NULL`, so they
  can run on PostgreSQL (LUY-120) (LUY-010).

### Security
- Emails are ASCII `local@domain.tld` with LDH domain labels and are lower-cased; characters
  that split a recipient list (`,` `;` `<>` quotes), look-alikes and case mappings onto
  another address (the Kelvin sign) are refused, and a CHECK keeps stored emails lower case
  (LUY-010).
- Log masking covers every local-part character an email may hold (`o'brien@…`, `a!b@…`
  were printed in part) (LUY-010).
- Place labels and houses stay one line: control characters become spaces, and invisible and
  direction-changing characters are removed, so a label cannot reorder an alert line and
  «21» followed by a zero-width space is still house 21 (LUY-010).

## [0.1.22] - 2026-12-15

### Added
- `Outage`: utility (power, water, gas), kind (planned, emergency), start and end in UTC (no
  end while ENA's emergency log gives none), the original text with its language and source
  URL, a unique content hash, created and updated times; migration included (LUY-009).
- `OutageTarget`: the places an outage hits — a city or village, optionally a district, a
  street and an inclusive house range with the announcement's own house text («30Ա») — plus
  a partial flag; `whole_street` works in Python and in queries (LUY-009).
- Indexes for the address, district and map lookups (targets by street, district, city and
  outage; outages by start, end and content hash) (LUY-009).
- Constraints: an end after the start, non-blank original text, house numbers or house text
  only with a street, complete and ordered house ranges, `house_text` length checked in Python
  as well, so SQLite tests fail where PostgreSQL would (LUY-009).
- Time rules: how to query and show open-ended outages, which the plain overlap test drops
  (LUY-009).

### Security
- An outage's source URL is rendered as a link, so only `http://` and `https://` URLs are
  stored: the model refuses others and a CHECK constraint backs it on both databases
  (LUY-009).

## [0.1.21] - 2026-12-15

### Added
- Address directory models: `City` (city or village, marz), `District`, `Street` (may cross
  districts) and `StreetAlias` (other spellings: old names, ENA spellings, transliterations,
  admin entries), with names in Armenian (required), Russian and English, a Latin `slug` per
  place for URLs and seeding, and the first migration (LUY-008).
- Every name keeps a normalised copy, indexed for lookups: cities by name, districts and
  streets by city and name, aliases by spelling. The model sets it on ORM writes; bulk inserts,
  updates and upserts take names from `name_columns()`, which cleans them and adds their norms;
  CHECK constraints refuse a blank norm or a name without one (LUY-008).
- `luyska.addresses.normalize.normalize_name()`: one normal form for place names (invisible
  characters such as soft hyphens and zero-width spaces, Unicode compatibility forms, case,
  «ё», Armenian «և» vs capital «ԵՎ», spaces) (LUY-008).
- `luyska.languages.Language` (hy, ru, en; default hy) (LUY-008).
- Migration tests: every revision is applied and reverted step by step on an empty database and
  must restore the schema it started from; every migration renders as PostgreSQL SQL; `flask db
  check` runs in a fresh process, so a model `create_app()` forgets to import fails it
  (LUY-012).
- Schema guards: a migrated database must have the models' CHECK constraints (Alembic compares
  none, so a new enum member without a migration slipped through), and every enum column must
  be a string enum class with a uniquely named CHECK (LUY-008).

### Changed
- Python enum columns are stored as their values in `VARCHAR(32)` with a named CHECK
  constraint, the same on SQLite and PostgreSQL (D-032) (LUY-008).
- Each model task now ships its own migration; the planned single initial migration (LUY-012)
  is replaced by the round-trip test (D-032).

## [0.1.20] - 2026-12-15

### Security
- The session report trusts a pinned Action's advisory count only when the pinned SHA is the
  commit of the release tag its `# vX.Y.Z` comment names (`vX.Y.Z` or `X.Y.Z`, looked up in
  parallel, SHA only): a stale comment would look up another version and show a false 0. A
  mismatch, a missing tag or a short moving tag (`# v4`) is listed as "not checked" with the
  pin's short SHA and the reason; an unanswered lookup only shows `?` (LUY-119).
- A mismatch may mean the release tag moved upstream (how the tj-actions compromise worked):
  the report and `/update-deps` step 6 tell a stale comment from a moved tag and never re-pin
  to a moved tag (LUY-119).

### Fixed
- One stale pin no longer hides a correct pin's advisories for the same release (LUY-119).

## [0.1.19] - 2026-12-15

### Security
- `/triage-report <GHSA id>`: private vulnerability reports are triaged without their text
  ever reaching the session. `scripts/triage_report.py` keeps the report in memory, has a
  separate `claude -p` run with no tools, settings, MCP servers or connectors (and every `@`
  defused, so no `@path` attaches a file) extract the claimed location into a JSON schema, and prints only checked fields: tracked paths, our own route patterns
  (never requested), CWE ids, one impact class, and packages we depend on; the session then
  confirms the claim with its own regression test (D-031) (LUY-118).
- Fixes for reported issues are worded neutrally (commit, CHANGELOG, test names, comments)
  until the owner publishes the advisory; advisory state, credits and replies to reporters
  stay with the owner (LUY-118).

### Changed
- The session report, `/update-deps` and the security rules send reports to
  `/triage-report`; the security rules also load for `scripts/` (LUY-118).

## [0.1.18] - 2026-12-15

### Security
- The session report counts open Dependabot alerts (`uv.lock`, transitive packages included),
  GitHub advisories against each SHA-pinned Action (Dependabot never alerts on SHA pins; the
  version comes from the `# vX.Y.Z` comment) and private vulnerability reports awaiting
  triage; open items become `Rule 9:` lines, most severe first, with the fixed version where
  there is one (D-030) (LUY-104).
- Text outsiders write never reaches Claude's context: `gh --jq` keeps report and advisory
  titles and bodies inside gh, printed fields must match strict patterns, and the report never
  tells a session to read a vulnerability report — the owner triages them until
  `/triage-report` (LUY-118) (LUY-104).
- Every pinned Action is checked, also one Action pinned at two versions; quoted and
  `{uses: …}` forms are read, and a `uses:` line the report cannot read is listed, never
  skipped (LUY-104).
- Hooks no longer run a `gh.exe`, `uv.exe` or `git.exe` found in the working directory, which
  Windows tried before `PATH` (LUY-104).
- `/update-deps` lists the open alerts and pinned-Action advisories and fixes each one;
  dismissal only with a recorded reason (LUY-104).

### Changed
- The session report fails open: without gh, network, login or access a count shows `?` and
  the rest still prints; a failed lookup no longer replaces the whole report; the GitHub calls
  run while the local checks do (about 1 s in total) (LUY-104).
- New tasks LUY-118 (`/triage-report`, a read-only path for vulnerability reports) and LUY-119
  (check that each pinned SHA matches its version comment); the security rules also load for
  `.claude/skills/` and `.claude/agents/` (LUY-104).

## [0.1.17] - 2026-12-15

### Added
- Time helpers in `luyska/times.py` (D-029): UTC storage, `Asia/Yerevan` display; Yerevan
  "today" and "tomorrow" (turning at Yerevan midnight, 20:00 UTC), the UTC span of a Yerevan
  day for queries, Yerevan wall time from announcements to UTC; `format_date` (dd.mm.yyyy or
  dd.mm), `format_time` (24-hour) and `format_time_range` (en dash, `24:00` for the next
  midnight, a date at each end across days) with `spans_days` for callers that show the day
  separately; tests around midnight, new year, leap day and the year-round +04 offset (LUY-006).
- `tzdata` is a direct dependency on every platform, so the zone works on Windows and on any
  container base image (LUY-006).

### Changed
- `Mapped[datetime]` columns are `UtcDateTime`: still `TIMESTAMP WITH TIME ZONE`, now written
  in UTC and read back aware in UTC on SQLite and PostgreSQL alike; naive values and dates are
  refused; `column ± timedelta` stays interval arithmetic (LUY-006).
- Autogenerated migrations write custom column types as plain SQLAlchemy types
  (`sa.DateTime(timezone=True)`), so revision files never import app code (LUY-006).
- LUY-033 gained day and weekday names as catalogue keys; LUY-035 gained Jinja filters for the
  time formats (LUY-006).

### Fixed
- SQLite stored an aware Yerevan time as its wall-clock digits (10:00 Yerevan became 10:00
  UTC) and returned naive datetimes that could not be compared with an aware "now"; no table
  used a datetime column yet (LUY-006).

## [0.1.16] - 2026-12-14

### Added
- Logging (`luyska/logs.py`, D-028): one line per event with a UTC timestamp, set up in every
  `create_app()`; servers write to stdout (the container log), the CLI and the dev server to
  stderr; level from `LOG_LEVEL` (default INFO, `WARN` accepted, validated in every environment,
  wins over debug mode; listed in `.env.example`) (LUY-005).
- One log line per request: method, path, status, duration; `/healthz` at DEBUG only, so
  healthchecks add no lines at INFO; a request whose exception leaves Flask (debug mode) is
  logged too (LUY-005).
- Servers log `Luyska <version> started (environment: production)` at boot, and nothing from
  the settings (LUY-005).

### Security
- Logs keep personal data and secrets out: no query strings; emails, credentials in URLs,
  Telegram bot tokens and the values PostgreSQL quotes in its errors are masked, tracebacks
  included, in linear time; records are cut at 32 KB (LUY-005).
- No forged log lines or terminal escapes: control characters, bidi controls and lone
  surrogates are escaped in messages and tracebacks; traceback lines are marked `  | `; paths
  carry no spaces (LUY-005).
- Production SQL errors no longer quote bound parameters (`hide_parameters`), which would hold
  emails and Telegram ids (LUY-005).
- Each record is printed once, masked: `httpx`, `httpcore`, `urllib3`, `sqlalchemy` and
  `psycopg` stay at WARNING or above; console handlers from `basicConfig()` or libraries
  (pyTelegramBotAPI) are removed; the dev server's request lines (client IP, query string)
  are dropped; a broken log call reports only its call site (LUY-005).

### Changed
- Migrations leave the app's logging alone under `flask db …`; `flask db upgrade --sql` prints
  only SQL on stdout (test); the migration logging test no longer depends on test order; tests
  ignore a `LOG_LEVEL` set in the shell (LUY-005).
- LUY-047, LUY-065 and LUY-072 gained logging criteria: `TeleBot` records, gunicorn's access
  log off and error log redacted, Sentry redaction (LUY-005).

## [0.1.15] - 2026-12-14

### Security
- `luyska.com` refuses forged mail: TXT `v=spf1 -all` and `_dmarc` `v=DMARC1; p=reject; sp=reject;
  adkim=s; aspf=s`, added by the owner and verified in public DNS (LUY-117).

## [0.1.14] - 2026-12-14

### Added
- Domain `luyska.com` registered by the owner on Cloudflare Registrar: auto-renew on, transfer
  lock on, Cloudflare nameservers, DNSSEC enabled; @luyska_am_bot linked to it with
  `/setdomain` for the Telegram Login Widget (D-026) (LUY-070).
- Owner task LUY-117: SPF `-all` and DMARC `reject` so nobody can send mail as `@luyska.com`
  while the service sends none (LUY-070).

### Changed
- LUY-054 no longer waits for the domain; LUY-055 adapts SPF/DKIM/DMARC to the mail provider;
  LUY-066 checks the certificate on `https://luyska.com/healthz` (LUY-070).

## [0.1.13] - 2026-12-14

### Added
- Bot avatar `docs/brand/bot-avatar.png` (640×640): Ivory «Լ» with the amber «՞» on Asphalt,
  Google Sans 700, as `docs/design-system.pdf` p. 12 prescribes; uploaded to @luyska_am_bot by
  the owner (LUY-116).
- `scripts/make_bot_avatar.py` renders it (PEP 723 inline Pillow, no project dependency); a test
  guards size, colour mode and background (LUY-116).
- `.claude/rules/python.md`: scripts with extra libraries declare them inline (LUY-116).

### Changed
- Bot: group invitations off (D-027) (LUY-046).
- CI path filters include `docs/brand/`, which the tests read; LUY-035's favicon reuses the
  avatar mark (LUY-116).

## [0.1.12] - 2026-12-14

### Added
- Telegram bot @luyska_am_bot created by the owner; the token lives only in the local `.env`
  (D-027) (LUY-046).
- `scripts/set_bot_profile.py`: the bot's short description and description in hy (default),
  ru and en, set through the Bot API, re-runnable, the token never printed; texts checked by
  the i18n review and live on the bot (LUY-115).
- Task LUY-116 (bot profile picture) (LUY-046).

### Changed
- Ruff: RUF001 off, hy/ru text in strings is intended (D-027) (LUY-115).
- LUY-048 asks for the language on `/start` and takes over the profile texts; LUY-054 needs
  the owner's `/setdomain` and the domain; LUY-066 stores the bot secrets with
  `wrangler secret put` (LUY-046).

### Security
- The first bot token was revoked right after it appeared in a chat; the bot runs on a new one
  (LUY-046).

## [0.1.11] - 2026-12-14

### Added
- GitHub organisation `luyska-am` reserved by the owner (the name is in the public spec); the
  repository stays under the personal account (D-001 note) (LUY-105).

### Changed
- Domain plan: `luyska.com` on Cloudflare Registrar instead of `luyska.am` (owner's decision,
  D-026); LUY-070 and `.claude/rules/deploy.md` updated (LUY-070).

## [0.1.10] - 2026-12-14

### Added
- Shared pytest fixtures in `tests/conftest.py`: `app` (one per run, schema created on in-memory
  SQLite), `db` (every change of a test rolled back afterwards, commits included; foreign keys
  stay on; Flask-SQLAlchemy's own session joins the test's transaction through SAVEPOINTs) and
  `client` (always inside `db`, so route commits are rolled back too) (D-025) (LUY-004).
- `tests/test_fixtures.py`: isolation, foreign keys, recovery after a failed commit, nested app
  contexts and engine inspection inside a `db` test; each `db` test takes milliseconds
  (LUY-004).
- `.claude/rules/python.md`: how to use the fixtures (LUY-004).

### Changed
- `tests/test_health.py` uses the shared `client` fixture (LUY-004).

### Fixed
- `migrations/env.py` rolled back after its foreign-key check, which under `autocommit=False`
  discarded Alembic's version table when no revision ran; it commits now, a no-op in the dev
  CLI's mode (LUY-004).

## [0.1.9] - 2026-12-14

### Added
- `luyska/extensions.py`: Flask-SQLAlchemy `db` (SQLAlchemy 2 typed models) and Flask-Migrate
  `migrate`, bound in `create_app()` after the overrides; a naming convention names every
  constraint and index (index names list all their columns); `Mapped[datetime]` columns store
  the time zone (LUY-007).
- `luyska/migrations/`: Alembic environment inside the package (shipped in the wheel, found from
  any directory); `flask db upgrade` works on an empty SQLite file; revision files are named
  `YYYYMMDD_HHMM_<rev>_<slug>.py` and made ruff-clean by post-write hooks (LUY-007).
- SQLite enforces foreign keys like PostgreSQL, in every transaction mode (LUY-007).
- Local database location documented: `src/instance/luyska.db` (Flask instance folder)
  (LUY-007).
- `flask_cli` test fixture (fresh `flask` process without inherited settings), shared by the
  config and database tests (LUY-007).
- Decision D-024 (LUY-007).

### Changed
- LUY-004 records the review's notes on rollback-per-test with
  Flask-SQLAlchemy 3.1 and SQLite savepoints (LUY-007).
- `.claude/rules/python.md`: database and migration rules (LUY-007).

### Fixed
- Found in review before release, regression tests added (LUY-007):
  - The Flask-Migrate `env.py` template rewired the root logger (handlers, level) of any
    process that ran migrations in-process; Alembic's logging now applies only from the CLI.
  - With SQLite foreign keys on, a batch migration that rebuilt a parent table deleted its child
    rows (`ON DELETE CASCADE`) while exiting 0; foreign keys are off during migrations and
    `foreign_key_check` fails the run if rows are left broken.
  - Two indexes starting with the same column got the same name.
  - The foreign-key PRAGMA was ignored on connections opened with `autocommit=False`.
- `.env.example` and `DEV_DATABASE_URL` are now checked to agree (LUY-007).

## [0.1.8] - 2026-12-14

### Added
- `luyska/config.py`: settings per environment from env vars, read at each `create_app()`.
  `LUYSKA_ENV` = development | testing | production; unset = production. Production refuses to
  start, listing every problem and never a value, without a `SECRET_KEY` (≥ 32 characters,
  varied, not a key from this repository) or a PostgreSQL `DATABASE_URL`, or with `FLASK_DEBUG`
  on; it sets `Secure`, `HttpOnly`, `SameSite=Lax` session cookies and forces `DEBUG` off.
  Bare `postgres://` / `postgresql://` URLs get the psycopg 3 driver (D-023) (LUY-003).
- `luyska.wsgi:production_app()`: the server entry point; refuses any environment but
  production, so a wrong `LUYSKA_ENV` stops the container instead of running on a public key
  (LUY-003).
- `.flaskenv` (committed, public values only): the `flask` CLI in the repo defaults to
  development, and Flask no longer searches parent folders for another project's `.flaskenv`
  (LUY-003).
- python-dotenv (dev dependency): `flask` commands read `.env`; shell variables win (LUY-003).
- `tests/conftest.py` pins `LUYSKA_ENV=testing` before any fixture; `testing` ignores the
  environment (in-memory SQLite, no tokens, no debug) (LUY-003).
- Decision D-023; tasks LUY-113 (`SITE_URL` for external links) and LUY-114 (proxy and request
  hardening); review constraints added to LUY-005, LUY-007, LUY-039, LUY-043, LUY-055, LUY-065,
  LUY-069 and LUY-072 (LUY-003).

### Changed
- `create_app()` loads the environment's settings before `overrides` (LUY-003).
- `.env.example` sets `LUYSKA_ENV=development` and explains `${VAR}` expansion; the console
  script, README and CLAUDE.md point to `.env` for local secrets (LUY-003).
- CI path filters include `.flaskenv`, which the tests read (LUY-003).
- `.claude/rules/python.md` and `security.md`: where settings live, the production-only entry
  point, no security check switched off by `TESTING`, never log the config (LUY-003).

## [0.1.7] - 2026-12-14

### Added
- `GET /healthz` → `200` JSON `{"status": "ok", "version": …}` with `Cache-Control: no-store`:
  a liveness check in its own `health` blueprint without a URL prefix, no database or network
  calls (D-021) (LUY-002).
- `luyska.version.VERSION`: the package version, read once from its metadata (`0+unknown` when
  the project is not installed) (LUY-002).
- Decision D-021 (`/healthz` design, accepted risk of showing the running version) and D-022
  (dependency audit command) (LUY-002).
- Constraints for later tasks found in the review: `/healthz` logged at DEBUG only (LUY-005),
  rate limits keyed on the real client IP with `/healthz` exempt (LUY-037), security headers
  app-wide and HTTPS at the edge (LUY-043), the real version and a stdlib `HEALTHCHECK` in the
  image (LUY-065), no Worker answer or cache for `/healthz` (LUY-066), security fixes live within
  the hour (LUY-071), uptime check on `"status": "ok"` (LUY-072) (LUY-002).

### Changed
- `.claude/rules/python.md`: the app version comes only from `luyska.version.VERSION`;
  `/healthz` stays a liveness check (LUY-002).

### Fixed
- Security: the documented dependency audit (`uvx pip-audit` in `/update-deps`,
  `.claude/rules/security.md` and the `security-auditor` agent) audited pip-audit's own
  environment, never the project's packages. It is now `uv audit --frozen` over the whole
  `uv.lock`, with an export + `pip-audit -r` fallback in the skill; all 44 locked packages are
  clean (D-022) (LUY-002).
- `.claude/rules/python.md` and `docs.md` recommended `write_text(..., encoding="utf-8")`, which
  writes CRLF on Windows; they now require `newline="\n"` and explain that Git Bash's `grep`
  hides CR bytes (LUY-002).

## [0.1.6] - 2026-12-14

### Added
- Decision D-020: design system PDF v1.0.3 sets an order of authority (written rules →
  `tokens.css` / base CSS → mockups) and resolves D-019; D-019 is marked superseded (LUY-112).
- `.claude/rules/frontend.md`: the order of authority; a D-entry only for departures from a
  written rule, never for mockup differences; sign-in «Մուտք» in every header; button and field
  sizes from pp. 17 and 21 (hero address field 64 px, phone primary 56 px); short labels from
  p. 24 (LUY-112).
- `.claude/rules/i18n.md`: strings in the p. 24 table come from it, `*_short` keys for tight
  spaces; strings it lacks come from the glossary, never from mockups (LUY-112).
- Reviewer agent: sizes, colours and copy never from mockups; navigation bars banned, action
  bars allowed (LUY-112).

### Changed
- `docs/design-system.pdf` replaced with «Dashboard ’69» v1.0.3 (SHA-256 `6af6264d…cbb7791`):
  order of authority (p. 2), menu sample on a district page (p. 13), no «Ստուգել հասցեն» in the
  phone menu (p. 14), only navigation side/bottom bars banned (pp. 13–14, 21), «Մուտք» in the
  headers (p. 22), new strings `place.follow_short` and `report.no_power_short` (p. 24), email
  wordmark 16 px (p. 23), hero address field 64 px (p. 17) (LUY-112).
- `.claude/rules/frontend.md` points to v1.0.3; the menu rule bans navigation sidebars, drawers
  and bottom navigation bars, and allows the phone result's action bar and the map panel (LUY-112).
- LUY-108 cites pp. 13–14 instead of D-019; LUY-033 gains the two new strings and the rule for
  strings outside the table; LUY-034 adds tokens for the p. 17 control heights; LUY-036 and
  LUY-038 gain the 64 px field and the phone action bar; sign-in «Մուտք» moves to LUY-054 and the
  phone Report button to LUY-084, where their backends land (LUY-112).

## [0.1.5] - 2026-12-14

### Added
- Decision D-018: design system PDF v1.0.2 resolves D-017 and six more inconsistencies; D-017
  is marked superseded (LUY-111).
- Decision D-019: no «Ստուգել հասցեն» header button on the home page — the p. 13 text and p. 19
  win over the pp. 13–14 menu samples that still show it; LUY-108 follows D-019 (LUY-111).
- `.claude/rules/frontend.md`: one primary button per screen (header «Ստուգել հասցեն» secondary,
  none on home), chips for state only, uppercase for labels of up to four words, wordmark
  ≥ 16 px, 220 px phone gauge (LUY-111).
- Reviewer agent: checks for one primary button, state-only chips and short caps labels;
  emails follow the bot format (LUY-111).

### Changed
- `docs/design-system.pdf` replaced with «Dashboard ’69» v1.0.2 (SHA-256 `4a9493c5…fa9b87e4`):
  email sample in bot order (p. 23), alert order scoped to bot and email (p. 24), secondary
  header button (pp. 13, 20), no «ՀԷՑ» chip (p. 20), 220 px phone gauge (p. 21), caps up to
  four words (p. 10), wordmark minimum 16 px (p. 12) (LUY-111).
- `.claude/rules/frontend.md` points to v1.0.2; the copy order applies to alerts (bot and
  email), pages lead with the answer (LUY-111).
- `.claude/rules/bot.md`: emails use the alert order of the p. 23 sample (LUY-111).
- LUY-061 cites the p. 23 email sample instead of D-017; LUY-035, LUY-036, LUY-038 and LUY-108
  gain the header, primary-button, chip and gauge criteria of v1.0.2 (LUY-111).

### Fixed
- README status line showed 0.1.4 after the 0.1.4 → 0.1.5 bump (LUY-111).

## [0.1.4] - 2026-12-14

### Added
- Decision D-016: design system PDF v1.0.1 resolves the contradictions of D-015; D-015 no
  longer applies (LUY-110).
- Decision D-017: emails use the bot order — the p. 23 email sample puts the time before the
  place, against its own caption and p. 24; LUY-061 and the frontend rules follow D-017 (LUY-110).
- `.claude/rules/frontend.md`: copy order from p. 24 (answer · place · time · source) (LUY-110).
- `.claude/rules/python.md` and `docs.md`: avoid the UTF-8 BOM that Windows PowerShell 5.1
  writes (LUY-110).

### Changed
- `docs/design-system.pdf` replaced with «Dashboard ’69» v1.0.1 (SHA-256 `817b68ab…fac0b`):
  The Line on hover, `:focus-visible` and `:active` in the sample CSS (p. 27), copy order as in
  the bot (p. 24), "only tokens" exceptions in the review checklist (p. 28) (LUY-110).
- `.claude/rules/frontend.md` points to v1.0.1; The Line per pp. 15 and 27 (2 px for menu,
  current page and buttons; paragraph links solid on focus; no line on disabled elements);
  the D-015 override is gone, departures from the PDF are still logged as D-entries (LUY-110).
- `.claude/rules/bot.md`, the reviewer agent and LUY-034 cite the PDF pages instead of D-015;
  D-015 is marked superseded by D-016 (LUY-110).

## [0.1.3] - 2026-12-14

### Added
- Design system `docs/design-system.pdf` («Dashboard ’69» v1.0), mandatory for the site, bot,
  emails and OG images; when code and the PDF disagree, the PDF wins (LUY-106).
- `.claude/rules/frontend.md`: summary of the design system — dark only, one top menu,
  The Line, image zoom, one font (Google Sans), state colours, tokens, minimal style (LUY-106).
- `.claude/rules/bot.md`: alert message format, emoji set, inline-button and keyboard
  limits (LUY-106).
- Reviewer agent: design checklist from the PDF's last page (LUY-106).
- Decision D-014: design system, dark theme only, Google Sans with a Noto Sans fallback (LUY-106).
- Decision D-015: where the PDF contradicts itself, written rules beat its samples (The Line
  on p. 15 over the sample CSS on p. 27; bot alert order from p. 23); departures are logged in
  `docs/decisions.md` (LUY-106).
- Tasks LUY-107 (self-hosted Google Sans), LUY-108 (top menu), LUY-109 (OG share images) (LUY-106).

### Changed
- LUY-034: dark only — no light theme, no toggle; tokens from page 26 of the PDF; AA contrast
  as in the PDF (LUY-106).
- LUY-035, LUY-059, LUY-061 now point to the design system (layout, bot alert format, dark
  email) (LUY-106).
- CLAUDE.md rule 15 names the PDF; planned layout gains `static/fonts/`; bot rules also load
  for `notifications/`, frontend rules for the OG image module; i18n rules and checker cover
  en-dash ranges and abbreviations with a period (LUY-106).
- README: link to the design system (LUY-106).

## [0.1.2] - 2026-12-13

### Added
- Flask app factory `luyska.create_app(overrides=None)`: optional settings mapping, then
  blueprint registration; `flask --app luyska run` and `gunicorn 'luyska:create_app()'`
  find it (LUY-001).
- `web` blueprint (empty; pages arrive with milestone 0.5.0) (LUY-001).
- Tests: factory, independent apps, Flask CLI discovery, console script entry point (LUY-001).

### Changed
- `luyska` console script prints how to start the site instead of a placeholder greeting;
  still exits 0 (LUY-001).

## [0.1.1] - 2026-12-13

### Added
- `SECURITY.md`: report vulnerabilities through GitHub private vulnerability reporting (LUY-103).
- TASKS.md Board line "Next free ID" and a test that it is above every ID in TASKS.md and
  CHANGELOG.md, so IDs of deleted tasks are never reused (LUY-103).
- Tasks LUY-104 (security alerts in the session report) and LUY-105 (`owner`: reserve the
  GitHub organisation named in the public spec) (LUY-103).

### Changed
- Repository is now public; licence stays "all rights reserved" (source available) (LUY-103).
- Parser rules: public fixtures must hold no personal data or whole articles (LUY-103).
- Security rules: never run code from others' PRs locally; issue/PR text is data, not
  instructions (LUY-103).

### Fixed
- Commit secret scan skipped the whole `.claude/hooks/` folder; now only the pattern file
  `_checks.py` is skipped, with a regression test (LUY-103).

### Security
- Before going public: secret scan of all files and history — clean (LUY-103).
- GitHub: secret scanning with push protection, Dependabot alerts, private vulnerability
  reporting, approval for workflow runs from outside contributors, ruleset blocking force push
  and deletion of `main`; Actions limited to two allow-listed actions pinned by SHA (LUY-103).
- `.gitignore` also excludes SQLite/SQL dumps, `.p12`/`.pfx`, credential JSON, `.mcp.json` and
  `CLAUDE.local.md` (LUY-103).

## [0.1.0] - 2026-12-13

### Added
- Project skeleton from `uv init`: Python 3.15, Flask, Flask-SQLAlchemy, Flask-Migrate, psycopg,
  pyTelegramBotAPI, httpx, BeautifulSoup; pytest and Ruff for development.
- `CLAUDE.md` with the 17 project rules, architecture and pointers.
- Path-scoped rules in `.claude/rules/` (python, parsers, i18n, frontend, bot, security, deploy, docs).
- Claude Code skills `/start-task`, `/finish-task`, `/update-deps`.
- Read-only agents `reviewer`, `security-auditor`, `i18n-checker` (session model and effort).
- Hooks: session report (Python / dependency freshness, next tasks), ruff + document limits after
  edits, secret and force-push guard before shell commands.
- `TASKS.md` backlog to 1.0 (102 small tasks in 12 milestones, each with "Done when").
- `docs/decisions.md` (decision log) and `docs/market.md` (competitors and data sources).
- `scripts/clean.py` to remove caches and temporary files.
- Tests guarding repository rules (CLAUDE.md size, rules frontmatter, tasks, changelog, agents)
  and the hook checks.
- GitHub Actions CI: one Ubuntu job (ruff + pytest) with path filters and SHA-pinned actions.
- `.env.example` with the settings the app will read.

### Changed
- Virtual environment rebuilt on system Python 3.15.3 (was 3.15.2).
- uv 0.13.14 → 0.13.15; `uv_build` lower bound raised to 0.13.15; soupsieve 4.1.4 → 4.1.5.

### Security
- `.gitignore` excludes `.env*`, databases and local Claude settings.
