"""Normal forms for place names: `normalize_name()` for storage and lookups, `street_key()` for
matching.

`normalize_name()` is stored next to every name in the address directory (`norm_*` columns,
indexed) and applied to every name we look up, so both sides always go through this one
function. Steps:

- invisible characters go (every default-ignorable code point: soft hyphen, zero-width space
  and joiners, direction marks, byte order mark, variation selectors, Hangul fillers; scraped
  HTML carries `&shy;` and `&#8203;`);
- Unicode NFKC, case folding, NFKC again (compatibility forms such as fullwidth digits and
  ligatures become plain letters; the second pass recomposes what folding decomposed);
- combining marks left over (none joins a letter there) go;
- Russian «ё» loses its dots (announcements and maps write both); dashes (Armenian hyphen,
  en and em dash, minus sign) become a hyphen-minus;
- look-alike letters of another script inside a word take the word's script — the script most
  of its letters are in (a Latin L in an Armenian name on OSM, Cyrillic E in ENA's English
  names, typed input); a tie changes nothing, and a letter without a look-alike stays;
- Armenian «և» → «եվ»: case folding turns the ligature into classical «եւ», while capitals are
  written «ԵՎ» (ENA's «ԵՐԵՎԱՆ» vs «Երևան»). In reformed spelling «ւ» follows «ե» only in the
  ligature, so the rewrite touches nothing else;
- runs of whitespace → one space, trimmed.

Changing these steps changes stored values: re-run the directory seed (`flask seed-addresses`)
after any change, and keep the function idempotent (tests check it).

`street_key()` goes further, for the matcher only (`match`; never stored): it drops street-type
words and returns the head one as a `StreetType` (the type decides between a street and its
lane, D-037), drops initials, unifies ordinals and folds a final «ի». See its docstring.
"""

import re
import unicodedata
from collections.abc import Iterator
from enum import StrEnum
from itertools import pairwise, product
from typing import Final, NamedTuple

__all__ = [
    "INVISIBLE",
    "StreetKey",
    "StreetType",
    "has_ordinal",
    "name_words",
    "normalize_name",
    "starts_type_word",
    "street_key",
    "type_word",
]

_WHITESPACE: Final = re.compile(r"\s+")
# Characters that are never part of a name and show nothing: every default-ignorable code point
# (Unicode's Default_Ignorable_Code_Point: soft hyphen, zero-width and direction marks, byte
# order mark, the grapheme joiner, variation selectors, Mongolian ones included, Hangul fillers,
# shorthand and musical format controls, tags), the interlinear annotation marks and lone
# surrogates (UTF-8 cannot store them). A superset of `luyska.models.text.INVISIBLE` (tests
# check both).
INVISIBLE: Final = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f"
    "\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufffb"
    "\ud800-\udfff\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff]"
)
# Combining marks NFKC could not join to a letter: a look-alike swapped in by the fold would
# join them on the next call, so they go first (the fold must stay idempotent).
_MARKS: Final = re.compile(
    "[\u0300-\u036f\u0483-\u0489\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]"
)
_LETTER_FIXES: Final = str.maketrans(
    {"ё": "е"} | dict.fromkeys("\u058a\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-")
)
_ARMENIAN_EV_FOLDED: Final = "եւ"  # what case folding makes of «և»
_ARMENIAN_EV: Final = "եվ"

# --- Script folding ---------------------------------------------------------------------------
_LETTERS: Final = re.compile(r"[^\W\d_]+")  # a word: a run of letters
_ARMENIAN, _CYRILLIC, _LATIN, _OTHER = range(4)
# Case-folded letters that look alike (in capitals or small letters) across the three scripts,
# per target script: a letter maps only to a letter of another script.
_TO_SCRIPT: Final = {
    _LATIN: str.maketrans(
        {
            **dict(zip("авекмнорстухіјѕ", "abekmhopctyxijs", strict=True)),  # Cyrillic
            **dict(zip("օոսհցզլ", "onuhgql", strict=True)),  # Armenian
        }
    ),
    _CYRILLIC: str.maketrans(
        {
            **dict(zip("abcehkmoptxy", "авсенкмортху", strict=True)),
            "օ": "о",  # Armenian
        }
    ),
    _ARMENIAN: str.maketrans(
        {
            **dict(zip("onuhgql", "օոսհցզլ", strict=True)),  # Latin
            "о": "օ",  # Cyrillic
        }
    ),
}


def _script(letter: str) -> int:
    code = ord(letter)
    if 0x0531 <= code <= 0x058F:
        return _ARMENIAN
    if 0x0400 <= code <= 0x052F:
        return _CYRILLIC
    if code < 0x0250:  # Basic Latin to Latin Extended-B
        return _LATIN
    return _OTHER


def _fold_word(match: re.Match[str]) -> str:
    word = match.group()
    counts = [0, 0, 0, 0]
    for letter in word:
        counts[_script(letter)] += 1
    top = max(counts)
    if top == len(word) or counts.count(top) > 1:
        return word  # one script, or no majority
    script = counts.index(top)
    return word.translate(_TO_SCRIPT[script]) if script in _TO_SCRIPT else word


def normalize_name(name: str) -> str:
    """The normal form of a place name (see the module docstring); `""` for blank input."""
    visible = INVISIBLE.sub("", name)
    folded = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", visible).casefold())
    if not folded.isascii():  # an ASCII text has no marks and one script
        folded = _MARKS.sub("", folded).translate(_LETTER_FIXES)
        folded = _LETTERS.sub(_fold_word, folded)
    folded = folded.replace(_ARMENIAN_EV_FOLDED, _ARMENIAN_EV)
    return _WHITESPACE.sub(" ", folded).strip()


# --- Matching key ---------------------------------------------------------------------------
class StreetType(StrEnum):
    """What a street-type word names, whatever its language (փողոց = улица = street)."""

    STREET = "street"
    AVENUE = "avenue"
    LANE = "lane"
    DEAD_END = "dead-end"
    HIGHWAY = "highway"
    SQUARE = "square"
    ALLEY = "alley"
    BRIDGE = "bridge"
    PASSAGE = "passage"
    ROW = "row"
    BLOCK = "block"
    STATION = "station"


class StreetKey(NamedTuple):
    """`street_key()`'s result: the name without type words, initials and ordinal forms; the
    head type word's type; the initials, in order, a letter or two each (they tell «Գ. ՔՈՉԱՐ»
    or «Հր.ՔՈՉԱՐ» from another Քոչար: the matcher prefers a street whose first word starts so,
    LUY-019)."""

    key: str
    type: StreetType | None
    initials: tuple[str, ...] = ()


# Type words as `normalize_name` leaves them. Abbreviations count only with their period
# («թաղ» alone is part of «Սարի Թաղ»), but «պող», which is no word but ENA's avenue (LUY-130);
# slash forms with or without.
# Sources: OSM's names (last words of 1 315 hy, first and last of the ru and en names), ENA's
# emergency log (`docs/street-sources.md`) and its planned announcements («փ.», «զանգ.», «անց.»,
# «միկրո.»: 419, 48, 5 and 2 times in the fixtures, D-054). ENA's ru «проезд» and en «passage»
# stand for «նրբ.» (a lane); they are kept as passages, as OSM uses them: only the hy page is
# matched.
_TYPE_WORDS: Final[dict[StreetType, str]] = {
    StreetType.STREET: "փողոց փող. փ. улица улицы ул. street str. st.",
    StreetType.AVENUE: (
        "պողոտա պողոտայի պող. պող проспект проспекта просп. пр. пр-т avenue ave. av."
    ),
    # «նրբանք», «նրբանց» (and its genitive «նրբանցի»): ENA's misspellings, read as a house before
    # (review of LUY-135).
    StreetType.LANE: "նրբանցք նրբ. նրբանք նրբանց переулок переулка пер. lane backstreet nrb.",
    StreetType.DEAD_END: (
        "փակուղի փակուղու փակ. тупик тупика туп. dead-end deadend deadlock deadstreet"
        " cul-de-sac pak."
    ),
    StreetType.HIGHWAY: (
        "խճուղի խճուղու խճ. մայրուղի մայրուղու ավտոմայրուղի ավտոմայրուղու ճանապարհ шоссе"
        " дорога автострада highway road"
    ),
    StreetType.SQUARE: "հրապարակ հրապ. площадь площади пл. square sq.",
    StreetType.ALLEY: "ծառուղի ծառուղու аллея аллеи alley",
    StreetType.BRIDGE: "կամուրջ կամրջի мост моста bridge",
    StreetType.PASSAGE: "անցուղի անցուղու անց. անցում проезд проезда passage pass",
    StreetType.ROW: "շարք շարքեր линия линии ряд line lines",
    StreetType.BLOCK: (
        "թաղամաս թաղ. զանգված զանգ. միկրոշրջան միկրո. մ/շ մ/շ. մկշ. массив массива микрорайон"
        " микрорайона мкр."
        " квартал квартала кварт. block microdistrict district massive massif"
    ),
    StreetType.STATION: (
        "կայարան կայ. մետրո մետրոյի մ/կայ մ/կայ. станция метро м/кай м/кай. м/ст м/ст."
        " station metro m/kay m/kay."
    ),
}
_TYPE_OF: Final[dict[str, StreetType]] = {
    word: street_type for street_type, words in _TYPE_WORDS.items() for word in words.split()
}
# Genitive forms modify the head and never are it: «переулок проспекта Азатутян» is a lane, as
# is «Գոգոլի փողոցի նրբանցք». An Armenian genitive in «ի» is found by that letter; the others
# are listed. «линии» stays out: OSM writes it as a plural («5-я и 6-я линии»).
_MODIFIERS: Final = frozenset(
    {
        "улицы", "проспекта", "переулка", "тупика", "площади", "аллеи", "моста", "проезда",
        "массива", "микрорайона", "квартала",
        "պողոտայի", "փակուղու", "խճուղու", "մայրուղու", "ավտոմայրուղու", "ծառուղու", "կամրջի",
        "անցուղու", "մետրոյի",
    }
)  # fmt: skip
# Armenian type words typed in Latin letters («poghots», «poxota», «nrbantsq»): every spelling of
# the letters below, so that a lookup stays one dict access. Chat Latin writes both Ghat and Xeh
# "x"; that holds for type words only, a name's letters are `translit_key`'s business. Short
# forms are listed in `_TYPE_WORDS`, but for «pogh.», which is «փող.» and «պող.».
_LATIN_SPELLINGS: Final[dict[str, str]] = {
    "ու": "u ou", "յի": "yi i",
    "ա": "a", "բ": "b", "գ": "g", "զ": "z", "ե": "e", "թ": "t th", "ի": "i", "խ": "kh x",
    "ծ": "ts c tz", "կ": "k", "հ": "h", "ղ": "gh x g kh", "ճ": "ch j tch", "մ": "m", "յ": "y",
    "ն": "n", "շ": "sh", "ո": "o", "պ": "p", "ջ": "j dj", "ռ": "r", "ս": "s", "վ": "v",
    "տ": "t", "ր": "r", "ց": "ts c tz", "փ": "p ph", "ք": "k q",
}  # fmt: skip
_FINAL_I: Final = "ի"
# Type words without Latin spellings: an abbreviation without its period («պող», LUY-130);
# in Latin, «pogh» is both «փող.» and «պող.».
_NO_LATIN: Final = frozenset({"պող"})
_HYPHEN_ENDINGS: Final = frozenset({_FINAL_I})  # «ՀԷԿ-ի»: the genitive of an abbreviation
_LATIN_UNIT: Final = re.compile("ու|յի|.")


def _in_latin(word: str) -> Iterator[str]:
    """Every Latin spelling of an Armenian word by `_LATIN_SPELLINGS`."""
    units = (_LATIN_SPELLINGS[unit].split() for unit in _LATIN_UNIT.findall(word))
    return map("".join, product(*units))


def _latin_type_words() -> dict[str, tuple[StreetType, bool]]:
    """Latin spelling → type, and whether it is a genitive, which modifies («poghotsi»)."""
    found: dict[str, tuple[StreetType, bool]] = {}
    for word, street_type in _TYPE_OF.items():
        if not word.isalpha() or _script(word[0]) != _ARMENIAN or word in _NO_LATIN:
            continue  # an abbreviation, or another language's word
        for spelling in _in_latin(word):
            found[spelling] = street_type, word in _MODIFIERS
        if not word.endswith((_FINAL_I, "ու")):
            for spelling in _in_latin(word + _FINAL_I):
                found.setdefault(spelling, (street_type, True))
    return found


_LATIN_TYPE_OF: Final = _latin_type_words()
# Among type words that modify none, the more specific is the head: a lane, dead end, passage
# or row belongs to a street, a street to a block («1-й переулок … 5-я улица» is a lane).
_RANK: Final = {
    StreetType.LANE: 2, StreetType.DEAD_END: 2, StreetType.PASSAGE: 2, StreetType.ROW: 2,
    StreetType.BLOCK: 0,
}  # fmt: skip
# The genitive of a name in «ի» is «ու»: Խորենացի → Խորենացու, Արծրունի → Արծրունու.
_GENITIVE_U: Final = re.compile("(?<=..[^ու])ու$")
_VOWEL_STEM: Final = re.compile("(?<=[աոե])յ$")  # Սայաթ-Նովայի: «յ» joins «ի» to a vowel
# Ordinals: «2-րդ», «1ին», «9-ի» (Մայիսի 9-ի), «2-й», «13th», «1-st», also with a letter after
# the number and a hyphen (OSM's 19th-with-a-letter street of Սարի Թաղ) → the number and its
# letter. Only a whole word: a number with a letter and no ordinal suffix (a house) stays.
_ORDINAL: Final = re.compile(
    r"(?<!\w)(\d+)(?:([^\W\d_])-)?-?(?:րդ|ին|ի|ая|ый|ой|ий|ое|ья|ье|го|й|я|е|in|i|st|nd|rd|th)(?!\w)"
)
# In a Latin word an apostrophe marks an aspirate («p'oghots'»): it joins, except before the
# English possessive ("Children's"). Elsewhere it separates: "`" is typed for the Armenian comma.
_APOSTROPHE: Final = re.compile(
    "(?<=[a-z])['`\N{MODIFIER LETTER TURNED COMMA}\N{MODIFIER LETTER APOSTROPHE}"
    "\N{MODIFIER LETTER REVERSED COMMA}\N{LEFT SINGLE QUOTATION MARK}"
    "\N{RIGHT SINGLE QUOTATION MARK}](?!s(?!\\w))(?=[a-z]|(?!\\w))"
)
# ENA joins a block's letter and number, OSM puts a hyphen between («Գ1», «Գ-1»).
_LETTER_NUMBER: Final = re.compile(r"(?<!\w)([^\W\d_])(\d+)ի?(?!\w)")
_PUNCTUATION: Final = re.compile(r"[^\w\s./-]|_")  # quotes, brackets, commas → separators
_TOKEN: Final = re.compile(r"[^\s.]+\.?")  # a period ends a token: «Գ.ՆԺԴԵՀԻ» is two
_HAS_TEXT: Final = re.compile(r"[^\W_]")  # «-.» and a lone slash are no words
_INITIAL: Final = re.compile(r"[^\W\d_]\.")  # one letter and a period
# An Armenian first name cut to two letters («Հր.» Հրաչյա, «Եր.» Երվանդ, «Եզ.» Եզնիկ), unless it
# is a type word («խճ.»).
_ABBREVIATED: Final = re.compile(r"[\u0561-\u0586]{2}\.")
# Words that add nothing to a name: «Գ.Նժդեհի անվան հրապարակ» («named after») is the square;
# ENA's «ՀԱ» and «ՀԱԹ» (Հարավ-արևմտյան թաղամաս, the Southwest massif of Malatia-Sebastia) stand
# before its blocks, which no other place shares: «ՀԱ Ա-1 թաղ.» is Ա-1 թաղամաս (LUY-130).
_FILLERS: Final = frozenset({"անվան", "հա", "հաթ"})
# A place's other spelling, as a key's word, where it stands in many names: an alias on one of them
# would make the word known, and the matcher respells only unknown ones (LUY-137).
_SPELLINGS: Final = {
    "դավիթաշեն": "դավթաշեն",
    "մուշական": "մուշավան",
    "ազատամարտկներ": "ազատամարտիկներ",
}


# The type words of several words: hyphens make one token of them.
_DEAD_END: Final = re.compile(r"(?<!\w)(?:dead end|cul de sac)(?!\w)")


class _TypeWord(NamedTuple):
    position: int  # among the name's tokens
    token: str
    type: StreetType
    modifier: bool


def _tokens(text: str) -> Iterator[str]:
    """The tokens of `text`; a hyphen separates words unless the token is a type word (пр-т).
    A lone «ի» after a hyphen is a genitive ending, no word («ՔԱՆԱՔԵՌ ՀԷԿ-Ի», LUY-130)."""
    for token in _TOKEN.findall(text):
        if "-" in token and token not in _TYPE_OF:
            first, *rest = token.split("-")  # «դավթաշեն-4», «սարի-թաղամաս»
            rest = [part for part in rest if part not in _HYPHEN_ENDINGS]
            yield from (part for part in (first, *rest) if part)
        else:
            yield token


def _type_of(token: str) -> tuple[StreetType, bool] | None:
    """The token's street type and whether it is a genitive (a modifier); None for a name."""
    if (found := _TYPE_OF.get(token)) is not None:
        return found, token in _MODIFIERS
    if token.endswith(_FINAL_I) and (found := _TYPE_OF.get(token.rstrip(_FINAL_I))) is not None:
        return found, True  # «թաղամասի», «փողոցի»
    return _LATIN_TYPE_OF.get(token)


def type_word(word: str, *, strict: bool = False) -> StreetType | None:
    """The street type one word names, an abbreviation also without its period (ENA's «14ՓԱԿ»);
    None for any other word. `strict`: an abbreviation counts only with its period, as inside
    names (`street_key`): «Սարի Թաղ» is a name. Without its period an abbreviation needs two
    letters: a lone «Փ» is a letter, not «փ.» (ENA's capital «Փող.» must stay one word).
    «պող», listed without its period (LUY-130), counts in both."""
    token = normalize_name(word)
    bare = token.removesuffix(".")
    found = _type_of(token) or (None if strict or len(bare) < 2 else _type_of(f"{bare}."))
    return None if found is None else found[0]


def has_ordinal(name: str) -> bool:
    """Whether a number in `name` is an ordinal («2-րդ», «9-я», "1st"): a street's, no house's."""
    return _ORDINAL.search(_APOSTROPHE.sub("", normalize_name(name))) is not None


def starts_type_word(word: str) -> bool:
    """Whether `word` (in normal form) is the beginning of a type word in any of the languages."""
    return any(known.startswith(word) for known in (*_TYPE_OF, *_LATIN_TYPE_OF))


def _head(found: list[_TypeWord]) -> int:
    """Which of the name's type words is the head (see `street_key`)."""
    modifier = [word.modifier for word in found]
    # Armenian (in either script) puts a genitive before what it modifies, so a last one modifies
    # nothing: it is the name's own type, declined by the sentence around it (ENA's «Այգեձոր փ.
    # 1-ին նրբանցքի շենքեր», the lane's buildings; LUY-134). Russian puts it after.
    if _script(found[-1].token[0]) != _CYRILLIC:
        modifier[-1] = False
    for i, (first, second) in enumerate(pairwise(found)):
        if second.position == first.position + 1:  # side by side: one modifies the other
            if _script(first.token[0]) == _CYRILLIC:
                modifier[i + 1] = True  # «переулок шоссе Тбилисян», «пер. ул. …»
            else:
                modifier[i] = True  # «Ազատության պողոտա նրբանցք», "Azatutyan Avenue lane"
    heads = [i for i, is_modifier in enumerate(modifier) if not is_modifier] or range(len(found))
    return max(heads, key=lambda i: (_RANK.get(found[i].type, 1), i))


def _plain(name: str) -> str:
    """`name` ready for `_tokens`: in normal form, ordinals as numbers, no punctuation."""
    text = _APOSTROPHE.sub("", normalize_name(name))
    text = _ORDINAL.sub(r"\1\2", _PUNCTUATION.sub(" ", text))
    text = _LETTER_NUMBER.sub(r"\1 \2", text)
    return _DEAD_END.sub(lambda found: found[0].replace(" ", "-"), text)


def name_words(name: str) -> list[tuple[str, StreetType | None]]:
    """The words of `name` as `street_key` reads them, each with its type if it is a type word;
    endings stay (the search matches beginnings of words, LUY-021)."""
    words = ((token.rstrip("."), _type_of(token)) for token in _tokens(_plain(name)))
    return [(word, found and found[0]) for word, found in words if _HAS_TEXT.search(word)]


def _word(token: str) -> str:
    """A name word: no period, final «ի» folded with the «յ» of a vowel stem, and so its
    genitive «ու», in the directory's spelling (`_SPELLINGS`); `""` if none."""
    word = _GENITIVE_U.sub("", token.rstrip("."))
    word = _VOWEL_STEM.sub("", word.rstrip(_FINAL_I) or word)
    return _SPELLINGS.get(word, word)


def street_key(name: str) -> StreetKey:
    """The key the matcher compares street, block and station names by, and the name's type.

    On top of `normalize_name`:
    - type words go (ул., пр., փող., պող., street, «մ/կայ.» …, at any position); the type is
      the head one. A genitive modifies («переулок проспекта Азатутян», «Գոգոլի փողոցի
      նրբանցք»), but for an Armenian one with no type word after it («Այգեձոր փ. 1-ին
      նրբանցքի»: the sentence declines the name), and of two side by side the first does in
      Armenian and English («Ազատության պողոտա նրբանցք», "Azatutyan Avenue lane"), the second
      in Russian («переулок шоссе Тбилисян»). Of the rest, a lane, dead end, passage or row
      beats a street, avenue and the like, which beat a block; then the last wins (OSM's Armenian
      word order «улица Тычина 1-й тупик» is a dead end). Inner ones carry no meaning the head
      lacks: «Սիլիկյան թաղամաս 13-րդ փողոց» and ENA's «ՍԻԼԻԿՅԱՆ 13 փող.» get one key. A name of
      type words only keeps all but the head in its key («Կամուրջ փողոց» → «կամուրջ», street); a
      lone type word stays, without a type;
      Armenian type words count in Latin letters too («Baghramyan poghota», «poxota»);
    - initials go to `initials`: a letter with a period, before or after the name
      («Գ.ՆԺԴԵՀԻ», "QOCHAR V."), or two Armenian letters with one («Հր.ՔՈՉԱՐԻ», never a type
      word such as «խճ.»); longer abbreviations of first names stay words; «անվան» ("named
      after") goes;
    - ordinals become their number: «2-րդ», «1-ին» ("1-in"), «2-й», «13-я», «13th» → «2», «1», «13»
      (ENA writes «ՍԻԼԻԿՅԱՆ 13», OSM «13-րդ»);
    - hyphens separate words: «ԴԱՎԹԱՇԵՆ-4» = «Դավթաշենի 4-րդ», «ԽՆԿՈ-ԱՊՈՐ» = «Խնկո Ապոր»,
      and a genitive ending after one goes («ՀԷԿ-Ի»); so do a letter and the number after it:
      «Գ1» = «Գ-1»;
    - a final «ի» goes from every Armenian word (Պետրոսյան = Պետրոսյանի, Արգիշտիի = Արգիշտի),
      with the «յ» a vowel stem takes before it (Սայաթ-Նովայի = Սայաթ-Նովա): ENA and OSM differ
      in the genitive. So does «ու», the genitive of a name in «ի» (Երևանցու = Երևանցի), in
      words of four letters and more. Two names that differ only so share a key; the type and
      the matcher's candidates decide (`luyska.addresses.match`).
    - ENA's «Դավիթաշեն» is «Դավթաշեն», its «Ազատամարտկների» «Ազատամարտիկների», its and the
      city's «Մուշական» OSM's «Մուշավան» (`_SPELLINGS`).
    Word order, first names and synonyms are left to the matcher: «Գ. ՔՈՉԱՐ փող.» →
    «քոչար» and its initial, while OSM's «Գևորգ Քոչարի փողոց» → «գևորգ քոչար». The key is `""`
    when nothing is left (blank input, initials only): it matches nothing.
    """
    text = _plain(name)
    found: list[_TypeWord] = []
    words: list[str] = []
    initials: list[str] = []
    fillers: list[str] = []
    for position, token in enumerate(_tokens(text)):
        if (type_of := _type_of(token)) is not None and (words or not _INITIAL.fullmatch(token)):
            found.append(_TypeWord(position, token, *type_of))
        elif _INITIAL.fullmatch(token) is not None:
            initials.append(token[0])
        elif _ABBREVIATED.fullmatch(token) is not None:
            initials.append(token[:2])
        elif token in _FILLERS:
            fillers.append(token)
        elif word := _word(token):
            words.append(word)
    words = words or fillers  # «ՀԱ թաղ.» names the massif, no block of it (LUY-130 review)
    if not found:
        return StreetKey(" ".join(words), None, tuple(initials))
    head = _head(found)
    if not words:  # only type words (and initials): the others name it
        words = [w for i, t in enumerate(found) if i != head if (w := _word(t.token))]
        if not words:  # a lone abbreviation («թաղ.») names nothing; a whole word may («Փողոց»)
            lone = found[head].token
            return StreetKey("" if lone.endswith(".") else _word(lone), None, tuple(initials))
    return StreetKey(" ".join(words), found[head].type, tuple(initials))
