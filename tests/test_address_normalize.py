"""Name normal form (LUY-008): spellings that differ only in form compare equal."""

import pytest

from luyska.addresses.normalize import normalize_name

SAME = [
    pytest.param("Երևան", "ԵՐԵՎԱՆ", id="armenian ligature vs capitals"),
    pytest.param("Երևան", "Երեւան", id="armenian ligature vs classical spelling"),
    pytest.param("Баграмяна", "БАГРАМЯНА", id="russian case"),
    pytest.param("Ёлочная", "елочная", id="russian yo"),
    pytest.param("Baghramyan Avenue", "BAGHRAMYAN   avenue", id="latin case and spaces"),
    pytest.param("  Агаяна ул.\t", "агаяна ул.", id="no-break space, tab, edges"),
    pytest.param("２-րդ", "2-րդ", id="fullwidth digit"),
    pytest.param("ﬓ", "մն", id="armenian ligature men-now"),
    pytest.param("Բաղ\u00adրամ\u200bյան\u200f", "Բաղրամյան", id="soft hyphen, zero-width, rlm"),
    pytest.param("\ufeffАгаяна", "Агаяна", id="byte order mark"),
]


@pytest.mark.parametrize(("a", "b"), SAME)
def test_spellings_that_differ_only_in_form_are_equal(a: str, b: str) -> None:
    assert normalize_name(a) == normalize_name(b)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("ԵՐԵՎԱՆ", "երեվան"),
        ("Նուբարաշեն", "նուբարաշեն"),  # «ու» keeps its «ւ»
        ("Ёлочная  ул.", "елочная ул."),
        ("", ""),
        (" \t\n", ""),
    ],
)
def test_normal_form(name: str, expected: str) -> None:
    assert normalize_name(name) == expected


@pytest.mark.parametrize("name", [p.values[0] for p in SAME] + ["İstanbul", "ℌ", "Ǆ"])
def test_normalising_twice_changes_nothing(name: str) -> None:
    """Stored norms are compared with freshly normalised input: the function must be stable."""
    once = normalize_name(name)
    assert normalize_name(once) == once
