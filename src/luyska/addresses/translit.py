"""Transliteration between Armenian, Russian and Latin script (LUY-018, D-040).

- `to_latin(text)`: Armenian letters → Latin, as OSM's English street names write them
  («Բաղրամյան» → "Baghramyan": Ghat "gh", Xeh "kh", Keh "k", Tso "ts", Ja "j", Zhe "zh",
  «ու» "u"; Yech "ye", Vo "vo" and «և» "yev" at a word's start). The case follows the
  Armenian («ՉԱՐԲԱԽ» → "CHARBAKH"). For slugs (LUY-124) and English spellings.
- `to_cyrillic(text)`: Armenian letters → Russian Cyrillic («Բաղրամյան» → «Баграмян»), with
  Russian habits: Ho dropped («Ованнисян», «Айк»), «յ» joined to its vowel («Мясникян»,
  «Агбюр»), Yech after a vowel but Ini as «э» («Аэрация»), a final «իա» as «ия» («София»).
  It transliterates, it does not decline: Russian street names put a person in the genitive
  («улица Баграмяна»), which `translit_key` folds.
- `translit_key(text)`: a comparison key for a name in any of the three scripts, so that
  «Բաղրամյան», «Баграмяна», "Baghramyan" and "Bagramian" meet. Never stored or shown. Back
  from Russian or Latin to Armenian there is no single answer (one Russian letter writes
  Armenian Gim, Ghat and Ho: «Гарегин», «Агбюр», «Меграбян»), so search and aliases compare
  keys instead, and `to_latin` and `to_cyrillic` keep the key of what they transliterate.

Characters other than Armenian letters pass through `to_latin` and `to_cyrillic` unchanged:
they do not clean, so give them names cleaned like the directory's (`luyska.models.text`:
controls, invisible and direction characters out), and check a slug made from `to_latin` for
`[a-z0-9-]`. Such a character inside a word (an Armenian emphasis mark) starts a new word for
the word-start rules; `translit_key` drops the marks first.
"""

import re
import unicodedata
from typing import Final

from luyska.addresses.normalize import normalize_name

__all__ = ["MAX_KEY_TEXT", "to_cyrillic", "to_latin", "translit_key", "translit_prefixes"]

# Armenian letters, capital and small, «և» included (U+0531 to U+0556, U+0561 to U+0587).
_ARMENIAN_WORD: Final = re.compile(
    "[\N{ARMENIAN CAPITAL LETTER AYB}-\N{ARMENIAN CAPITAL LETTER FEH}"
    "\N{ARMENIAN SMALL LETTER AYB}-\N{ARMENIAN SMALL LIGATURE ECH YIWN}]+"
)
_E_AFTER: Final = frozenset("աեէըոօ")  # vowels after which Russian writes E as «э» (and «ու»)

# One small letter → its Latin and Cyrillic spelling. Context rules (word start, «ու», «յ»
# before a vowel) are in the functions.
_LATIN: Final = {
    "ա": "a", "բ": "b", "գ": "g", "դ": "d", "ե": "e", "զ": "z", "է": "e", "ը": "y",
    "թ": "t", "ժ": "zh", "ի": "i", "լ": "l", "խ": "kh", "ծ": "ts", "կ": "k", "հ": "h",
    "ձ": "dz", "ղ": "gh", "ճ": "ch", "մ": "m", "յ": "y", "ն": "n", "շ": "sh", "ո": "o",
    "չ": "ch", "պ": "p", "ջ": "j", "ռ": "r", "ս": "s", "վ": "v", "տ": "t", "ր": "r",
    "ց": "ts", "ւ": "v", "փ": "p", "ք": "k", "օ": "o", "ֆ": "f", "և": "ev",
}  # fmt: skip
# Ho's entry serves words of Ho only («Հ.», «ՀՀ»): in other words Russian drops it.
_CYRILLIC: Final = {
    "ա": "а", "բ": "б", "գ": "г", "դ": "д", "ե": "е", "զ": "з", "է": "э", "ը": "ы",
    "թ": "т", "ժ": "ж", "ի": "и", "լ": "л", "խ": "х", "ծ": "ц", "կ": "к", "հ": "г",
    "ձ": "дз", "ղ": "г", "ճ": "ч", "մ": "м", "յ": "й", "ն": "н", "շ": "ш", "ո": "о",
    "չ": "ч", "պ": "п", "ջ": "дж", "ռ": "р", "ս": "с", "վ": "в", "տ": "т", "ր": "р",
    "ց": "ц", "ւ": "в", "փ": "п", "ք": "к", "օ": "о", "ֆ": "ф", "և": "ев",
}  # fmt: skip
# «յ» before a vowel joins it in Russian.
_CYRILLIC_YOTATED: Final = {"ա": "я", "ե": "е"}  # «յու» is «ю» (`_cyrillic_word`)


def _all_caps(word: str) -> bool:
    """Whether `word` is written in capitals. «և» has no capital: ENA writes «ԵՐԵՎԱՆ», caps lock
    on an Armenian keyboard «ԵՐևԱՆ»."""
    return (
        len(word) > 1
        and any(letter.isupper() for letter in word)
        and not any(letter.islower() for letter in word if letter != "և")
    )


def _cased(chunk: str, source: str, all_caps: bool) -> str:
    """`chunk` in the case of its Armenian `source` letter(s), or of its word in capitals."""
    if all_caps:
        return chunk.upper()
    return chunk.capitalize() if source[0].isupper() else chunk


def _latin_word(match: re.Match[str]) -> str:
    word = match.group()
    lower = word.lower()  # one to one for Armenian letters
    all_caps = _all_caps(word)
    out: list[str] = []
    i = 0
    while i < len(lower):
        letter, size = lower[i], 1
        if letter == "ո" and lower[i + 1 : i + 2] == "ւ":
            chunk, size = "u", 2
        elif i == 0 and letter in "եոև":  # Yerevan, Voskerichneri, Yevropa
            chunk = {"ե": "ye", "ո": "vo", "և": "yev"}[letter]
        else:
            chunk = _LATIN[letter]
        out.append(_cased(chunk, word[i : i + size], all_caps))
        i += size
    return "".join(out)


def _cyrillic_word(match: re.Match[str]) -> str:
    word = match.group()
    lower = word.lower()
    all_caps = _all_caps(word)
    only_ho = not lower.strip("հ")  # «Հ.», «ՀՀ»: kept, or nothing would be left
    out: list[str] = []
    capital = False  # a dropped capital passes it on to the next letter («Հայկ» → «Айк»)
    i = 0
    while i < len(lower):
        letter, size = lower[i], 1
        if letter == "ո" and lower[i + 1 : i + 2] == "ւ":
            chunk, size = "у", 2
        elif letter == "յ" and lower[i + 1 : i + 3] == "ու":
            chunk, size = "ю", 3
        elif letter == "յ" and (yotated := _CYRILLIC_YOTATED.get(lower[i + 1 : i + 2])):
            chunk, size = yotated, 2
        elif letter == "ո":
            chunk = "о" if i else "во"
        elif letter == "ե" and i > 0 and (lower[i - 1] in _E_AFTER or lower[i - 2 : i] == "ու"):
            chunk = "э"  # «Аэрация»: a Russian Ye there would read Ye (after Ini it may: «Киев»)
        elif letter == "ի" and i + 2 == len(lower) and lower[i + 1] == "ա":
            chunk, size = "ия", 2  # «София», «Себастия»
        elif letter == "հ" and not only_ho:
            chunk = ""  # Russian drops it: «Ованес Туманян», «Ваан Терьян», «Шаумян» (D-040)
        else:
            chunk = _CYRILLIC[letter]
        if not chunk:
            capital = capital or (word[i].isupper() and not all_caps)
        elif capital:
            out.append(chunk.capitalize())
            capital = False
        else:
            out.append(_cased(chunk, word[i : i + size], all_caps))
        i += size
    return "".join(out)


def to_latin(text: str) -> str:
    """`text` with its Armenian letters in Latin script («Բաղրամյան» → "Baghramyan")."""
    return _ARMENIAN_WORD.sub(_latin_word, text)


def to_cyrillic(text: str) -> str:
    """`text` with its Armenian letters in Russian Cyrillic («Բաղրամյան» → «Баграмян»)."""
    return _ARMENIAN_WORD.sub(_cyrillic_word, text)


# --- Comparison key ---------------------------------------------------------------------------
# Russian, and the Ukrainian and Belarusian letters typed text may hold (NFKD would leave a
# Cyrillic Dotted I of Yi, which the look-alike fold turns Latin on the next call).
_CYRILLIC_TO_LATIN: Final = str.maketrans(
    {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z",
        "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p",
        "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch",
        "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
        "і": "i", "ї": "yi", "є": "ye", "ґ": "g", "ў": "u",
    }
)  # fmt: skip
_CARONS: Final = str.maketrans({"č": "ch", "š": "sh", "ž": "zh", "ǰ": "j", "ǧ": "gh"})
# Apostrophes (aspiration marks in some romanisations) and the Armenian marks written over a
# vowel inside a word (emphasis, exclamation, question): they join, not split, so they go
# before `to_latin` reads the word («Ո՞ւր» is «Ուր»).
_APOSTROPHES: Final = re.compile(
    "['`\N{MODIFIER LETTER TURNED COMMA}\N{MODIFIER LETTER APOSTROPHE}"
    "\N{MODIFIER LETTER REVERSED COMMA}\N{LEFT SINGLE QUOTATION MARK}"
    "\N{RIGHT SINGLE QUOTATION MARK}\N{ARMENIAN APOSTROPHE}\N{ARMENIAN EMPHASIS MARK}"
    "\N{ARMENIAN EXCLAMATION MARK}\N{ARMENIAN QUESTION MARK}]"
)
_MARKS: Final = re.compile("[\N{COMBINING GRAVE ACCENT}-\N{COMBINING LATIN SMALL LETTER X}]")
_SEPARATORS: Final = re.compile(r"[\W_]+")  # anything but letters and digits
_ONLY_H: Final = re.compile(r"\bh+\b")  # «Հ.», "H.", «ՀՀ»: Russian writes «Г»
# Hostile input: CPython's NFKC and NFKD are quadratic on long runs of characters with long
# compatibility forms (U+FDFA: 17 letters), so a key reads the first `MAX_KEY_TEXT` characters
# (no name or query is that long); the folds settle in 4 passes at most on hostile strings
# (vowel runs capped), and `_MAX_PASSES` bounds them anyway.
MAX_KEY_TEXT: Final = 1_000
_MAX_PASSES: Final = 8
# Spelling variants of one sound, in order (see `translit_key`), before the ending goes.
_FOLDS: Final = (
    (re.compile("tch"), "ch"),
    (re.compile("dzh|dj|zh"), "j"),
    (re.compile("c(?!h)|tz"), "ts"),
    (re.compile("x"), "kh"),
    (re.compile("gh"), "g"),
    (re.compile("q"), "k"),
    (re.compile("w"), "v"),
    (re.compile("ou"), "u"),
    (re.compile("(?<![csk])h"), ""),
    (re.compile("iy|yi"), "i"),
    (re.compile("(?<=[aeou])i|i(?=[aeou])"), "y"),
    (re.compile("ye"), "e"),
    # Doubled consonants and Y count once, vowels twice at most (a longer run would take a pass
    # per letter); digits stay: «Հաղթանակ 11» is not 1, «Վահան» without Ho is not «Վան».
    (re.compile(r"([^\W\d_aeiou])\1+"), r"\1"),
    (re.compile(r"([aeiou])\1{2,}"), r"\1\1"),
)
_ENDING_VOWELS: Final = frozenset("iuy")
# After the ending: a Y beside no vowel is an I («Мкртыч», «Քըրք»).
_Y_AS_I: Final = re.compile("(?<![aeiou])y(?![aeiou])")


def translit_key(text: str) -> str:
    """The key that spellings of one name in Armenian, Russian and Latin script share.

    `normalize_name`, then Armenian through `to_latin` and Russian letter by letter into one
    Latin spelling, whose variants are folded until none is left: "tch" = "ch"; "j", "dj",
    "dzh", "zh" = "j"; "c", "tz", "ts" = "ts" (chat Latin and ENA write Tso "c"); "x" = "kh";
    "gh" = "g"; "q" = "k"; "w" = "v"; "ou" = "u"; an "h" outside "sh", "ch", "kh" goes
    (Russian drops Armenian Ho, ENA writes Tyun "th"); "iy" = "i", an "i" beside a vowel =
    "y", "ye" = "e"; doubled consonants count once, vowels twice at most; a word of "h" only
    is "g" (an initial, «Г.» in Russian). Then each word loses its genitive ending, keeping
    two letters at least: trailing "i", "u", "y" and an "a" after a consonant
    («Շիրակի», «Ширака», «Վշտունու», «Гоголя»); a "y" beside no vowel is an "i" («Мкртыч»).
    Words are split by anything but letters and digits; apostrophes join. Only the first
    `MAX_KEY_TEXT` characters count (hostile input, above).

    A key is its own key. Type words and ordinals are `street_key`'s business: compare
    `translit_key(street_key(name).key)`. A key finds candidates, it does not decide: «Արմեն»
    and «Արմենուհի» share one, and Ho right after Seh, Za, Ken, Keh, Tso, Tsa or Dza reads as
    the Latin digraph those letters make with "h" (no name in the 2026-12-16 snapshot has one).
    """
    latin = _folded(_one_latin(text))
    return _Y_AS_I.sub("i", " ".join(_without_ending(word) for word in latin.split()))


# An unfinished word may stop inside a digraph: its last Latin letters and what may follow them.
_UNFINISHED: Final = (("c", "h"), ("z", "h"), ("d", "j"), ("o", "u"), ("y", "e"))


def translit_prefixes(word: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """What `translit_prefixes(name)[0][0]` of a name may start with when `word` is its beginning:
    the sure forms, then guesses.

    The first form is `translit_key` with the ending kept ("Ani" is no beginning of «Անդրանիկ»);
    for a whole word of a name it is what to compare with. A last "i" or "y" may be either
    ("Bagrami", "Abovy" of «-յան»). The guesses take the word to stop inside a digraph: "Z" of
    "Zh", "C" of "Ch", "D" of "Dj", "O" of "Ou", "Y" of "Ye". None for a lone Ho, which Russian
    drops or writes as Ge: too little to go by."""
    if normalize_name(word[:MAX_KEY_TEXT]) in ("h", "հ"):
        return (), ()
    latin = _one_latin(word)
    folded = _folded(latin).strip()
    if not folded:
        return (), ()
    sure = [_Y_AS_I.sub("i", folded)]
    if folded[-1] in "iy":
        sure += [f"{folded[:-1]}i", f"{folded[:-1]}y"]
    guesses = [_folded(latin.rstrip() + add) for end, add in _UNFINISHED if latin.endswith(end)]
    sure = list(dict.fromkeys(sure))
    return tuple(sure), tuple(guess for guess in guesses if guess not in sure)


def _one_latin(text: str) -> str:
    """`text` normalised and in one Latin spelling, its variants not folded yet."""
    joined = _APOSTROPHES.sub("", normalize_name(text[:MAX_KEY_TEXT]))
    latin = to_latin(joined).translate(_CYRILLIC_TO_LATIN).translate(_CARONS)
    # Again once the marks are off: an accented Cyrillic letter («ѓ») leaves its base letter.
    latin = _MARKS.sub("", unicodedata.normalize("NFKD", latin)).translate(_CYRILLIC_TO_LATIN)
    return _ONLY_H.sub("g", _SEPARATORS.sub(" ", latin))


def _folded(latin: str) -> str:
    """`latin` with `_FOLDS` applied until nothing changes (a dropped H can join letters into a
    pattern: «thch»), `_MAX_PASSES` times at most."""
    for _ in range(_MAX_PASSES):
        folded = latin
        for pattern, replacement in _FOLDS:
            folded = pattern.sub(replacement, folded)
        if folded == latin:
            break
        latin = folded
    return latin


def _without_ending(word: str) -> str:
    """`word` without its genitive ending, keeping two letters before it at least: trailing I,
    U, Y and an A after a consonant, in any order («Շիրակի», «Ширака», «Վշտունու», «Гая»,
    «Սայաթ-Նովայի», «Гоголя»). A loop, not a regex: a regex backtracks over a long run."""
    end = len(word)
    while end > 2 and word[end - 3 : end - 1].isalpha():
        last = word[end - 1]
        if last not in _ENDING_VOWELS and (last != "a" or word[end - 2] in "aeiou"):
            break
        end -= 1
    return word[:end]
