"""ENA's planned announcement (LUY-026, D-054): its text → days, regions, time slots, places.

`span#ctl00_ContentPlaceHolder1_attenbody` holds ENA's announcement of planned outages in free
text, one `<p>` a line; Word splits a line into runs («<u>1</u><u>0</u><u>:00-1</u>…»), which join
again. Lines, in order:

- a lead with the day: «…տեղեկացնում է, որ դեկտեմբերի 8-ին … կդադարեցվի … էլեկտրամատակարարումը`»
  («կհոսանքազրկվեն» in old ones, the day later in the sentence in some). No year, or an
  abbreviation of "this year": the year is the one that puts the day nearest to the fetch; a
  written year («2019թ.») wins. A page may hold several announcements, between lines of stars,
  and a section of «նախնական տեղեկատվություն» (preliminary information) whose days head their
  own blocks («Փետրվարի 19-ին»): those days are `preliminary`;
- a region: Yerevan as a whole («Երևան քաղաքում», «Երևանում», older), one of its districts
  («Երևանի Կենտրոն վարչական շրջան», since 2026) or a marz («Արագածոտնի մարզում»);
- a time slot: «10:00-13:00» (an en dash; an Armenian full stop or a dot for the colon in old
  ones; «11:00-12:00 և 12:30-13:30» two at once; «10:00-ից 13:00»), then the list of places, on
  the same line or the next ones. An end at or before the start, `24:00` included, lies on the
  next day. «Ժամը 10:00-16:00-ն … 1 ժամով մաս-մաս կդադարեցվի …» is a slot of its own;
- a footer (the call centre's numbers, a safety reminder, other notices): ignored up to the next
  lead or line of stars.

Nothing is dropped: a lead whose day cannot be read, a line with a time that is no slot, a slot
without a list, end in `unread` (an `UnparsedLine`, `MALFORMED`).

The list of a slot: places and notes separated by commas. `PlannedPlace` is a street, block or
settlement with the houses `parse_houses()` reads after its type word; `area` the parts named
before it with an Armenian comma («Նոր Նորքի 1-ին զանգ.» for «Նանսենի փ. 2, Գայի փ. 8», until
another area), a settlement in the genitive («Արտաշատ քաղաքի Սպանդարյան, Իսահակյան
փողոցները»), a settlement itself («Մասիս քաղաք, Արարատյան փողոց»), a block before a street
(«Անի թաղամաս Մ. Ավետիսյան փ. 3»). A list of streets is read street by street, with the name
before it: «Ավանեսովի 1, 2 փողոցները», «Սիլիկյան թաղ. 1, 3 փողոցների սեփական տներ» (Սիլիկյան
թաղ. 3 փողոց), «3-րդ, 5-րդ փողոցների» after «Ավան» (Ավան 3-րդ փողոց), «Արեշ 4փ. 69-100; 15փ.
1-34» (Արեշ 15 փ.), «Ծերենցի, Միքայելյան, Ջիվանի փողոցներ» (a plural type word names the bare
names before it). An item that opens with a number goes on the one before only when it holds
houses («, 45, 47 շենքերը») or a way of that street («; 15փ. 1-34», «, 4 փողոց 14-46» after «2
փողոց», a lane after a street): «26 Կոմիսարների», «15-րդ թաղամաս 3» are items of their own.
«մասնակի» (partially) and a part of a street («վերջնամաս») make a place `partial`; so does a kind
of house without numbers («Ղափանցյան փողոցի սեփական տներ»: only its private houses), and what
an item's end says holds for all of it. «բացառությամբ …» (except) makes the area partial and
the exceptions a note.

A street joined to its series («Նոր Արեշ փ. 1-62; 1փ. 6-15»), a building named by its order («2-րդ
շենք» after a block) and a block's number after a comma («Դավիթաշեն, 2-րդ թաղամաս, 13») are read
where the names allow no other reading, else partially (LUY-137, D-064).

Notes are what names no address: subscribers and what lies nearby («հարակից ոչ
բնակիչ-բաժանորդներ», «կից նրբանցքների առանձնատներ»), companies («“…” ՍՊԸ»), institutions
(«թիվ 112 դպրոց»), underpasses, ENA's own feeders («ՆՈՒՇ բջ 14»; the place after one is read).
People are never streets and go to `people`, apart, so that storage can drop
or mask them: sole traders («…» ԱՁ), owners («սեփականատերեր» before «Ա. …»), citizens («քաղ.
“Ա. …”») and named subscribers («“Ա. …” բաժանորդը»); storage passes every text it keeps
through `people_mask()`, a safety net for names the parser misses. An item is split at «և»
before a name, a quote, a numbered institution or an institution first («Կորի փողոց 12 և «…»
ՍՊԸ»), and a note ends at the subscribers' word («… բաժանորդներ Պռոշյան փ. 20/23» keeps the
street).

The page is hostile input. Only the span is read, at most `ANNOUNCEMENT_LENGTH` characters of
markup, by a streaming `HTMLParser` that follows HTML for comments, scripts and attributes and
stops where the span closes; its text may hold `TEXT_LENGTH`. A list item longer than
`LINE_LENGTH` is unread, a piece of one (between «և»s or ENA's feeders) may name at most
`MAX_ITEM_STREETS` streets and the page
`MAX_PLACES` places and, with their houses and over the slots' spans, `MAX_ROWS` rows of targets
(more raise `ParseError`); the houses of one text are read once per slot.
`ParseError` when the page lacks one whole span. Only the Armenian page is read (D-037).
"""

import hashlib
import re
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import StrEnum
from functools import lru_cache
from html.parser import HTMLParser
from itertools import count, pairwise
from typing import Any, Final, NamedTuple

from luyska.addresses.houses import Houses, parse_houses
from luyska.addresses.normalize import (
    INVISIBLE,
    StreetType,
    normalize_name,
    street_key,
    type_word,
)
from luyska.languages import Language
from luyska.models.outage import LINE_LENGTH, OutageKind, Utility
from luyska.models.text import one_line
from luyska.parsers.ena import ParseError
from luyska.times import ONE_DAY, yerevan_date, yerevan_moment

__all__ = [
    "ANNOUNCEMENT_LENGTH",
    "MAX_ITEM_STREETS",
    "MAX_OUTAGES",
    "MAX_PLACES",
    "MAX_ROWS",
    "MAX_SPANS",
    "PEOPLE",
    "SPAN_ID",
    "TEXT_LENGTH",
    "PlannedAnnouncement",
    "PlannedDay",
    "PlannedOutage",
    "PlannedPlace",
    "PlannedSlot",
    "Region",
    "RegionKind",
    "Span",
    "StoredSpan",
    "match_spans",
    "outage_hash",
    "outage_values",
    "parse_planned",
    "people_mask",
]

SPAN_ID: Final = "ctl00_ContentPlaceHolder1_attenbody"
ANNOUNCEMENT_LENGTH: Final = 2_000_000  # characters of markup; 845 000 seen (2020, Word comments)
TEXT_LENGTH: Final = 300_000  # characters of text in it; 19 000 seen (2025)
MAX_PLACES: Final = 5_000  # on one page; 400 seen
MAX_SPANS: Final = (
    8  # time ranges of one slot; 2 seen: each is an outage holding all the slot's rows
)
MAX_OUTAGES: Final = 1_000  # slots times their spans on one page; 129 seen
MAX_ROWS: Final = 20_000  # houses of the places, for each span of their slot; 606 seen on a page
MAX_ITEM_STREETS: Final = 60  # streets one list item may name («Սարի Թաղ 13-28 փողոցներ»: 16)
_MAX_LANE_STREETS: Final = 6  # listed streets a lane after them is possibly each one's

# --- The span ---------------------------------------------------------------------------------
_SPAN_TAG: Final = re.compile(r"<span\b[^<>]*\bid\s{0,5}=\s{0,5}[\"']?", re.IGNORECASE)
_TAG_REACH: Final = 500  # characters before the id where its tag may open
_BLOCKS: Final = frozenset({"p", "div", "li", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6"})
_HIDDEN: Final = frozenset({"script", "style"})
# ENA writes « » as private-use U+F6B6 and U+F6B7 on some pages, the one-dot leader for a period.
_FORMS: Final = {0xF6B6: "«", 0xF6B7: "»", 0x2024: "."}
_PRIVATE: Final = re.compile("[\ue000-\uf8ff]")

# --- Lines ------------------------------------------------------------------------------------
_MONTHS: Final = (
    "հունվարի", "փետրվարի", "մարտի", "ապրիլի", "մայիսի", "հունիսի", "հուլիսի", "օգոստոսի",
    "սեպտեմբերի", "հոկտեմբերի", "նոյեմբերի", "դեկտեմբերի",
)  # fmt: skip
_DAY: Final = re.compile(
    rf"(?:(?<!\d)(20\d\d)\s?թ\s?\.?\s*)?(?<!\w)({'|'.join(_MONTHS)})\s+(\d{{1,2}})\s?-?\s?ին(?!\w)",
    re.IGNORECASE,
)
_CUT_OFF: Final = re.compile(r"կհոսանքազրկվ|կդադարեցվ")  # "will be cut off", "will stop"
_INFORMS: Final = "տեղեկացնում"  # a main announcement's lead, never a preliminary day's
_PRELIMINARY: Final = re.compile(r"նախնական", re.IGNORECASE)
_FOOTER: Final = re.compile(r"Սպառած էլեկտրաէներգիայի|հորդորում է|տեղեկացնում է նաև")
_SEPARATOR: Final = re.compile(r"[-*=_\s]+")
_EDGE_MARKS: Final = " ՝`'.․:։,;"
_CITY: Final = re.compile(r"Երևան(?:ում|ի)?(?:\s+քաղաք(?:ում|ի)?)?", re.IGNORECASE)
_DISTRICT: Final = re.compile(r"Երևանի\s+(.{2,40}?)\s+վարչական\s+շրջան(?:ում|ի)?", re.IGNORECASE)
_MARZ: Final = re.compile(r"([^\W\d_]+(?:[ -][^\W\d_]+){0,2})\s+մա(?:րզ|զր)(?:ում|ի)?", re.I)
_YEREVAN: Final = "Երևան"
_CLOCK: Final = r"(\d{1,2})\s?[:։.]\s?(\d{2})"
_UNTIL: Final = (
    r"(?:\s*[-–—‐‑−]\s*(?:ից\s+(?:մինչ(?:և|եւ)\s+)?)?|\s+ից\s+(?:մինչ(?:և|եւ)\s+)?|\s+)?"
)
_RANGE: Final = rf"{_CLOCK}{_UNTIL}{_CLOCK}"
_TIMES: Final = re.compile(
    rf"(?:ժամը\s+)?(?:{_RANGE})(?:\s*(?:և|եւ|,)\s*(?:{_RANGE}))*(?:\s?-\s?ն(?!\w))?",
    re.IGNORECASE,
)
_ONE_RANGE: Final = re.compile(_RANGE)
_AND: Final = frozenset({"և", "եւ"})
# «Ժամը 10:00-16:00-ն ընկած ժամանակահատվածում … 1 ժամով մաս-մաս կդադարեցվի» <places>
_HOURLY: Final = re.compile(rf"Ժամը\s+({_RANGE})\s?-?\s?ն\b.*?կդադարեցվ\w*[՝`:]?\s*", re.I)
_HOURLY_NOTE: Final = "1 ժամով մաս-մաս"
_ENDS_IN_NUMBER: Final = re.compile(r"\d\S{0,10}$")
_OPENS_A_NAME: Final = re.compile(r"[\u0531-\u0556«“\"]")

# --- Items --------------------------------------------------------------------------------------
# Stand-ins: quoted names from U+E000, bracketed remarks from U+F000 (patterns tell them apart).
_QUOTE_STAND_INS: Final = (0xE000, 0xEFFF)
_BRACKET_STAND_INS: Final = (0xF000, 0xF8FF)
_QUOTE_STAND_IN: Final = re.compile("[\ue000-\uefff]")
_QUOTED: Final = re.compile('(?:[«“„"‘]|<<|՛՛)[^«»“”„"‘’<>՛\ue000-\uf8ff]{1,200}(?:[»”“"’]|>>|՛՛)')
_BRACKETED: Final = re.compile(r"\([^()\ue000-\uf8ff]{0,200}\)")
_SEPARATORS: Final = re.compile(r"([,;])")
_WORD: Final = re.compile(r"[^\W\d_]+(?:[-/][^\W\d_]+)*\.?")
_HOUSE_KINDS: Final = (
    r"սեփական|բնակելի|բազմաբնակարանային|առանձնատ\w*|շենք\w*|տներ\w*|տուն\w*|հասցե\w*"
    r"|հասցներ\w*|հանրակացարան\w*|բարակ\w*"
)
_HOUSE_KIND: Final = re.compile(rf"(?<![\w-])(?:{_HOUSE_KINDS})(?![\w-])", re.IGNORECASE)
_HOUSE_PART: Final = re.compile(r"մուտք\w*|մոուտք\w*|հարկ\w*|մասնաշենք\w*", re.IGNORECASE)
_RESIDENTIAL: Final = re.compile(rf"(?:{_HOUSE_KINDS}|ամառանոց\w*|տնակ\w*)", re.IGNORECASE)
# The tokens of the start of an item: a number (or range), a separator, a word, anything else.
_TOKEN: Final = re.compile(
    r"(\d{1,4}(?:/\d{1,4})?(?:-?(?:րդ|ին))?(?:\s?[-–—]\s?\d{1,4}(?:-?(?:րդ|ին))?)?)|([,;])"
    r"|(?<![\w-])(և|եւ)(?![\w-])|([^\W\d_]+(?:[-/][^\W\d_]+)*\.?)|(\S)"
)
_HOUSE_MARKS: Final = frozenset(",;./-–—()՝")
_NUMBER_WORD: Final = re.compile(r"(?<![\w-])թիվ\s?(?=\d)", re.IGNORECASE)
# Where the houses of a name without a type word begin: a number that is no ordinal («2-րդ
# շրջադարձային 2 շենք»), or a kind of house.
_HOUSE_START: Final = re.compile(
    rf"(?<![\w/-])(?:\d+(?![\d/]|-?(?:րդ|ին)(?!\w))|(?:{_HOUSE_KINDS})(?![\w-]))", re.I
)
# A building named by its order: «2-րդ շենք», «1-ին և 2-րդ շենքեր».
_ORDINAL_HOUSES: Final = re.compile(
    r"\d{1,4}-?(?:րդ|ին)(?:\s?(?:,|և|եւ)\s?\d{1,4}-?(?:րդ|ին)){0,30}"
    r"\s+(?:(?:բազմաբնակարանային|բնակելի)\s+)?(?:շենք|հանրակացարան)\w*(?![\w-])",
    re.IGNORECASE,
)
_NAME_START: Final = re.compile(r"(?<!\w)[\u0531-\u0556][\u0561-\u0587]")  # a capitalised word
_OPEN_REMARK: Final = re.compile(r"\([^()\d]*$")  # «2-րդ շենք (մուտքի վերանորոգում/»: never closed
_LEADING_NUMBER: Final = re.compile(r"\d++\S*+\s++(?=[^\W\d_])")  # «26 Կոմիսարների»: in the name
_AREA_MARK: Final = re.compile(r"\s*[՝`]\s*\.?\s*")
_MAX_AREAS: Final = 4  # in one item; 2 seen («Ավան Առինջ», «1-ին միկրո.»)
_PARTIAL: Final = re.compile(
    r"(?:[՝`]\s*)?(?<![\w-])(?:մասնակի|որոշ|մաս-մաս|\w*(?:վերջնամաս|սկզբնամաս)\w*"
    r"|(?:կենտրոնական|հյուսիսային|հարավային|արևելյան|արևմտյան)\s+(?:մաս|հատված)\w*)(?![\w-])",
    re.IGNORECASE,
)
_WHOLE: Final = re.compile(r"(?<![\w-])(?:ամբող[ջ]?ությամբ|ա[մն]բողջովին)(?![\w-])", re.I)
_EXCEPT: Final = re.compile(r"(?<![\w-])բացառությամբ(?![\w-])", re.IGNORECASE)
# Subscribers and what lies nearby, not places: «հարակից ոչ բնակիչ-բաժանորդներ», «և կից
# նրբանցքների առանձնատներ», «բնակիչ-բաժանորդներ», ENA's typos («բժանորդներ», «բաժաներդներ»).
_SUBSCRIBERS: Final = re.compile(
    r"(?<![\w-])(?:հարակից|կից(?!\w)|ոչ[\s-]{0,3}բնակ\w*|բնակիչ[\s-]{0,3}(?:և|ու|բ\w{0,3}ժ)"
    r"|բ\w{0,3}ժան\w*)",
    re.IGNORECASE,
)
# The word that ends such a note, if one does: what follows it is read again.
_SUBSCRIBER_WORD: Final = re.compile(r"բ\w{0,3}ժան\w*", re.IGNORECASE)
_SUBSCRIBER_REACH: Final = 60  # characters from the note's start to that word
_AND_SUFFIXES: Final = (",", "ինչպես նաև", "և", "եւ", " ու")
# People, never streets (D-052's markers), read with quoted names set aside: sole traders,
# owners, families, citizens (ENA's short «քաղ.» before a quoted name), natural persons, a
# quoted name as a subscriber or a house.
_PEOPLE: Final = re.compile(
    r"(?<!\w)(?:ԱՁ|Ա\s*[/.]\s*Ձ|Ֆ\s*/\s*Ա)(?!\w)|անհատ\s+ձեռնարկատեր|սեփականատեր|տնատեր"
    r"|տանտեր|ընտանիք|քաղաքացի(?!ական)|ֆիզիկական\s+անձ|(?<!\w)քաղ\s*\.\s*(?=[\ue000-\uefff«“\"])"
    r"|(?<!\w)[\u0531-\u0556]\.\s?[\u0531-\u0556][\u0561-\u0587]+"
    r"(?:-[\u0531-\u0556][\u0561-\u0587]+)?(?:ի|ու)\s+(?:սեփական\s+)?"
    r"(?:առանձնատուն|տուն)\w*(?!\w)"
    r"|(?<=[\ue000-\uefff»”\"])\s*(?:բաժանորդ|առանձնատ|սեփական\s+տ)",
    re.IGNORECASE,
)
# Institutions, companies and their legal forms: a note unless a street's type word is there.
# Words open one («մարզադպրոց», «մսուր-մանկապարտեզ»); legal forms are whole, in capitals
# («ՊԱՏ» is no «Պատկանյան»); a station is no village («Կայանավան»), a centre with a number a
# block («Կենտրոն 1»).
_INSTITUTION_WORDS: Final = (
    r"(?:\w*դպրոց|\w*դպրանոց|մանկապարտեզ|մսուր|պոլիկլինիկ|հիվանդանոց|ծննդատ|կինոթատր|թատր"
    r"|հյուրանոց|ռեստորան|սուպերմարկետ|շուկա|տոնավաճառ|ընկերությ|կոոպերատիվ|զորամաս|զին\W?մաս"
    r"|զինվորական|ոստիկանությ|գրասենյակ|շատրվան|համալիր|կենտրոն(?!ական)(?!\s*\d)|ինստիտուտ"
    r"|համալսարան|պալատ|գործարան|արտադրամաս|արտադրական|տեսչությ|զինկոմիսարիատ|\w*պետարան"
    r"|առողջարան|վարժարան|հիմնադրամ|օպերատոր|տպարան|ջրամբար|պոլիգոն|\w*կրպակ|հանգստյան|ստորգետնյա"
    r"|\w*տնտեսությ|մաքսա\w+|ուղե?լ?կալ|(?:պոմպա|ենթա|\w*լցա|ավտո|անասնաբուժա|հեռուստա)?կայան"
    r"(?!ավան)|ավտոսերվիս|խանութ|օբյեկտ)"
)
_LEGAL_FORMS: Final = r"(?:ՍՊԸ|ՍՊ\s?Ը|ՓԲԸ|ՓԲ|ԲԲԸ|ՊՈԱԿ|ՀՈԱԿ|ՓՀԵԿ|Պ/Տ|ԱԻՆ|ԱԱԾ|ՊԱՏ)"
# ENA's own feeders, by the cell («բջիջ») of a substation they leave: «ՆՈՒՇ բջ 14», «ՆՈՒՇ բջ 6, 14».
_FEEDER: Final = re.compile(
    r"(?:(?<!\w)[\u0531-\u0556]{2,10}\s+)?(?<!\w)բջ(?:իջ)?\.?\s?\d{1,3}(?![\w/-])"
    r"(?:(?>(?:\s?(?:,|և|եւ)\s?\d{1,3}(?![\w/–—-])){1,30})(?![\d\s,/–—-]*+(?!և|եւ)[\u0561-\u0587]))?"
)
_UNDERGROUND: Final = "ստորգետնյա"  # «ստորգետնյա անցում», an underpass: no street called a passage
_INSTITUTION: Final = re.compile(rf"(?i:(?<!\w){_INSTITUTION_WORDS})|(?<!\w){_LEGAL_FORMS}(?!\w)")
# «և» splits an item before a name, before a quote (not between two quotes: «“Ա” և “Բ”
# թաղամասերը»), before a numbered institution and before an institution.
_AND_PART: Final = re.compile(
    r"\s*(?<![\w-])(?:և|եւ)\s+(?=[\u0531-\u0556]"
    rf"|(?i:թիվ)\s?\d[\d\s,/և-]{{0,40}}+(?i:{_INSTITUTION_WORDS})|(?i:{_INSTITUTION_WORDS}))"
    r"|(?<=[^\s\ue000-\uefff])\s+(?:և|եւ)\s+(?=[\ue000-\uefff])"
)
_SETTLEMENT: Final = re.compile(r"(գյուղ|քաղաք|համայնք|բնակավայր|տարածաշրջան)(ն?եր)?(?:ը|ն|ի|ում)?")
# Which settlement lies in which: a village or town in a community, both in a district.
_RANK: Final = {"տարածաշրջան": 3, "համայնք": 2}  # «գյուղ», «քաղաք», «բնակավայր»: 1
_MAX_NESTING: Final = 4  # settlements in settlements in one item: 3 seen
_PLURAL: Final = re.compile(r"(.{2,}?)ն?եր(?:ը|ի|ն|ին|ից)?")
_ARTICLE: Final = ("ը", "ն")
_LONGEST_TYPE_WORD: Final = 25  # letters: «միկրոշրջանների»; a longer word is no type word
# What a type word is made of: letters of the three scripts, the period, slash and hyphen.
_TYPE_WORD_SHAPE: Final = re.compile(r"[\u0531-\u0587\u0400-\u04ffA-Za-z./-]+")
_ORDINAL: Final = r"(?:-?(?:րդ|ին))?"
_NUMBER: Final = re.compile(rf"(\d{{1,4}}){_ORDINAL}(?:\s?[-–—]\s?(\d{{1,4}}){_ORDINAL})?")
_NUMBER_LIST_TOKEN: Final = re.compile(
    rf"\d{{1,4}}(?:/\d{{1,4}})?{_ORDINAL}(?:\s?[-–—]\s?\d{{1,4}}{_ORDINAL})?|,|և|եւ|\S+"
)
_MAX_RANGE: Final = 30  # «Սարի Թաղ 13-28 փողոցներ»: a wider range is a slip of the pen
_NUMBERED_END: Final = re.compile(rf"\s*\d{{1,4}}{_ORDINAL}\s?([^\W\d_]+\.?)$")
_GLUED: Final = re.compile(r"(?<=\d)(?=[^\W\d_]+\.)")  # «4փ.», «11փ.»: a number and a type word
_NAMES: Final = re.compile(r"\s*(?:,|\s(?:և|եւ)\s)\s*")  # names before one plural type word
# Names whose blocks have numbers, with their highest, as `street_key()` keys: the only ones a
# block's number after a comma belongs to («Դավիթաշեն, 2-րդ թաղամաս»), for «Խանջյան, 16 թաղամաս»
# is a street and the 16th block (a test compares them with the directory).
_NUMBERED_BLOCKS: Final = {"ավան առինջ": 2, "արարատյան": 2, "դավթաշեն": 4, "նոր նորք": 9}
_BLOCK_NAME_LENGTH: Final = 40  # letters; a longer name is not normalised to look there
_NUMBER_RANGE: Final = re.compile(r"\d\s?[-–—]\s?\d")
_SEPARATOR_MARK: Final = re.compile(r"[,;]|(?<![\w-])(?:և|եւ)(?![\w-])")
_LANES: Final = frozenset(
    {StreetType.LANE, StreetType.DEAD_END, StreetType.PASSAGE, StreetType.ROW}
)  # ways of a street
_MAX_WAITING: Final = 100  # names without a type word waiting for a plural one
PEOPLE: Final = "[…]"  # what storage keeps of a note naming people
_PEOPLE_PIECES: Final = re.compile(r"(,|;|\n|\s(?:և|եւ)\s)")  # where `people_mask` cuts a text
_MASK_WORDS: Final = re.compile(r"[\s,;]+")
_MAX_MASKED_NOTES: Final = 1_000  # notes naming people `people_mask` looks for; a page has a few
# A quoted text, bounded (linear: one scan of at most 120 characters per quote mark), and a
# person's initial and name inside one.
_QUOTE_SPAN: Final = re.compile('[«“"][^«»“”"]{1,120}[»”"]')
_BRACKET_SPAN: Final = re.compile(r"\([^()]{0,200}\)")  # a remark, bounded: linear
_INITIAL_NAME: Final = re.compile(r"(?<!\w)[\u0531-\u0556]\.\s?[\u0531-\u0556]")
# A person's name with initials at the end of a text («Ա. Օրինակյանի», bounded: linear), and a word
# of one: «Արամ», «Ա.», glued initials «Ա.Օրինակյանի», «Ա.Բ.», «Օրինակյան-Գուրզադյան».
_INITIALED: Final = re.compile(
    r"(?<!\S)(?:[\u0531-\u0556]\.\s?){1,10}[\u0531-\u0556][\u0561-\u0587]+"
    r"(?:-[\u0531-\u0556][\u0561-\u0587]+){0,2}$"
)
_NAME_WORD: Final = re.compile(
    r"(?:[\u0531-\u0556]\.)*[\u0531-\u0556][\u0561-\u0587]*"
    r"(?:-[\u0531-\u0556][\u0561-\u0587]+){0,2}\.?"
)
_LOWER_START: Final = re.compile(r"[\u0561-\u0587a-z]")
_PLURAL_GENITIVE: Final = ("ների", "երի")
_SEGMENT_TOKEN: Final = re.compile(r"(\d)|(?<=[\w)] )[\u0531-\u0556][\u0561-\u0587]")
# What a number opening a piece cannot be a house with: a name (a capital opening a word), a
# quoted name, a place noun.
_NAMES_SOMETHING: Final = re.compile(
    r"(?<!\w)[\u0531-\u0556][\u0561-\u0587]|[\ue000-\uefff]"
    r"|(?<![\w-])(?:ավան|ամառանոց|թաղ|կոլտնտեսությ|այգ)\w*"
)


class RegionKind(StrEnum):
    CITY = "city"  # Yerevan, no district named
    DISTRICT = "district"  # one of Yerevan's districts
    MARZ = "marz"


class Region(NamedTuple):
    """The heading a slot stands under."""

    kind: RegionKind
    name: str  # «Երևան», «Կենտրոն», «Արագածոտնի» (as written: the marz in the genitive)


class Span(NamedTuple):
    starts_at: datetime  # UTC
    ends_at: datetime  # UTC, after the start


class PlannedPlace(NamedTuple):
    """A street, block or settlement of a slot (see the module docstring)."""

    area: tuple[str, ...]  # what the list names before it, outermost first, as written
    street: str  # «Նար-Դոսի փողոց», «Սիլիկյան թաղ. 3 փողոց»; "" for the area itself (a village)
    houses: Houses
    partial: bool
    text: str  # the list item as written
    # Houses with a number `parse_houses` could not read («53 շենքի 2-րդ փակ. 6-8»): the street
    # is `partial` instead, and this text is kept for review (`UNREADABLE_HOUSES`, LUY-027).
    review: str = ""
    # The name of numbered streets, when this street stands before them without a number («Նոր Արեշ»
    # of «Նոր Արեշ փ. 1-62; 1փ. 6-15»): what to look for when no street is called `street`.
    series: str = ""


class PlannedSlot(NamedTuple):
    """One time slot of a region and the places it names."""

    region: Region
    spans: tuple[Span, ...]  # one, or a few («11:00-12:00 և 12:30-13:30»)
    places: tuple[PlannedPlace, ...]
    notes: tuple[str, ...]  # what names no address: subscribers, companies, institutions
    people: tuple[str, ...]  # notes that name people: personal data, never streets
    unread: tuple[str, ...]  # list items that could not be read (a place's houses: `review`)
    text: str  # the slot's lines as written
    # The region's line as written («Երևանի Կենտրոն վարչական շրջան»); "" when the day's lead or
    # the slot's own line names Yerevan. With the lead, the outage's raw text can be read again.
    heading: str = ""


class PlannedDay(NamedTuple):
    day: date
    preliminary: bool  # from the «նախնական տեղեկատվություն» section
    lead: str  # at most `LINE_LENGTH` characters
    slots: tuple[PlannedSlot, ...]


class PlannedOutage(NamedTuple):
    """One outage of an announcement: one span of a slot (`PlannedAnnouncement.by_outage`)."""

    day: PlannedDay
    slot: PlannedSlot
    span: Span
    content_hash: str


class StoredSpan(NamedTuple):
    """A stored outage of a list, for `PlannedAnnouncement.by_outage(stored=)`."""

    starts_at: datetime  # UTC
    live: bool  # not withdrawn (`Outage.cancelled_at` None)
    begun: bool = False  # at the fetch's time: it happened, it does not move


type Keyed = list[tuple[PlannedDay, PlannedSlot, str]]


class PlannedAnnouncement(NamedTuple):
    language: Language
    days: tuple[PlannedDay, ...]
    unread: tuple[str, ...]  # lines inside an announcement that fit nowhere, each cut to a line
    # The day open (None: no day) when each unread line holding a time was read: a slot the
    # parser may have lost there, which must not look withdrawn (LUY-131).
    unread_days: tuple[date | None, ...] = ()

    @property
    def unread_share(self) -> float:
        """Unread lines among them and the slots: how much of the page could not be read (a
        changed format loses slots, which must not look withdrawn, LUY-131)."""
        total = len(self.unread) + sum(len(day.slots) for day in self.days)
        return len(self.unread) / total if total else 0.0

    def _keyed(self) -> tuple[Keyed, dict[str, tuple[Span, ...]]]:
        """Each slot with its list key (`_list_key`), and the spans of each list: distinct, in
        the order they appear."""
        keyed = [(day, slot, _list_key(day.day, slot)) for day in self.days for slot in day.slots]
        spans: dict[str, dict[Span, None]] = {}
        for _, slot, key in keyed:
            spans.setdefault(key, {}).update(dict.fromkeys(slot.spans))
        return keyed, {key: tuple(found) for key, found in spans.items()}

    def lists(self) -> dict[str, tuple[Span, ...]]:
        """The spans of each list, by list key: what `by_outage` matches to stored outages."""
        return self._keyed()[1]

    def by_outage(
        self, stored: Mapping[str, Mapping[int, StoredSpan]] | None = None
    ) -> dict[str, PlannedOutage]:
        """Each outage, by `content_hash`, in the announcement's order: one per slot and span.
        A slot is known by its day, region and lines without their times (`_list_key`), so a
        time ENA moves updates the stored outage; a list repeated at other times («11:00-12:15»,
        «12:30-13:45», 2026-10-12) is told apart by its spans' order among the list's outages
        (`outage_hash`), and one repeated at the same time (a day both announced and in the
        preliminary section, 2022-08-09) is one outage, the first. `stored`: the stored outages
        of each list key by order (`luyska.parsers.ena.store`), which `match_spans` gives the
        spans by start; without them, a list's spans take the orders they appear in (D-056)."""
        keyed, lists = self._keyed()
        orders = {
            key: dict(zip(spans, match_spans(spans, (stored or {}).get(key, {})), strict=True))
            for key, spans in lists.items()
        }
        found: dict[str, PlannedOutage] = {}
        for day, slot, key in keyed:
            for span in slot.spans:
                digest = outage_hash(key, orders[key][span])
                found.setdefault(digest, PlannedOutage(day, slot, span, digest))
        return found


# --- The span's text --------------------------------------------------------------------------
def _span_start(html: str) -> int:
    """Where the one `<span id=SPAN_ID …` opens."""
    found: list[int] = []
    position = html.find(SPAN_ID)
    while position >= 0:
        end = position + len(SPAN_ID)
        tag = html.rfind("<", max(0, position - _TAG_REACH), position)
        if (
            tag >= 0
            and _SPAN_TAG.fullmatch(html, tag, position) is not None
            and not (html[end : end + 1].isalnum() or html[end : end + 1] in "_-")
        ):
            found.append(tag)
        position = html.find(SPAN_ID, end)
    if len(found) != 1:
        raise ParseError(
            f"the page has {len(found) or 'no'} planned announcement{'s' * (len(found) != 1)}"
        )
    return found[0]


class _Closed(Exception):
    """The span closed: the rest of the page is not read."""


class _Text(HTMLParser):
    """The span's text, a line break at each block's edges and `<br>`; one pass, no tree
    (BeautifulSoup inserting breaks searches each tag's siblings: quadratic on a page of
    `<p>`s). It counts spans as HTML does (`<span/>` opens one; scripts, comments and attribute
    values hold none) and stops at the span's end. Scripts and styles are no text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0
        self.depth = 0
        self.length = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "span":
            self.depth += 1
        elif tag in _BLOCKS or tag == "br":
            self.parts.append("\n")
        elif tag in _HIDDEN:
            self.hidden += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)  # HTML ignores the slash: «<span/>» opens a span

    def handle_endtag(self, tag: str) -> None:
        if tag == "span":
            self.depth -= 1
            if self.depth == 0:
                raise _Closed
        elif tag in _BLOCKS:
            self.parts.append("\n")
        elif tag in _HIDDEN and self.hidden:
            self.hidden -= 1

    def handle_data(self, data: str) -> None:
        if self.hidden:
            return
        self.length += len(data)
        if self.length > TEXT_LENGTH:
            raise ParseError("the planned announcement is too large")
        self.parts.append(data)


def _clean(line: str) -> str:
    text = one_line(INVISIBLE.sub("", line), "line", sys.maxsize) or ""
    return " ".join(_PRIVATE.sub(" ", text.translate(_FORMS)).split())


def _lines(html: str) -> list[str]:
    """The announcement's lines: blocks and `<br>` end one, inline runs join. `ParseError` unless
    the span closes within `ANNOUNCEMENT_LENGTH` characters."""
    start = _span_start(html)
    text = _Text()
    try:
        text.feed(html[start : start + ANNOUNCEMENT_LENGTH])
    except _Closed:
        return [line for raw in "".join(text.parts).split("\n") if (line := _clean(raw))]
    raise ParseError("the planned announcement is cut off or too large")


# --- Days and times ---------------------------------------------------------------------------
def _year(month: int, day: int, today: date) -> date | None:
    """The date of «<month> <day>-ին» nearest to `today` (no year is written)."""
    found: list[date] = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            found.append(date(year, month, day))
        except ValueError:  # 29.02, 31.04
            continue
    return min(found, key=lambda d: (abs((d - today).days), -d.toordinal()), default=None)


def _day(found: re.Match[str], today: date) -> date | None:
    year, month_name, day = found.groups()
    month = _MONTHS.index(month_name.lower()) + 1
    if year is not None:
        try:
            return date(int(year), month, int(day))
        except ValueError:
            return None
    return _year(month, int(day), today)


def _spans(text: str, day: date) -> list[Span] | None:
    """The time ranges at the start of `text` on `day`; None when one is no time of day."""
    spans: list[Span] = []
    for found in _ONE_RANGE.finditer(text):
        if len(spans) == MAX_SPANS:
            return None
        start_hour, start_minute, end_hour, end_minute = map(int, found.groups())
        if start_hour > 23 or start_minute > 59 or end_minute > 59 or end_hour > 24:
            return None
        if end_hour == 24 and end_minute:
            return None
        starts_at = yerevan_moment(day, time(start_hour, start_minute))
        if end_hour == 24:
            ends_at = yerevan_moment(day + ONE_DAY, time(0, 0))
        else:
            ends_at = yerevan_moment(day, time(end_hour, end_minute))
            if ends_at <= starts_at:  # past midnight
                ends_at = yerevan_moment(day + ONE_DAY, time(end_hour, end_minute))
        spans.append(Span(starts_at, ends_at))
    return spans


def _region(line: str) -> Region | None:
    text = line.strip(_EDGE_MARKS)
    if len(text) > 60:
        return None
    if _CITY.fullmatch(text):
        return Region(RegionKind.CITY, _YEREVAN)
    if (found := _DISTRICT.fullmatch(text)) is not None:
        return Region(RegionKind.DISTRICT, found[1].strip())
    if (found := _MARZ.fullmatch(text)) is not None:
        return Region(RegionKind.MARZ, found[1])
    return None


# --- Type words ---------------------------------------------------------------------------------
class _Type(NamedTuple):
    """A type word found in a list item."""

    start: int
    end: int
    stem: str  # the word as one, without its article: «փողոց», «թաղ.», «գյուղ»
    settlement: bool
    plural: bool
    kind: StreetType | None  # a street's type; None for a settlement


@lru_cache(maxsize=4096)
def _type_of(word: str) -> tuple[str, bool, bool, StreetType | None] | None:
    """Stem, settlement, plural and type of a street's or settlement's type word in any of its
    forms; None for any other word, at once for one no type word looks like (too long, other
    characters: NFKC makes 18 of one U+FDFA). Cached: a list repeats its words."""
    if len(word) > _LONGEST_TYPE_WORD or _TYPE_WORD_SHAPE.fullmatch(word) is None:
        return None
    if (found := _SETTLEMENT.fullmatch(normalize_name(word))) is not None:
        return word[: len(found[1])], True, found[2] is not None, None
    if (kind := type_word(word, strict=True)) is not None:
        return word, False, False, kind
    if word.endswith(_ARTICLE) and (kind := type_word(word[:-1], strict=True)) is not None:
        return word[:-1], False, False, kind
    plural = _PLURAL.fullmatch(word)
    if plural is not None and (kind := type_word(plural[1], strict=True)) is not None:
        return plural[1], False, True, kind
    return None


def _types(text: str) -> Iterator[_Type]:
    before = ""
    for word in _WORD.finditer(text):
        if before.lower() != _UNDERGROUND and (found := _type_of(word[0])) is not None:
            yield _Type(word.start(), word.end(), *found)
        before = word[0]


def _first_type(text: str, *, settlement: bool) -> _Type | None:
    return next((found for found in _types(text) if found.settlement is settlement), None)


def _join(*parts: str) -> str:
    return " ".join(" ".join(parts).split())


def _rank(area: str) -> int:
    """How large a settlement `area` names: 3 a district of a marz, 2 a community, 1 a town or
    village, 0 no settlement («Ավան»)."""
    found = _first_type(area, settlement=True)
    return 0 if found is None else _RANK.get(normalize_name(found.stem), 1)


def _name_of(area: str) -> str:
    """An area as the name of its numbered streets: «Ավան», «Դավթաշեն գյուղ» → «Դավթաշեն»."""
    found = _first_type(area, settlement=True)
    return area[: found.start].strip() if found is not None else area


# --- Streets of one item ------------------------------------------------------------------------
def _numbers(text: str, *, plural: bool = True) -> tuple[str, list[str]] | None:
    """A name and the street numbers after it («Ավանեսովի 1, 2», «3-րդ, 5-րդ», «13-28»,
    «1-4-րդ»), no more than show that the item names too many; None when `text` ends in no
    number. Before a singular type word (`plural` false) an ordinal range stays one number: it
    is no range of houses, and one street has no such name (a line for review)."""
    tokens = list(_NUMBER_LIST_TOKEN.finditer(text))
    first = len(tokens)
    while first > 0 and (tokens[first - 1][0][0].isdigit() or tokens[first - 1][0] in {",", *_AND}):
        first -= 1
    numbers: list[str] = []
    for token in tokens[first:]:
        if len(numbers) > MAX_ITEM_STREETS:
            break
        if not token[0][0].isdigit():
            continue
        found = _NUMBER.fullmatch(token[0])
        ordinal = not {"ր", "ի"}.isdisjoint(token[0])
        if found is not None and found[2] is not None and (plural or not ordinal):
            low, high = int(found[1]), int(found[2])
            if 0 < high - low <= _MAX_RANGE:
                numbers += map(str, range(low, high + 1))
                continue
        numbers.append(token[0])
    if not numbers:
        return None
    return text[: tokens[first].start()].strip(" ,"), numbers


def _starts_with_number(text: str) -> bool:
    return text[:1].isdigit()


def _base(street: str) -> str:
    """A street without its last numbered type («Արեշ 4 փ.» → «Արեշ»): the name its next ways
    («; 15փ. 1-34») take."""
    found = _NUMBERED_END.search(street)
    if found is not None and _type_of(found[1]) is not None:
        return street[: found.start()].strip()
    return street


def _split_ways(text: str) -> tuple[str, list[tuple[str, str]]]:
    """The houses after a street, and the other ways of its name with the separator before
    each: «69-100; 15փ. 1-34, 3» → «69-100», [(«;», «15փ. 1-34, 3»)]. A way opens at the separator
    before its number: the one right before a type word («, 4 փողոց 14-46»), or before the whole
    list a plural one closes («և 10, 11 փողոցները»), unless that list follows a type word itself
    («փողոցի 1-ին և 2-րդ նրբանցքների»: lanes of that street). A lane after a way that is a street
    is that street's, and stays in its text («9-րդ փող. 1-ին նրբանցք, 2-րդ նրբանցքի»). One pass
    over the tokens."""
    cuts: list[int] = []
    in_street = False  # the last way is one street: its lanes may follow
    separator: int | None = None  # where the last separator stands, if it is the last token
    run: int | None = None  # the separator that opened the run of numbers in progress
    in_run = False
    number_after: int | None = None  # the separator right before the run's last number
    for token in _TOKEN.finditer(text):
        number, mark, conjunction, word, _ = token.groups()
        if number is not None:
            if not in_run:
                run, in_run = separator, True
            number_after, separator = separator, None
            continue
        if mark is not None or conjunction is not None:
            if mark == ";":
                in_run = False
            separator = token.start()
            continue
        if word is not None and in_run and separator is None:
            found = _type_of(word)
            if found is not None and not found[1]:
                cut = run if found[2] else number_after
                if cut is not None and (not cuts or cut > cuts[-1]):
                    lane = found[3] in _LANES
                    if not (lane and in_street):
                        cuts.append(cut)
                        in_street = not lane and not found[2]
        in_run, separator = False, None
    if not cuts:
        return text, []
    return text[: cuts[0]], [
        (text[a : a + 1], text[a:b].lstrip(" ,;և")) for a, b in pairwise([*cuts, len(text)])
    ]


def _way_base(street: str, found: _Type, numbered: bool, separator: str, way: str) -> str | None:
    """The name a way after `street` takes: the street for its lane («Ա.Խաչատրյան փ.; 2-րդ
    նրբ.»), the street's name for a way of its kind when the street has a number («Արեշ 4փ.;
    15փ.») or a semicolon stands before it («Նոր Արեշ փ. 1-62; 1փ. 6-15»: Նոր Արեշ 1 փ.); None
    for another street («Կենտրոնական փողոց, 3-րդ փողոց»: the area names it)."""
    own = _first_type(way, settlement=False)
    if own is None:
        return None
    if own.kind in _LANES and found.kind not in _LANES:
        return street
    if own.kind == found.kind and (numbered or separator == ";"):
        return _base(street) if numbered else street.removesuffix(found.stem).rstrip()
    return None


class _Named(NamedTuple):
    """A street of an item and the text of its houses."""

    street: str
    houses: str
    partial: bool = False
    series: str = ""  # `PlannedPlace.series`
    # A way of the street, apart from `houses`: the streets of one list share their houses text,
    # which is read once, and no number of ours stands beside a name in it (review texts).
    way: str = ""


def _streets_of_its_kind(
    street: str, numbered: bool, after: str, following: _Type, numbers: list[str]
) -> list[_Named]:
    """A street and, after its type word, a list that a plural of the same word closes.

    - Behind a numbered street, a separator or a range of houses first: the list goes on with
      its series («Վարդաշեն 2 փողոց 11-35, 4, 5 փողոցները»: the 2nd street, the 4th and 5th).
    - Behind one, numbers alone («Նոր Արեշ 7 փողոց 1, 3, 5 փողոցներ»): its houses and a slip of
      the pen, or streets of the series: both, partially.
    - Else numbered streets of the name, or houses and a slip («Շերամի փ. 1, 3, 5 փողոցներ»):
      ways of the street, which the resolver looks up as streets first and else keeps on the
      street itself, partially."""
    if numbered and (cut := _SEPARATOR_MARK.search(after, 0, following.start)) is not None:
        houses, base = after[: cut.start()], _base(street)
        if not any(map(str.isdigit, houses)) or _NUMBER_RANGE.search(houses) is not None:
            return [_Named(street, houses), *_streets(base, after[cut.end() :])]
        either = [_Named(street, after[: following.start]), *_streets(base, after)]
        return [named._replace(partial=True) for named in either]
    houses, ways = _split_ways(after[following.end :])
    result = [_Named(street, houses, way=_join(number, following.stem)) for number in numbers]
    for _, way in ways:
        result += _streets(_base(street), way)
    return result


def _streets(prefix: str, text: str) -> list[_Named]:
    """The streets an item names (after its area) and the text of each one's houses; `prefix`
    is the name a street that opens with its number takes («Ավան» for «3-րդ փողոց»)."""
    text = text.strip(" ,;")
    found = _first_type(text, settlement=False)
    if found is None:
        named = _LEADING_NUMBER.match(text)
        cut = _HOUSE_START.search(text, named.end() if named else 0)
        name, houses = (text[: cut.start()], text[cut.start() :]) if cut else (text, "")
        return [_Named(_join("" if named or name else prefix, name), houses)]
    before, after = text[: found.start].strip(" ,"), text[found.end :]
    if found.plural:
        listed = _numbers(before)
        if listed is not None:
            name, numbers = listed
            name = name or prefix
            streets = [_join(name, number, found.stem) for number in numbers]
        else:
            name = before or prefix
            streets = [
                _join(prefix if _starts_with_number(part) else "", part, found.stem)
                for part in _NAMES.split(name)
            ]
        houses, ways = _split_ways(after)
        result = [_Named(street, houses) for street in streets if street != found.stem]
        for _, way in ways:
            if len(result) > MAX_ITEM_STREETS:  # too many already: the item stays unread
                break
            own = _first_type(way, settlement=False)
            if own is not None and own.kind in _LANES and found.kind not in _LANES:
                # A lane after several streets does not say whose it is: possibly each one's.
                owners = streets if len(streets) <= _MAX_LANE_STREETS else [name]
                lanes = [lane for owner in owners for lane in _streets(owner, way)]
                result += [lane._replace(partial=True) for lane in lanes]
            else:
                result += _streets(name, way)
        return result
    street = _join(prefix if _starts_with_number(before) or not before else "", before, found.stem)
    numbered = _ENDS_IN_NUMBER.search(before) is not None
    following = _first_type(after, settlement=False)
    if following is not None and following.plural:
        listed = _numbers(after[: following.start])
        if listed is not None and not listed[0]:
            if following.kind is found.kind:
                return _streets_of_its_kind(street, numbered, after, following, listed[1])
            return _streets(street, after)  # «Սիլիկյան թաղ. 1, 3 փողոցների»
    elif (
        following is not None
        and found.kind is StreetType.BLOCK
        and following.kind not in _LANES | {StreetType.BLOCK}
    ):
        listed = _numbers(after[: following.start], plural=False)
        if listed is not None and not listed[0] and len(listed[1]) == 1:
            return _streets(street, after)  # «Նորագավիթ թաղ. 9 փողոց 5, 2-րդ նրբ. 3»: its lane
    houses, ways = _split_ways(after)
    result = [_Named(street, houses)]
    for separator, way in ways:
        base = _way_base(street, found, numbered, separator, way)
        if base and base != street and not numbered:
            # «Նոր Արեշ փ. 1-62; 1փ. 6-15»: the first one's number is left out, or the street
            # only shares its name with numbered ones.
            result[0] = _Named(street, houses, partial=True, series=base)
        result += _streets(prefix if base is None else base, way)
    return result


def _read_houses(text: str) -> tuple[Houses, bool, str]:
    """The houses of `text`; whether they are only some of the street's; and text to review.
    A kind of house without numbers («սեփական տներ») is the street's houses of that kind (a way
    before it stays). Text `parse_houses` cannot read at all names a part of the street in an
    announcement: the whole street, partially, rather than no target (D-054); with a number in
    it («53 շենքի 2-րդ փակ. 6-8») it is also kept for review, as D-048 wants. A remark whose
    bracket never closes goes, as a closed one does (`_List.place`): without houses, partially."""
    text = _NUMBER_WORD.sub("", text)
    whole, text = text, _OPEN_REMARK.sub("", text)
    remark = text != whole
    text = text.strip(" ,;:։")
    houses = parse_houses(text)
    if houses.ranges or not houses.unread:
        return houses, remark and not houses.ranges, ""
    again = parse_houses(_HOUSE_KIND.sub(" ", text))
    if not again.ranges and not again.unread:
        return again, True, ""
    return Houses(), True, text[:LINE_LENGTH] if any(c.isdigit() for c in text) else ""


def _segments(item: str) -> list[str]:
    """An item cut where ENA left a comma out: at a name after a number («Աղայան փ. 9 շենք
    Այգեստան 2, 9 փողոցների»); a number that opens a segment is its name's («26 Կոմիսարների»).
    One pass."""
    segments: list[str] = []
    start = 0
    skip = found.end() if (found := _LEADING_NUMBER.match(item)) else 0
    number = False
    for token in _SEGMENT_TOKEN.finditer(item):
        if token[1] is not None:
            number = number or token.start() >= skip
        elif number:
            segments.append(item[start : token.start()])
            start, number = token.start(), False
            skip = found.end() if (found := _LEADING_NUMBER.match(item, start)) else start
    segments.append(item[start:])
    return segments


# --- The items of a list ----------------------------------------------------------------------
class _Aside:
    """Quoted names and bracketed remarks, each set aside as one private-use stand-in so that
    the commas and numbers inside stay out of the reading."""

    def __init__(self) -> None:
        self.pieces: dict[str, str] = {}
        self.next = {
            _QUOTE_STAND_INS: _QUOTE_STAND_INS[0],
            _BRACKET_STAND_INS: _BRACKET_STAND_INS[0],
        }

    def _stand_in(self, found: re.Match[str], kind: tuple[int, int]) -> str:
        if self.next[kind] > kind[1]:
            return found[0]  # thousands of them: the rest stays as written
        char = chr(self.next[kind])
        self.next[kind] += 1
        self.pieces[char] = found[0]
        return char

    def set_aside(self, text: str) -> str:
        text = _BRACKETED.sub(lambda found: self._stand_in(found, _BRACKET_STAND_INS), text)
        return _QUOTED.sub(lambda found: self._stand_in(found, _QUOTE_STAND_INS), text)

    def piece(self, char: str) -> str:
        return self.pieces[char]

    def bracket(self, char: str) -> bool:
        return ord(char) >= _BRACKET_STAND_INS[0]

    def text(self, text: str) -> str:
        """`text` as written."""
        return _PRIVATE.sub(lambda found: self.piece(found[0]), text)

    def name(self, text: str) -> str:
        """`text` for a name: quotes taken off, bracketed remarks left out."""

        def name(found: re.Match[str]) -> str:
            piece = self.piece(found[0])
            return "" if piece.startswith("(") else f" {piece.strip('«»“”„"‘’<>՛')} "

        return " ".join(_PRIVATE.sub(name, text).split())

    def houses(self, text: str) -> str:
        """`text` for `parse_houses`: quotes kept (it sets them aside itself), remarks out."""
        return _PRIVATE.sub(lambda f: "" if self.bracket(f[0]) else self.piece(f[0]), text)


def _houses_only(text: str, aside: _Aside) -> bool:
    """Whether `text` holds nothing but houses: numbers, their letters, words for a house or a
    part of one, bracketed remarks («, 47/1, 49 շենքերը», «, 2-րդ մուտք»)."""
    for token in _TOKEN.finditer(text):
        number, mark, conjunction, word, other = token.groups()
        if number is not None or mark is not None or conjunction is not None:
            continue
        if word is not None:
            if len(word.rstrip(".")) > 1 and not (
                _HOUSE_KIND.fullmatch(word) or _HOUSE_PART.fullmatch(word)
            ):
                return False
        elif not (other in _HOUSE_MARKS or (_PRIVATE.fullmatch(other) and aside.bracket(other))):
            return False
    return True


def _way_head(text: str) -> _Type | None:
    """The type word of «<numbers> <type word>» at the start of `text` («15փ. 1-34», «12-րդ
    փողոցների»), if a street's."""
    seen_number = False
    for token in _TOKEN.finditer(text):
        number, mark, conjunction, word, _ = token.groups()
        if number is not None:
            seen_number = True
            continue
        if mark == "," or conjunction is not None:
            continue
        if word is None or not seen_number:
            return None
        found = _type_of(word)
        if found is None or found[1]:
            return None
        return _Type(token.start(), token.end(), *found)
    return None


class _Head(NamedTuple):
    """The street an item's pieces go on: its type, and whether a number stands before it."""

    kind: StreetType | None
    numbered: bool


def _head(text: str) -> _Head:
    found = _first_type(text, settlement=False)
    if found is None:
        return _Head(None, False)
    return _Head(found.kind, _ENDS_IN_NUMBER.search(text[: found.start].rstrip()) is not None)


def _pieces(text: str, aside: _Aside) -> list[str]:
    """The items of a list: commas and semicolons end one, unless what follows holds houses or a
    way of the street before («; 15փ. 1-34», «, 4 փողոց 14-46» after «2 փողոց», a lane after a
    street, «, 2 փողոցները»); «թիվ 2, 3» goes on its street when it holds houses only."""
    parts = _SEPARATORS.split(text)
    pieces = [parts[0], *(a + b for a, b in zip(parts[1::2], parts[2::2], strict=False))]
    items: list[list[str]] = []
    head = _Head(None, False)
    i = 0
    while i < len(pieces):
        piece = pieces[i]
        bare = piece.lstrip(" ,;")
        if len(piece) > LINE_LENGTH:  # unread whole by `_List.read`: not read word by word here
            items.append([piece])
            head = _Head(None, False)
            i += 1
            continue
        if _NUMBER_WORD.match(bare):  # «թիվ 2, 3, 6» or «թիվ 242, 251 մսուր…»
            end = i + 1
            while end < len(pieces) and pieces[end].lstrip(" ,;")[:1].isdigit():
                end += 1
            run = "".join(pieces[i:end])
            numbers = _NUMBER_WORD.sub("", run, count=1)
            houses = not _INSTITUTION.search(run) and _houses_only(_houses_part(numbers), aside)
            if items and houses:
                items[-1].append(numbers)
            else:
                items.append([run])
                head = _head(run)
            i = end
            continue
        i += 1
        if items and _joins_houses(bare, aside):
            items[-1].append(piece)
            continue
        if items and bare[:1].isdigit() and (way := _way_head(bare)) is not None:
            separator = piece.lstrip()[:1]
            joins = (
                way.plural
                or separator == ";"
                or (way.kind in _LANES and head.kind not in _LANES)
                or (way.kind == head.kind and head.numbered)
            )
            if joins:
                items[-1].append(piece)
                head = _Head(way.kind, True)
                continue
        items.append([piece])
        head = _head(bare)
    return ["".join(item) for item in items]


def _houses_part(text: str) -> str:
    """What of a piece may hold houses: the text before «և» and a name, before a note on
    subscribers or people, before the next way of the street, without «մասնակի» («, 54/1
    շենքերը և Կոմիտասի 1-ին նրբ. 6-24», «, 5 շենքեր և 1-ին փակուղի 1-7»)."""
    end = len(text)
    for pattern in (_AND_PART, _SUBSCRIBERS, _PEOPLE):
        if (found := pattern.search(text, 0, end)) is not None:
            end = found.start()
    return _WHOLE.sub(" ", _PARTIAL.sub(" ", _split_ways(text[:end])[0]))


def _joins_houses(text: str, aside: _Aside) -> bool:
    """Whether a piece holds houses of the item before it: nothing but houses, or a number and
    words that name nothing else («, 54-56Ա շեքներ», ENA's misspelt «շենքեր»). A name, a type
    word, a place noun or an institution opens an item («, 26 Կոմիսարների», «, 152 տնակային
    ավան», «, 2-րդ ամառանոցային թաղամաս»)."""
    part = _houses_part(text)
    if _houses_only(part, aside):
        return True
    return (
        part[:1].isdigit()
        and _NAMES_SOMETHING.search(part) is None
        and _INSTITUTION.search(part) is None
        and next(_types(part), None) is None
    )


def _and_parts(text: str) -> list[str]:
    """`text` split at «և» (`_AND_PART`), but for one name of two people or places: «Գրիգոր և
    Սարգիս Գուրզադյանների փողոց», «Հին և Նոր Նորքերի անցում» (one word before «և», a plural
    genitive before a singular type word after it)."""
    spans: list[tuple[int, int]] = []  # of `text` itself: a joined name keeps its own «եւ»
    start = 0
    for found in (*_AND_PART.finditer(text), None):
        end = len(text) if found is None else found.start()
        if spans and _one_word(text[slice(*spans[-1])]) and _shared_name(text[start:end]):
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
        if found is not None:
            start = found.end()
    return [text[s:e] for s, e in spans]


def _one_word(text: str) -> bool:
    words = text.split()
    return len(words) == 1 and _WORD.fullmatch(words[0]) is not None and _type_of(words[0]) is None


def _shared_name(text: str) -> bool:
    found = _first_type(text, settlement=False)
    if found is None or found.plural:
        return False
    before = text[: found.start].split()
    return bool(before) and before[-1].endswith(_PLURAL_GENITIVE)


def people_mask(people: Iterable[str]) -> Callable[[str], str]:
    """What storage puts each text of a slot through (D-052, D-055): the slot's notes naming
    people (`PlannedSlot.people`, the longest first) become `PEOPLE`, and so does every piece
    between commas and «և» that holds a marker of people (a sole trader, an owner, a family …)
    or `PEOPLE`, with the pieces of names or quotes only beside it («Ա. Օրինակյանի, Բ.
    Օրինակյանի ընտանիքներ»), and every quoted name with an initial («“Ա. Օրինակյան” խանութ»):
    the parser cannot find every name in text it could not read. A safety net, not a guarantee
    (D-052: finding every name is guesswork); linear in the text. Prepared once per slot; each
    distinct text is masked once. Notes are looked up by their first word, at most
    `_MAX_MASKED_NOTES` of them (more is no announcement: the pieces still catch markers)."""
    notes: dict[str, list[str]] = {}
    for note in sorted({n.strip() for n in people if n.strip()}, key=len, reverse=True)[
        :_MAX_MASKED_NOTES
    ]:
        notes.setdefault(_MASK_WORDS.split(note, maxsplit=1)[0] or note, []).append(note)
    done: dict[str, str] = {}

    def mask(text: str) -> str:
        if (masked := done.get(text)) is not None:
            return masked
        masked = text
        words = set(_MASK_WORDS.split(text))
        for note in sorted(
            {n for word in words for n in notes.get(word, ())}, key=len, reverse=True
        ):
            masked = _replace_note(masked, note)
        masked = _QUOTE_SPAN.sub(
            lambda found: PEOPLE if _INITIAL_NAME.search(found[0]) else found[0], masked
        )
        masked = _BRACKET_SPAN.sub(
            lambda found: PEOPLE if _PEOPLE.search(found[0]) else found[0], masked
        )
        pieces = _PEOPLE_PIECES.split(masked)  # pieces at even places, separators between
        hit = [i % 2 == 0 and _PEOPLE.search(p) is not None for i, p in enumerate(pieces)]
        for i in range(0, len(pieces), 2):
            if not hit[i] and PEOPLE in pieces[i]:
                pieces[i] = _swallow_names(pieces[i])  # «Ա.Օրինակյանի […]»
        for i in [i for i in range(0, len(pieces), 2) if hit[i] or PEOPLE in pieces[i]]:
            j = i - 2  # names before a note on people are theirs («Ա.-ի և Բ.-ի ընտանիքներ»)
            while j >= 0 and not hit[j]:
                if not _names_only(pieces[j]):
                    pieces[j] = _swallow_names(f"{pieces[j]} {PEOPLE}").removesuffix(f" {PEOPLE}")
                    break
                hit[j] = True
                j -= 2
            j = i + 2
            while j < len(pieces) and not hit[j] and _names_only(pieces[j]):
                hit[j] = True
                j += 2
        masked = done[text] = "".join(
            _masked(piece) if is_hit else piece for piece, is_hit in zip(pieces, hit, strict=True)
        )
        return masked

    return mask


def _replace_note(text: str, note: str) -> str:
    """`text` with each `note` as `PEOPLE`, where a line break of `text` may stand for a space of
    the note (the parser joins a slot's lines: a note may span two paragraphs of the page)."""
    if "\n" not in text:
        return text.replace(note, PEOPLE)
    flat = text.replace("\n", " ")  # the same length: positions hold
    pieces: list[str] = []
    last = 0
    while (found := flat.find(note, last)) >= 0:
        pieces += (text[last:found], PEOPLE)
        last = found + len(note)
    return "".join((*pieces, text[last:]))


def _name_word(word: str) -> bool:
    word = word.strip("«»“”\"'(),")
    return bool(word) and (_NAME_WORD.fullmatch(word) is not None or word == PEOPLE)


def _names_only(piece: str) -> bool:
    """Whether a piece holds only words of people's names and quotes («Բ. Օրինակյան)»)."""
    words = piece.split()
    return bool(words) and all(map(_name_word, words))


def _swallow_names(piece: str) -> str:
    """`piece` without the words of a name right before each `PEOPLE` in it."""
    kept: list[str] = []
    for word in piece.split(" "):
        if PEOPLE in word:
            while kept and kept[-1] and _name_word(kept[-1]) and PEOPLE not in kept[-1]:
                kept.pop()
        kept.append(word)
    return " ".join(kept)


def _masked(piece: str) -> str:
    """`PEOPLE` in the place of `piece`, the spaces around it kept."""
    stripped = piece.strip()
    if not stripped:
        return piece
    start = piece.index(stripped)
    return f"{piece[:start]}{PEOPLE}{piece[start + len(stripped) :]}"


def _strip_and(text: str) -> str:
    """`text` without the «և», «ինչպես նաև» or comma it ends with."""
    text = text.rstrip()
    while text:
        ending = next((e for e in _AND_SUFFIXES if text.endswith(e)), None)
        if ending is None:
            break
        text = text[: -len(ending)].rstrip()
    return text


def _people_start(text: str, marker: re.Match[str]) -> int:
    """Where a note on people opens: at its marker, at the quoted names right before it
    («“Ա. …” բաժանորդը», «“Ա. …”, “Բ. …” ԱՁ»), or at the name right before it («Ա.
    Օրինակյանի ընտանիք», «Արամ Օրինակյանի ընտանիք»: capitalised words and initials)."""
    start = marker.start()
    position = start
    while position > 0 and (text[position - 1] in " ,և" or _PRIVATE.match(text[position - 1])):
        position -= 1
    if _QUOTE_STAND_IN.search(text, position, start) is not None:
        return position
    head = text[:start].rstrip(" ")
    cut = len(head)
    for word in reversed(head.split(" ")):  # one pass: a regex anchored at the end is quadratic
        if _NAME_WORD.fullmatch(word) is None:
            break
        cut -= len(word) + 1
    return cut + 1 if cut + 1 < len(head) else start


@dataclass(slots=True)
class _Bare:
    """A name without a type word, waiting for a plural one («Ծերենցի, Միքայելյան, Ջիվանի
    փողոցներ»)."""

    area: tuple[str, ...]
    name: str
    partial: bool
    text: str
    inner: bool  # its area is a settlement named in its own item («Դիլիջան քաղաքի Ներքին Գոշ»)

    def has_blocks(self, numbers: list[str]) -> bool:
        """Whether blocks of these numbers are this name's (`_NUMBERED_BLOCKS`), and it is no place
        of its own («Դավիթաշեն մասնակի»)."""
        if self.partial or len(self.name) > _BLOCK_NAME_LENGTH:
            return False
        highest = _NUMBERED_BLOCKS.get(street_key(self.name).key, 0)
        read = [found for number in numbers if (found := _NUMBER.fullmatch(number)) is not None]
        return len(read) == len(numbers) and all(int(found[1]) <= highest for found in read)


@dataclass(slots=True)
class _List:
    """The reading of one slot's list."""

    region: Region
    budget: int  # places the page may still hold
    aside: _Aside = field(default_factory=_Aside)
    area: tuple[str, ...] = ()
    prefix: str = ""  # the area as the name of its numbered streets
    rank: int = 0  # the area's `_rank`
    source: tuple[str, ...] = ()  # what `set_area` was last given
    places: list[PlannedPlace] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    people: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    bare: list[_Bare] = field(default_factory=list)
    houses: dict[str, tuple[Houses, bool, str]] = field(default_factory=dict)
    excepting: bool = False  # inside «բացառությամբ …»: the exceptions are notes
    naming: bool = False  # after people and a quoted name: more quoted names are people too
    cut_people: bool = False  # a note on people was cut from the piece being read
    written: str = ""  # the item being read, as written

    def set_area(self, area: tuple[str, ...]) -> None:
        """The area the next items lie in, names restored; Yerevan itself is no area there. What
        the items need of it (the name of its numbered streets, its rank) is read once."""
        if area == self.source:
            return
        self.source = area
        area = tuple(name for part in area if (name := self.aside.name(part)))
        if self.region.kind is not RegionKind.MARZ:
            area = tuple(part for part in area if not _CITY.fullmatch(part.strip(_EDGE_MARKS)))
        self.area = area
        self.prefix = _name_of(area[-1]) if area else ""
        self.rank = _rank(area[-1]) if area else 0

    def note(self, text: str, *, people: bool = False) -> None:
        if text := self.aside.text(text).strip(" ,;:։"):
            (self.people if people else self.notes).append(text)

    def read_houses(self, text: str) -> tuple[Houses, bool, str]:
        if (found := self.houses.get(text)) is None:
            found = self.houses[text] = _read_houses(text)
        return found

    def place(
        self,
        area: tuple[str, ...],
        street: str,
        houses: str,
        partial: bool,
        text: str,
        series: str = "",
        way: str = "",
    ) -> None:
        if len(self.places) >= self.budget:
            raise ParseError("the planned announcement names too many places")
        read, kind_only, review = self.read_houses(self.aside.houses(houses))
        remark = any(self.aside.bracket(found[0]) for found in _PRIVATE.finditer(houses))
        partial = partial or kind_only or (remark and not read.ranges)  # «(13-15 բն.)»: flats
        if way:
            read = read._replace(way=_join(way, read.way))
        name, series = self.aside.name(street), self.aside.name(series)
        self.places.append(PlannedPlace(area, name, read, partial, text, review, series))

    def flush(self) -> None:
        """Names that no plural type word followed: places without a type or houses, which
        may mean the whole of anything («Ավան», «Ձորաղբյուրի»), so partially."""
        for bare in self.bare:
            self.place(bare.area, bare.name, "", True, bare.text)
        self.bare.clear()

    def wait(self, bare: _Bare) -> None:
        if len(self.bare) >= _MAX_WAITING:
            self.flush()
        self.bare.append(bare)

    def read(self, text: str) -> None:
        """One list item (commas inside quotes and brackets already set aside)."""
        written = self.written = self.aside.text(text)
        if len(written) > LINE_LENGTH:
            self.flush()
            self.unread.append(written[:LINE_LENGTH])
            return
        first, waiting = len(self.places), len(self.bare)
        partial = nearby = False
        for part in _and_parts(text):
            part_partial, part_nearby = self.part(part)
            partial, nearby = part_partial, nearby or part_nearby
        # What the item's end says of its houses («սեփական տներ», «մասնակի») holds for all of
        # it: «Բաղյան 1-ին նրբանցքների և Բաղյան փողոցի առանձնատներ մասնակի».
        end = self.places[-1] if len(self.places) > first else None
        kind = end is not None and end.partial and not end.houses.ranges
        if nearby and end is None and not self.bare[waiting:] and self.area:
            self.area_place(self.area)  # «…» ծննդատուն և հարակից տարածքների առանձնատներ
        elif partial or nearby or kind:
            for i in range(first, len(self.places)):
                if not self.places[i].houses.ranges:
                    self.places[i] = self.places[i]._replace(partial=True)
            for bare in self.bare[waiting:]:
                bare.partial = True

    def area_place(self, area: tuple[str, ...], houses: str = "", partial: bool = True) -> None:
        """The area itself, partially, or its `houses`: a settlement, or a block of Yerevan («Նոր
        Նորք 3-րդ զանգված»)."""
        if self.rank if area == self.area else _rank(area[-1]):
            self.place(area, "", houses, partial, self.written)
        else:
            self.place(area[:-1], area[-1], houses, partial, self.written)

    def part(self, text: str) -> tuple[bool, bool]:
        """A piece of an item between «և»s: people and subscribers out, then the place; whether
        it is partial, and whether a note on what lies nearby names houses. A place left after a
        note on people without houses is partial: the note names one home («Գյուրջյան փողոց
        Արամ Օրինակյանի ընտանիք» is not the whole street)."""
        first = len(self.places)
        self.cut_people = False
        found = self._part(text)
        if self.cut_people:
            for i in range(first, len(self.places)):
                if not self.places[i].houses.ranges:
                    self.places[i] = self.places[i]._replace(partial=True)
        return found

    def _part(self, text: str) -> tuple[bool, bool]:
        """`part()`: what follows a note on subscribers is read on («… բաժանորդներ Պռոշյան փ.
        20/23»), in a loop."""
        partial = nearby = False
        while True:
            if self.naming and _PRIVATE.sub("", text).strip(" ,և") == "":  # «…», «Բ. …»
                self.note(text, people=True)
                return partial, nearby
            self.naming = False
            whole = text
            if (marker := _PEOPLE.search(text)) is not None:  # also among exceptions
                start = _people_start(text, marker)
                before = text[:start]
                if not any(c.isdigit() for c in before) and next(_types(before), None) is None:
                    start = 0  # «Օրինակյանների ընտանիք»: the name before the marker is theirs
                self.note(text[start:], people=True)
                self.naming = _QUOTE_STAND_IN.search(text[-2:]) is not None
                self.cut_people = True
                self.take_names()
                text = _strip_and(text[:start])
            if self.excepting:
                self.note(text)
                self.excepting = ")" not in whole and not any(t.plural for t in _types(whole))
                return partial, nearby
            subscribers = _SUBSCRIBERS.search(text)
            if subscribers is None:
                return (self.main(text) if text.strip(" ,;:։") else partial), nearby
            word = _SUBSCRIBER_WORD.search(
                text, subscribers.start(), subscribers.start() + _SUBSCRIBER_REACH
            )
            end = len(text) if word is None else word.end()
            note = text[subscribers.start() : end]
            nearby = nearby or _HOUSE_KIND.search(note) is not None
            self.note(note)
            before = _strip_and(text[: subscribers.start()])
            partial = self.main(before) if before.strip(" ,;:։") else False
            text = text[end:]
            if not text.strip(" ,;:։"):
                return partial, nearby

    def take_names(self) -> None:
        """The initialled names waiting before a note on people are theirs («Ա. …ի, Բ. …ի
        ընտանիքներ»), also at the end of a place's name, a comma left out («Դավիթաշեն Ա. …ի, Բ.
        …ի ընտանիքներ»): the place stays, partially."""
        while self.bare and (name := _INITIALED.search(self.bare[-1].name)) is not None:
            bare = self.bare[-1]
            self.note(name[0], people=True)
            bare.name, bare.partial = bare.name[: name.start()].strip(" ,"), True
            if not bare.name:
                self.bare.pop()

    def main(self, text: str, partial: bool = False) -> bool:
        """The place a piece names, or its note; whether it is partial. A street and its house
        before an Armenian comma are a place, and what follows is read on («Կորի փողոց 47», then
        «“Յուքոմ” ՓԲԸ»), in a loop. What stands around ENA's feeders is read piece by piece (one
        call deep: the pieces hold no feeder)."""
        partial = partial or _PARTIAL.search(text) is not None
        text = _WHOLE.sub(" ", _PARTIAL.sub(" ", text))
        while (mark := _AREA_MARK.search(text)) is not None:
            first = text[: mark.start()].strip(" ,")
            if not (_ENDS_IN_NUMBER.search(first) and _first_type(first, settlement=False)):
                break
            self.settle(first, partial)
            text = text[mark.end() :]
        if not text.strip(" ,;:։"):
            return partial
        if (exception := _EXCEPT.search(text)) is not None:  # «Արթիկ քաղաք», then «բացառությամբ …»
            before = text[: exception.start()]
            if _AREA_MARK.sub("", before).strip(" ,"):
                self.main(before)
            if self.area:
                self.area_place(self.area)
            self.note(text[exception.start() :])
            self.excepting = ")" not in text and not any(
                t.plural for t in _types(text[exception.end() :])
            )
            return True
        if _FEEDER.search(text) is not None:  # «ՆՈՒՇ բջ 6 Նոր Խարբերդ»: a feeder, then a place
            for piece in self.around_feeders(text):
                self.main(piece, partial)
            return partial
        *areas, item = _AREA_MARK.split(text)
        if areas:
            areas = [area.strip(" ,") for area in areas if area.strip(" ,")]
            if len(areas) > _MAX_AREAS:
                self.flush()
                self.unread.append(self.written)
                return partial
            if areas:
                self.flush()
                self.set_area(tuple(areas))
        item = item.strip(" ,;:։")
        if not item:
            return partial
        has_type = _first_type(item, settlement=False) is not None
        if _INSTITUTION.search(item) and not has_type:
            self.flush()
            self.note(item)
            return partial
        if _PRIVATE.search(item) and not self.quoted_place(item):
            self.flush()
            if (quote := _QUOTE_STAND_IN.search(item)) is not None:
                head = item[: quote.start()].strip(" ,")
                if _ENDS_IN_NUMBER.search(head) and _first_type(head, settlement=False):
                    self.settle(head, partial)  # «Կորի փողոց 12 «…» ՓԲԸ»: a comma left out
                    self.note(item[quote.start() :])
                    return partial
            self.note(item)
            return partial
        if _LOWER_START.match(item) and not has_type and _first_type(item, settlement=True) is None:
            self.flush()  # «ավտոսերվիս», «ամառանոցներ»
            if self.area and _RESIDENTIAL.search(item):
                self.area_place(self.area)
            self.note(item)
            return partial
        self.settle(item, partial)
        return partial

    def around_feeders(self, text: str) -> list[str]:
        """What `text` holds besides ENA's feeders, which are notes: a piece each, but numbers
        after a feeder go on the piece before it («Կորի փ. ՆՈՒՇ բջ 14, 5, 7 շենքեր»)."""
        self.flush()
        for feeder in _FEEDER.finditer(text):
            self.note(feeder[0])
        pieces: list[str] = []
        for piece in _FEEDER.split(text):
            numbers = piece.lstrip(" ,;")
            if pieces and _starts_with_number(numbers):
                pieces[-1] += f", {numbers}"  # the comma: «բջ.» and «5» would be a new feeder
            else:
                pieces.append(piece)
        return [piece for piece in pieces if piece.strip(" ,;:։")]

    def quoted_place(self, item: str) -> bool:
        """Whether quoted names are places: a street's type word right after the last one
        («“Նոյ” թաղամասը», «“Սումգայիթի” և “Բաքվի” թաղամասերը»)."""
        quotes = list(_QUOTE_STAND_IN.finditer(item))
        if not quotes:
            return True
        end = quotes[-1].end()
        following = _WORD.match(item, end + (item[end : end + 1] == " "))
        found = None if following is None else _type_of(following[0])
        return found is not None and not found[1]

    def settle(self, item: str, partial: bool, outer: tuple[str, ...] | None = None) -> None:
        """An item that may open with a settlement: «Նորամարգ գյուղը» is one, «Արտաշատ քաղաքի
        Խանջյան փ. 17» a street in one. A settlement lies in the area before it only when that
        is a larger unit («Աշոցքի տարածաշրջան», «Ճամբարակ համայնք»); `outer`: the settlements
        named before it in the same item («Աշոցքի տարածաշրջանի Կրասար գյուղի»), at most
        `_MAX_NESTING` (each level reads the rest of the item again)."""
        found = _first_type(item, settlement=True)
        name = item[: found.start].strip(" ,") if found is not None else ""
        if found is None or not name or len(outer or ()) >= _MAX_NESTING:
            self.street(item, partial, inner=outer is not None)
            return
        if outer is None:
            rank = _RANK.get(normalize_name(found.stem), 1)
            outer = self.area if self.area and self.rank > rank else ()
        rest = item[found.end :].strip(" ,")
        if found.plural:
            self.flush_into(outer, found)
            for each in _NAMES.split(name):
                if each := self.aside.name(each):
                    self.place((*outer, _join(each, found.stem)), "", rest, partial, self.written)
            self.set_area(outer)
            return
        self.flush()
        self.set_area((*outer, _join(name, found.stem)))
        if _HOUSE_KIND.sub("", rest).strip(" ,"):
            self.settle(rest, partial, self.area)
        else:  # the settlement, or its houses of a kind («Նոր Խարբերդ գյուղի սեփական տներ»)
            self.place(self.area, "", rest, partial, self.written)

    def flush_into(self, outer: tuple[str, ...], plural: _Type) -> None:
        """The names waiting for a type word take a plural settlement word («Կապուտան, Կամարիս
        գյուղեր»); one named inside a settlement of its own item keeps it («Դիլիջան քաղաքի
        Ներքին Գոշ և Հովք գյուղեր»)."""
        for bare in self.bare:
            area = (*(bare.area if bare.inner else outer), _join(bare.name, plural.stem))
            self.place(area, "", "", bare.partial, bare.text)
        self.bare.clear()

    def street(self, item: str, partial: bool, *, inner: bool = False) -> None:
        item = _GLUED.sub(" ", _NUMBER_WORD.sub("", item))  # «Նորքի թիվ 122-152», «4փ.»
        area = self.area
        found = _first_type(item, settlement=False)
        if found is not None and found.kind is StreetType.BLOCK and not found.plural:
            inside = _first_type(item[found.end :], settlement=False)
            between = item[found.end : found.end + inside.start] if inside else ""
            if (
                inside is not None
                and not inside.plural
                and inside.kind is not StreetType.BLOCK
                and _WORD.search(between)
                and not any(char.isdigit() for char in between)
            ):  # «Անի թաղամաս Մ. Ավետիսյան փ. 3»: a street in a block
                area = (*area, self.aside.name(item[: found.end]))
                item = item[found.end :]
                found = _first_type(item, settlement=False)
        if area and (building := _ORDINAL_HOUSES.match(item)) is not None:
            after = _NAME_START.search(item, building.end())
            if found is None or (after is not None and after.start() < found.start):
                # «2-րդ շենք» in «Նոր Նորք 7-րդ զանգ.»: the block's building; a name after it is
                # an item of its own, a comma left out.
                self.flush()
                end = len(item) if after is None else after.start()
                self.area_place(area, item[:end], partial)
                self.streets(area, [], _segments(item[end:]) if item[end:] else [], partial)
                return
        named = _LEADING_NUMBER.match(item)
        if found is None and _HOUSE_START.search(item, named.end() if named else 0) is None:
            if not _LOWER_START.match(item):
                self.wait(_Bare(area, item, partial, self.written, inner))
                return
            self.flush()  # «ավտոսերվիս»; «Ախուրյան գյուղի կենտրոնական տարածք»: the village, partly
            if area and (inner or _RESIDENTIAL.search(item)):
                self.area_place(area)
            self.note(item)
            return
        prefix = self.prefix
        listed = None if found is None else _numbers(item[: found.start], plural=found.plural)
        if (
            found is not None
            and found.kind is StreetType.BLOCK
            and listed is not None
            and not listed[0]
            and not area
            and self.bare
            and self.bare[-1].has_blocks(listed[1])
        ):  # «Դավիթաշեն, 2-րդ թաղամաս, 13»: a comma for the area's mark
            prefix = self.bare.pop().name
        if found is not None and found.plural and listed is None:
            houses = item[found.end :]  # «Մ.Ավետիսյան, Ուլնեցի փողոցների սեփական տները»
            for bare in self.bare:
                street = _join(bare.name, found.stem)
                self.place(bare.area, street, houses, partial or bare.partial, bare.text)
            self.bare.clear()
        self.flush()
        first, *more = _segments(item)  # one per comma ENA left out
        self.streets(area, _streets(prefix, first), more, partial, prefix)

    def streets(
        self,
        area: tuple[str, ...],
        streets: list[_Named],
        more: list[str],
        partial: bool,
        prefix: str = "",
    ) -> None:
        """The places of an item: `streets`, and those of its further segments."""
        prefix = prefix or self.prefix
        for segment in more:
            if len(streets) > MAX_ITEM_STREETS:
                break
            if next(_types(segment), None) is None:  # «12 Սուրբ Աննա եկեղեցի»: a name, no place
                self.note(segment)
                continue
            streets += _streets(prefix, segment)
        if len(streets) > MAX_ITEM_STREETS:
            # Up to its type word: what follows may name people, and only the next items say so.
            kind = _first_type(self.written, settlement=False)
            self.unread.append(self.written if kind is None else self.written[: kind.end])
            return
        for street, houses, part, series, way in streets:
            self.place(area, street, houses, partial or part, self.written, series, way)


def _read_list(text: str, region: Region, budget: int) -> _List:
    reading = _List(region, budget)
    for item in _pieces(reading.aside.set_aside(text), reading.aside):
        reading.read(item)
    reading.flush()
    return reading


# --- The announcement -------------------------------------------------------------------------
@dataclass(slots=True)
class _Slot:
    region: Region
    spans: list[Span]
    lines: list[str]
    heading: str = ""
    text: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class _Day:
    day: date
    preliminary: bool
    lead: str
    slots: list[PlannedSlot] = field(default_factory=list)


class _Reader:
    """The lines' grammar (see the module docstring)."""

    def __init__(self, today: date) -> None:
        self.today = today
        self.days: list[PlannedDay] = []
        self.unread: list[str] = []
        self.unread_days: list[date | None] = []  # of the unread lines holding a time
        self.places = 0
        self.rows = 0  # of targets, over the spans
        self.outages = 0
        self.preliminary = False
        self.footer = False
        self.day: _Day | None = None
        self.region: Region | None = None
        self.heading = ""  # the line of `region`
        self.slot: _Slot | None = None
        self.more_times = False

    def skip(self, line: str) -> None:
        self.unread.append(line[:LINE_LENGTH])
        if _ONE_RANGE.search(line) is not None:
            self.unread_days.append(None if self.day is None else self.day.day)

    def close_slot(self) -> None:
        slot, self.slot = self.slot, None
        self.more_times = False
        if slot is None or self.day is None:
            return
        if not "".join(slot.text).strip(" ,;:։"):
            self.unread += (line[:LINE_LENGTH] for line in slot.lines)  # a time and no list
            self.unread_days.append(self.day.day)
            return
        self.outages += len(slot.spans)
        if self.outages > MAX_OUTAGES:
            raise ParseError("the planned announcement has too many time slots")
        reading = _read_list("".join(slot.text), slot.region, MAX_PLACES - self.places)
        self.places += len(reading.places)
        rows = sum(max(1, len(place.houses.ranges)) for place in reading.places)
        self.rows += len(slot.spans) * rows
        if self.rows > MAX_ROWS:
            raise ParseError("the planned announcement names too many houses")
        self.day.slots.append(
            PlannedSlot(slot.region, tuple(slot.spans), tuple(reading.places),
                        (*slot.notes, *reading.notes), tuple(reading.people),
                        tuple(reading.unread), "\n".join(slot.lines), slot.heading)
        )  # fmt: skip

    def close_day(self) -> None:
        self.close_slot()
        if self.day is not None:
            day = self.day
            self.days.append(PlannedDay(day.day, day.preliminary, day.lead, tuple(day.slots)))
        self.day = None
        self.region = None
        self.heading = ""

    def open_slot(self, line: str, times: re.Match[str], region: Region | None) -> None:
        spans = None if self.day is None else _spans(times[0], self.day.day)
        if spans is None or region is None:
            self.close_slot()
            self.skip(line)
            return
        if self.more_times and self.slot is not None and not self.slot.text:
            if len(self.slot.spans) + len(spans) > MAX_SPANS:
                self.close_slot()  # its times and no list: unread
                self.skip(line)
                return
            self.slot.spans += spans
            self.slot.lines.append(line)
        else:
            self.close_slot()
            self.slot = _Slot(region, spans, [line], self.heading if region is self.region else "")
        self.more_times = False
        if rest := line[times.end() :].strip():
            self.slot.text.append(rest)

    def add(self, line: str) -> None:
        """A line of the open slot's list: a comma before it when the line before ends in a
        house and this one opens a name (the paragraph took the comma's place)."""
        if self.slot is None:
            return
        last = self.slot.text[-1] if self.slot.text else ""
        joint = ", " if _ENDS_IN_NUMBER.search(last) and _OPENS_A_NAME.match(line) else " "
        self.slot.text.append(joint + line if last else line)
        self.slot.lines.append(line)

    def default_region(self) -> Region | None:
        if self.region is not None:
            return self.region
        if self.day is not None and _YEREVAN in self.day.lead:
            return Region(RegionKind.CITY, _YEREVAN)
        return None

    def read(self, line: str) -> None:
        if _SEPARATOR.fullmatch(line):
            self.close_day()
            self.footer = False
            return
        if _FOOTER.search(line):
            self.close_day()
            self.footer = True
            return
        day = _DAY.search(line)
        if day is None and _PRELIMINARY.search(line):
            self.close_day()
            self.footer = False
            self.preliminary = True
            return
        lead = _CUT_OFF.search(line) and (day is not None or _INFORMS in line)
        if lead or (day is not None and _DAY.fullmatch(line.strip(_EDGE_MARKS))):
            when = None if day is None else _day(day, self.today)
            self.close_day()
            self.footer = False
            if _INFORMS in line:
                self.preliminary = False
            if when is None:  # a lead whose day cannot be read
                self.skip(line)
                return
            self.day = _Day(when, self.preliminary, line[:LINE_LENGTH])
            return
        times = _TIMES.match(line)
        if self.footer or self.day is None:
            if _ONE_RANGE.search(line) is not None:
                self.skip(line)
            return
        if (hourly := _HOURLY.match(line)) is not None:
            region = (
                Region(RegionKind.CITY, _YEREVAN) if _YEREVAN in line else self.default_region()
            )
            self.close_slot()
            self.open_slot(line, _TIMES.match(hourly[1]) or hourly, region)
            if self.slot is not None:
                self.slot.text = [line[hourly.end() :]]
                self.slot.notes.append(_HOURLY_NOTE)
            return
        if _CUT_OFF.search(line) and self.slot is None and self.region is None:
            return  # the rest of a preliminary day's lead
        if (region := _region(line)) is not None:
            self.close_slot()
            self.region = region
            self.heading = line[:LINE_LENGTH]
            return
        if times is not None:
            self.open_slot(line, times, self.default_region())
            return
        if line in _AND and self.slot is not None:
            self.more_times = True
            return
        if self.slot is not None and _ONE_RANGE.search(line) is None:
            self.add(line)
            return
        self.skip(line)  # no slot, or a time that is no slot («(14:00-17:00) …»)


def parse_planned(html: str, language: Language, *, now: datetime) -> PlannedAnnouncement:
    """The planned announcement on ENA's page `html` (a decoded `str`, the rules of
    `luyska.parsers.fetch`), fetched at `now`: days without a year are the nearest to it.
    `ParseError` when the page lacks one whole announcement span, or it is too large."""
    if language is not Language.HY:
        raise ValueError(f"ENA's {language} announcement is not read (D-037)")
    reader = _Reader(yerevan_date(now))
    for line in _lines(html):
        reader.read(line)
    reader.close_day()
    return PlannedAnnouncement(
        language, tuple(reader.days), tuple(reader.unread), tuple(reader.unread_days)
    )


# --- Outages ----------------------------------------------------------------------------------
_SOURCE: Final = "ena-planned"  # opens every key: no other source's outage can share one
# The key's own copies of `_TIMES` and `_EDGE_MARKS` (2026-12-20): a change to the parser's must not
# move stored keys. `test_outage_keys_stay` pins the keys of every fixture.
_KEY_CLOCK: Final = r"\d{1,2}\s?[:։.]\s?\d{2}"
_KEY_UNTIL: Final = (
    r"(?:\s*[-–—‐‑−]\s*(?:ից\s+(?:մինչ(?:և|եւ)\s+)?)?|\s+ից\s+(?:մինչ(?:և|եւ)\s+)?|\s+)?"
)
_KEY_RANGE: Final = f"{_KEY_CLOCK}{_KEY_UNTIL}{_KEY_CLOCK}"
_KEY_TIMES: Final = re.compile(
    rf"(?:ժամը\s+)?{_KEY_RANGE}(?:\s*(?:և|եւ|,)\s*{_KEY_RANGE})*(?:\s?-\s?ն(?!\w))?",
    re.IGNORECASE,
)
_KEY_EDGES: Final = " ՝`'.․:։,;"
_KEY_SPACE: Final = re.compile(r" ?([^\w ]) ?")  # a space beside punctuation


def _list_key(day: date, slot: PlannedSlot) -> str:
    """What tells a slot's outages from others: the source, the day, the region and the slot's
    lines with each time as «#», without case, line breaks, spaces beside punctuation or marks
    at the ends (ENA ended a list repeated in the preliminary section with «:» for «,»). Never
    change it: stored hashes would no longer match. The parsed day and region and the slot's
    lines are part of it, so a parser change that moves a heading or a line between slots moves
    keys too (`test_outage_keys_stay` fails: note it, the listed outages are stored again). No
    NFKC: a list may be 300 000 characters, and NFKC is quadratic on some runs (D-040)."""
    listing = " ".join(_KEY_TIMES.sub("#", slot.text).casefold().split())
    listing = _KEY_SPACE.sub(r"\1", listing).strip(_KEY_EDGES)
    region = f"{slot.region.kind}\n{slot.region.name.casefold()}"
    key = f"{_SOURCE}\n{day.isoformat()}\n{region}\n{listing}"
    return hashlib.sha256(key.encode()).hexdigest()


def outage_hash(list_key: str, nth: int) -> str:
    """The `content_hash` of a list's outage of order `nth` (from 0) among the list's outages.
    Never change it: stored hashes would no longer match."""
    return hashlib.sha256(f"{_SOURCE}\n{list_key}\n{nth}".encode()).hexdigest()


def match_spans(spans: Sequence[Span], stored: Mapping[int, StoredSpan]) -> list[int]:
    """The order of each of a list's spans (given in the order they appear) among the list's
    outages, `stored` by order (LUY-131): a span takes the stored outage that starts when it
    starts, a live one first (a list that lost one of its times keeps the other's outage); the
    spans left, by start, take the live outages left that have not begun, by start (ENA moved
    the times: D-056's update; a begun one stays as it happened, LUY-131's review); the rest
    take the lowest orders no stored outage holds (new outages). Nothing stored: the order the
    spans appear in (D-056's keys stay). Linear but for two sorts."""
    found: list[int | None] = [None] * len(spans)
    starting: dict[datetime, list[int]] = {}  # the last of each list is taken first
    for nth in sorted(stored, key=lambda nth: (stored[nth].live, -nth)):
        starting.setdefault(stored[nth].starts_at, []).append(nth)
    left = set(stored)
    for i, span in enumerate(spans):
        if same := starting.get(span.starts_at):
            left.discard(nth := same.pop())
            found[i] = nth
    moved = sorted((i for i, nth in enumerate(found) if nth is None), key=lambda i: spans[i])
    live = sorted(
        (nth for nth in left if stored[nth].live and not stored[nth].begun),
        key=lambda nth: (stored[nth].starts_at, nth),
    )
    for i, nth in zip(moved, live, strict=False):
        found[i] = nth
    fresh = (nth for nth in count() if nth not in stored)
    return [next(fresh) if nth is None else nth for nth in found]


def outage_values(
    announcement: PlannedAnnouncement,
    source_url: str,
    outages: Mapping[str, PlannedOutage] | None = None,
) -> list[dict[str, Any]]:
    """The `Outage` columns of the announcement's outages, one per `content_hash` (for the
    upsert): `outages`, its `by_outage()` matched to the stored ones (`luyska.parsers.ena.store`),
    else `by_outage()` alone. The raw text is the day's lead, the region's line and the slot's
    lines, enough to read the slot again (LUY-102). The lines go through
    `people_mask(slot.people)` (D-052), the lead and the heading through `people_mask(())` on
    their own, once each: a note masked in the lines never takes them. The key is the unmasked
    text's: a change of the mask changes no outage."""
    if announcement.language is not Language.HY:
        raise ValueError("only ENA's Armenian page is stored (D-037)")
    plain = people_mask(())  # its cache holds each lead and heading once
    texts: dict[int, str] = {}  # by slot: its spans share the text
    values: list[dict[str, Any]] = []
    if outages is None:
        outages = announcement.by_outage()
    for digest, (day, slot, span, _) in outages.items():
        if (text := texts.get(id(slot))) is None:
            parts = (plain(day.lead), plain(slot.heading), people_mask(slot.people)(slot.text))
            text = texts[id(slot)] = "\n".join(part for part in parts if part)
        values.append(
            {
                "utility": Utility.POWER,
                "kind": OutageKind.PLANNED,
                "starts_at": span.starts_at,
                "ends_at": span.ends_at,
                "source_url": source_url,
                "raw_text": text,
                "language": announcement.language,
                "content_hash": digest,
            }
        )
    return values
