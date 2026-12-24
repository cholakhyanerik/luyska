# Street source for the address directory (LUY-013)

> Built since (LUY-124, D-042): no. 1 «ԼԵՆԻՆԱԿԱՆԻ» is Սեբաստիայի փողոց (OSM `old_name`
> "Leninakan street"), an alias through `data/street_overrides.json`. The matcher (LUY-019,
> D-046) resolves the found ones; `tests/fixtures/ena/yerevan-street-names.json` holds them
> and 99 more, labelled. LUY-123 (D-058): the missing nos. 4, 6, 46 and 47 are held as
> unidentified in the overrides, with what was tried. The text below is the research as of
> 2026-12-16. LUY-132 (D-070) settled 4, 6 and 46; no. 47 is a street of Kanaker-Zeytun whose
> present name is unknown.
>
> 2026-12-23 (LUY-141, D-068), two sources it missed: the city's toponym register on
> gis.yerevan.am (1 581 lines, 184 areas; no licence, so only single lookups as evidence) and the
> council's decisions on yerevan.am, listed by month since 2009 (official documents: the source
> of renamings).

Checked 2026-12-16. Decision: D-037 in [decisions.md](decisions.md) — OpenStreetMap is the
source; no usable municipal list exists.

## Candidates
| Source | What it holds | Languages | Access | Verdict |
| --- | --- | --- | --- | --- |
| OpenStreetMap (Overpass) | 1 315 street names on 5 427 ways in Yerevan; 12 district boundaries; 10 metro stations; 17 block names on addresses (`addr:place`); 127 more `addr:street` values, mostly noise (below) | Armenian `name` on 1 303 names; `name:ru` 96.0 %, `name:en` 97.7 %, `old_name` 5.1 % | JSON over HTTP; the public endpoint was often at capacity (502), the `maps.mail.ru` mirror answered | **Chosen** (ODbL 1.0) |
| Government decision N 383-Ն of 17.04.2008 (arlis.am, consolidated 21.02.2015) | 504 natural and cultural objects: hills, gorges, parks, monuments, stations — **no streets** | hy | PDF | Not a street list |
| Cadastre Committee address register (geoportal.am, e-cadastre.am) | Every address, standardised | hy | Map viewer only; geoportal.am/map loads its map from an internal host (`info.cadastre.itc`); no download, API or licence | Not usable |
| Yerevan municipality (yerevan.am) | Street names only in single naming/renaming decisions of the Council | hy | No published list | Not usable |
| Wikipedia: «Երևանի փողոցների ցանկ», «Список улиц Еревана» | 173 / 201 major streets | hy / ru | API; CC BY-SA | Too small: 13 of the 50 below |

## Comparison: 50 streets as ENA writes them
Method: ENA's emergency log (`Info.aspx?id=5`, hy/ru/en pages, 2 826 rows from 13.02.2025 to
16.12.2026, 1 044 in Yerevan) has 135 distinct Yerevan street, block and station names; 50
were drawn at random (seed 13). Each hy name was looked up in the OSM snapshot after case
folding, «և» → «եվ», dropping type words and initials, then by hand among the closest
candidates. The ru and en spellings are ENA's own for the same row (paired by time, house and
subscriber count; 42 of 50 paired). ENA's text is copied as published, Cyrillic letters inside
the English names included. "Other name" = found only through a rule beyond normalising: a
dropped first name, a synonym, an old name or other initials.

**Result: 44 found (31 by name, 5 under another name, 3 blocks, 1 district, 4 metro
stations), 1 partial, 5 missing.**

| # | ENA hy | ENA ru | ENA en | OSM object (hy · ru · en) | Result |
| --- | --- | --- | --- | --- | --- |
| 1 | ԼԵՆԻՆԱԿԱՆԻ փող. | ЛЕНИНАКАНИ ул. | LЕNINAKANI str. | — | **missing** |
| 2 | ԾՈՎԱԿԱԼ ԻՍԱԿՈՎԻ պող. | ЦОВАКАЛ ИСАКОВИ просп. | TSOVAKAL ISAKOVI ave. | Ադմիրալ Իսակովի պողոտա · проспект Адмирала Исакова · Admiral Isakov Avenue | found, other name — synonym ծովակալ = ադմիրալ |
| 3 | ԴԱՎԹԱՇԵՆ-4 | ДАВТАШЕН-4 | DAVTHASHЕN-4 | addr:place Դավթաշենի 4-րդ թաղամաս | found, block — 104 addresses |
| 4 | ԷՋՄԻԱԾՆԻ խճ. | ЭДЖМИАЦНИ шоссе | EDJMIATSNI road | — | **missing** |
| 5 | ԳՅՈՒԼԻՔԵՎԽՅԱՆ փող. | ГЮЛИКЕВХЯН ул. | GYULIQЕVKHYAN str. | Հայկ Գյուլիքևխյան փողոց · улица Айка Гюликевхяна · Hayk Gyulikevkhyan street | found, other name — ENA drops the first name |
| 6 | ԶԵՅԹՈՒՆԻ 4 փող. | — | — | — | **missing** |
| 7 | ՏԻԳՐԱՆ ՊԵՏՐՈՍՅԱՆ փող. | ТИГРАН ПЕТРОСЯН ул. | TIGRAN PЕTROSYAN str. | Տիգրան Պետրոսյանի փողոց · улица Тиграна Петросяна · Tigran Petrosyan street | found |
| 8 | Գ.ՆԺԴԵՀԻ ՀՐԱՊԱՐԱԿ մ/կայ. | С.НЖДЕИ РАПАРАК м/кай. | V.NZHDЕHI HRAPARAK m/kay. | Գարեգին Նժդեհի հրապարակ · Площадь Гарегина Нжде · Garegin Nzhdeh square | found, station — metro station |
| 9 | ԱՇՈՏ ՀՈՎՀԱՆՆԻՍՅԱՆ փող. | АШОТ ОВАННИСЯН ул. | ASHOT HOVHANNISYAN str. | Աշոտ Հովհաննիսյան փողոց · улица Ашота Ованисяна · Ashot Hovhannisyan street | found |
| 10 | ԼՈՒԿԱՇԻՆԻ փող. | — | — | Լուկաշինի փողոց · улица Лукашина · Lukashin street | found |
| 11 | ՉԱՐԲԱԽ մ/կայ. | — | — | Չարբախ · Чарбах · Charbakh | found, station — metro station |
| 12 | ԲԱԲԱՅԱՆ փող. | БАБАЯН ул. | BABAYAN str. | Բաբայան փողոց · улица Бабаяна · Babayan street | found |
| 13 | ՆՈՐ ՆՈՐՔԻ 7 զանգված | НОР НОРКИ 7 массив | NOR NORQI 7 massive | Նոր Նորքի 7-րդ զանգված · 7-й массив Нор-Норка · Nor Nork Block 7 | found, block — place=neighbourhood |
| 14 | ՎՐԹԱՆԵՍ ՓԱՓԱԶՅԱՆ փող. | ВРТАНЕС ПАПАЗЯН ул. | VRTHANЕS PHAPHAZYAN str. | Վրթանես Փափազյան փողոց · улица Вртанеса Папазяна · Vrtanes Papazyan street | found |
| 15 | ԱԼԻԽԱՆՅԱՆ ԵՂԲԱՅՐՆԵՐԻ փող. | АЛИХАНЯН ЕГБАЙРНЕРИ ул. | ALIKHANYAN ЕGHBAYRNЕRI str. | Ալիխանյան եղբայրների փողոց · улица братьев Алиханян · Alikhanyan Brothers street | found |
| 16 | ԶԱՐՅԱՆ փող. | ЗАРЯН ул. | ZARYAN str. | Նաիրի Զարյան փողոց · улица Наири Заряна · Nairi Zaryan street | found, other name — ENA drops the first name (the only candidate) |
| 17 | ԱՐԱՐԱՏՅԱՆ փող. | АРАРАТЯН ул. | ARARATYAN str. | Արարատյան փողոց · улица Араратян · Araratyan street | found |
| 18 | ՈՍԿԵՐԻՉՆԵՐԻ փող. | — | — | Ոսկերիչների փողոց · улица Воскеричнери · Voskerichnery street | found |
| 19 | ՄԵԼՔՈՒՄՈՎԻ փող. | МЕЛКУМОВИ ул. | MЕLQUMOVI str. | Մելքումովի փողոց · улица Мелкумова · Melkumov srteet | found |
| 20 | ԿՈՄԻՏԱՍԻ պող. | — | — | Կոմիտասի պողոտա · проспект Комитаса · Komitas avenue | found |
| 21 | ԱԶԱՏՈՒԹՅԱՆ նրբ. | АЗАТУТЯН проезд | AZATUTHYAN passage | Ազատության պողոտա նրբանցք · переулок проспекта Азатутян · Azatutyan Avenue lane | found |
| 22 | ԳԱՅԻ պող. | ГАЙИ просп. | GAYI ave. | Գայի պողոտա · проспект Гая · Gai avenue | found |
| 23 | ՇՈՎՐՈՅԱՆ փող. | ШОВРОЯН ул. | SHOVROYAN str. | Շովրոյան փողոց · улица Шовроян · Shovroyan street | found |
| 24 | ԱՐԻՆ ԲԵՐԴԻ փող. | АРИН БЕРДИ ул. | ARIN BЕRDI str. | Արին Բերդի փողոց · улица Арин Берд · Arin Berd street | found |
| 25 | ԱՇՏԱՐԱԿԻ խճ. | АШТАРАКИ шоссе | ASHTARAKI road | Աշտարակի խճուղի · Аштаракское шоссе · Ashtarak highway | found |
| 26 | ՆՈՐՔԻ 9 փող. | НОРКИ 9 ул. | NORQI 9 str. | Սարգիս Բաղդասարյան փողոց · улица Саркиса Багдасаряна · Sargis Baghdasaryan street | found, other name — ENA uses the old name (OSM `old_name`) |
| 27 | ՇԱՐՈՒՐԻ փող. | ШАРУРИ ул. | SHARURI str. | Շարուրի փողոց · улица Шарури · Sharuri street | found |
| 28 | ՍԻԼԻԿՅԱՆ 13 փող. | СИЛИКЯН 13 ул. | SILIKYAN 13 str. | Սիլիկյան թաղամաս 13-րդ փողոց · 13-я улица Силикян · Silikyan 13th street | found — ordinal 13 = 13-րդ |
| 29 | ՎԱՆԹՅԱՆ փող. | ВАНТЯН ул. | VANTHYAN str. | Վանթյան փողոց · улица Вантяна · Vantyan street | found |
| 30 | ՇԻՐԱԿԻ փող. | ШИРАКИ ул. | SHIRAKI str. | Շիրակի փողոց · улица Ширака · Shirak street | found |
| 31 | ՎՇՏՈՒՆՈՒ փող. | ВШТУНУ ул. | VSHTUNU str. | Վշտունու փողոց · улица Вштуни · Vshtuni street | found |
| 32 | ՍԻԼԻԿՅԱՆ թաղ. | СИЛИКЯН кварт. | SILIKYAN block | Սիլիկյան թաղամաս N-րդ փողոց | partial — only its numbered streets; no area object |
| 33 | ՍԱՍՈՒՆՑԻ ԴԱՎԻԹ մ/կայ. | САСУНЦИ ДАВИТ м/кай. | SASUNCI DAVITH m/kay. | Սասունցի Դավիթ · Сасунци Давид · Sasuntsi David | found, station — metro station (a street has the name too) |
| 34 | ԱՐԳԻՇՏԻԻ փող. | АРГИШТИИ ул. | ARGISHTII str. | Արգիշտի փողոց · улица Аргишти · Argishti street | found |
| 35 | Գ. ՔՈՉԱՐ փող. | КОЧАР С. ул. | QOCHAR V. str. | Գևորգ Քոչարի փողոց · улица Геворга Кочара · Gevorg Qochar street | found, other name — initials disagree: Գ. / С. / V. |
| 36 | ԴԱՎԹԱՇԵՆ թաղ. | — | — | Դավթաշեն · Давташен · Davtashen | found, district — no house: a district-level target |
| 37 | ԲԱԳՐԵՎԱՆԴԻ փող. | БАГРЕВАНДИ ул. | BAGRЕVANDI str. | Բագրևանդի փողոց · улица Багреванда · Bagrevand street | found |
| 38 | ԹԱՄԱՆՅԱՆ փող. | ТАМАНЯН ул. | THAMANYAN str. | Թամանյանի փողոց · улица Таманяна · Tamanyan street | found |
| 39 | ՆՈՐԱԳՅՈՒՂ | НОРАГЮГ | NORAGYUGH | Նորագյուղ փողոց · улица Норагюх · Noragyugh street | found — 638 addresses |
| 40 | ԽՆԿՈ-ԱՊՈՐ փող. | ХНКО-АПОР ул. | KHNKO-APOR str. | Խնկո Ապոր փողոց · улица Хнко Апер · Khnko Aper street | found |
| 41 | ԾԱՐԱՎ ԱՂԲՅՈՒՐԻ փող. | ЦАРАВ АГБЮРИ ул. | TSARAV AGHBYURI str. | Ծարավ Աղբյուրի փողոց · улица Царав Агпюр · Tsarav Aghbyur street | found |
| 42 | ԵՐԻՏԱՍԱՐԴԱԿԱՆ մ/կայ. | — | — | Երիտասարդական · Еритасардакан (Молодёжная) · Yeritasardakan | found, station — metro station |
| 43 | ՄԱՐՇԱԼ ԲԱԲԱՋԱՆՅԱՆ փող. | МАРШАЛ БАБАДЖАНЯН ул. | MARSHAL BABADJANYAN str. | Մարշալ Բաբաջանյանի փողոց · улица Маршала Бабаджаняна · Marshal Babajanyan street | found — a lane of the same name matched first |
| 44 | ԴԱՎԹԱՇԵՆ-2 | ДАВТАШЕН-2 | DAVTHASHЕN-2 | addr:place Դավթաշենի 2-րդ թաղամաս | found, block — 126 addresses |
| 45 | ՆՈՒԲԱՐԱՇԵՆԻ խճ. | НУБАРАШЕНИ шоссе | NUBARASHЕNI road | Նուբարաշենի խճուղի · шоссе Нубарашена · Nubarashen highway | found |
| 46 | ՀԱՂԹԱՆԱԿԻ փող. | АГТАНАКИ ул. | HAGHTHANAKI str. | — | **missing** — only Հաղթանակ 1-ին…12-րդ փողոց |
| 47 | ԳՈՐԾԿՈՄԻ փող. | — | — | — | **missing** |
| 48 | ՄԱՆԱՆԴՅԱՆ փող. | МАНАНДЯН ул. | MANANDYAN str. | Մանանդյան փողոց · улица Манандяна · Manandyan street | found |
| 49 | ԱՐԱՄԻ փող. | АРАМИ ул. | ARAMI str. | Արամի փողոց · улица Арама · Aram street | found |
| 50 | ԳՐԻԳՈՐ ՀԱՍՐԱԹՅԱՆ փող. | АСРАТЯН ул. | HASRATHYAN str. | Գրիգոր Հասրաթյանի փողոց · улица Григора Асратяна · Grigor Hasratyan street | found |

## Findings for later tasks
- **Resolve the Armenian page.** ENA's ru and en names transliterate ENA's Armenian spelling,
  often a genitive («ШИРАКИ ул.», «GOGOLI str.»): after case folding and dropping the type
  word they equal OSM's `name:ru` for 3 of the 38 found streets (4 if «проспекта» in «переулок
  проспекта Азатутян» counts as a type word) and `name:en` for 7. The ru/en
  pages also drop the street in some rows («с.АВШАР, 2/1» against «գ.ԱՎՇԱՐ, ԽՈՐԵՆԱՑՈՒ փող. 2/1»)
  and disagree on initials (Գ. / С. / V. for Kochar and for Nzhdeh). LUY-019, LUY-024.
- **The type word decides between same-named objects.** Street and lane (#27, #43, #49),
  avenue and lane (#21), highway and street (#45), station and street (#33), block and street
  (#3): with the type word dropped, #43 matched the lane before the street. LUY-017, LUY-019.
- **Endings and forms differ.** A final «ի» differs between ENA and OSM in 7 of the 50
  (Պետրոսյան / Պետրոսյանի, Արգիշտիի / Արգիշտի); «ԴԱՎԹԱՇԵՆ-4» is «Դավթաշենի 4-րդ թաղամաս»;
  «ՍԻԼԻԿՅԱՆ 13» is «13-րդ». LUY-017.
- **ENA shortens and keeps old names.** First names dropped (Գյուլիքևխյան, Զարյան), a synonym
  (ծովակալ = ադմիրալ), other initials (Գ. Քոչար = Գևորգ Քոչարի), an old name (Նորքի 9-րդ
  փողոց, now Սարգիս Բաղդասարյան, kept in OSM `old_name`). LUY-019, LUY-123.
- **OSM old and alternative names clash.** 9 `old_name` / `alt_name` values equal another
  street's current `name` exactly (Պապ Թագավորի has old name Ամիրյան; Կարեն Դեմիրճյանի has
  Արամի and Փավստոս Բուզանդի), and old names sit on single segments. Such a value is never an
  alias; a street's own name beats any alias. LUY-124, LUY-019.
- **Not every address has a street.** 308 of the 1 044 Yerevan rows have no type word:
  blocks with house numbers (ՆՈՐԱԳՅՈՒՂ 265 — 279 rows; ԴԱՎԹԱՇԵՆ-4 41) and metro stations
  («մ/կայ.», no house); one row names a whole district («ԴԱՎԹԱՇԵՆ թաղ.», no house). The
  directory needs blocks and stations; a district row is a district-level target. LUY-024,
  LUY-027, LUY-124.
- **Address-only names are mostly noise.** Of the 127 `addr:street` values that match no way,
  62 are not Armenian ("Nalbandyan street", "улица Абовяна") and 79 sit on one address. Of the
  65 Armenian ones, with a fold that keeps the final type word (inner «փողոց» and a final «ի»
  dropped), 23 repeat a mapped name («Մելիք Մելիքյան նրբանցք»), 10 differ from one only in the
  type word — a lane named after its street («Սուվորովի նրբանցք», 13 addresses, beside
  «Սուվորովի փողոց») — and 12 on ≥ 3 addresses are candidates (Լենինգրադյան փողոց: 113). A
  type-blind fold would turn such lanes into aliases of their streets. 3 of the 20
  `addr:place` values are not blocks («Երևան», "Avan", a whole address). LUY-124.
- **OSM names need checks.** 12 of 1 315 `name` values are not Armenian ("Erebuni Airport",
  "I", «Lևոն Ներսիսյան փողոց» with a Latin L); 119 names have different ru or en names on
  different segments; spellings vary («улица Араратян», «Melkumov srteet»); one street can
  carry several `name` spellings (Շովրոյան / Շովրոյանի); 30 names have no `name:en`, 52 no
  `name:ru`; two station names equal square names (Գարեգին Նժդեհի հրապարակ). LUY-124, LUY-018.
- **Districts.** OSM has the 12 districts as `admin_level=5` boundaries inside Yerevan
  (relation 364087), with hy/ru/en names; some English names differ from common spellings
  («Nor Norq», «Norq Marash», «Qanaqer-Zeytun»). Address and station results carry no
  coordinates unless asked: query per district area. LUY-014, LUY-015.
- **Overpass terms** (FOSSGIS, overpass-api.de): an identifying User-Agent, one connection per
  script, attribution with a link to openstreetmap.org/fixthemap, an operator email on the
  website, no mass downloads; the busy page points automated or high-volume users to their own
  instance. LUY-014, LUY-035.

## Sources
- OSM data © OpenStreetMap contributors, ODbL 1.0: https://www.openstreetmap.org/copyright
- Overpass API: https://overpass-api.de · terms:
  https://www.fossgis.de/arbeitsgruppen/osm-server/nutzungsbedingungen/ · mirror
  https://maps.mail.ru/osm/tools/overpass/
- ENA emergency log: https://www.ena.am/Info.aspx?id=5&lang=1 (hy), `lang=3` (ru), `lang=2` (en)
- Decision N 383-Ն: https://www.arlis.am/hy/acts/95542
- Cadastre Committee, geographical names: https://cadastre.am/en/geographical-names
- National geoportal: https://www.geoportal.am
- Wikipedia: https://hy.wikipedia.org/wiki/Երևանի_փողոցների_ցանկ ·
  https://ru.wikipedia.org/wiki/Список_улиц_Еревана
