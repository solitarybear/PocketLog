from __future__ import annotations

import pytest

from pocketlog.errors import ValidationError
from pocketlog.money import (
    equal_split,
    format_inr,
    indian_group,
    parse_paise,
    plain_amount,
    validate_split,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("100", 10000),
        ("₹1,23,456.78", 12345678),
        ("Rs. 500.5", 50050),
        ("INR 0.05", 5),
        ("12.", 1200),
        (".75", 75),
        ("-25.10", -2510),
        (7, 700),
        (0, 0),
    ],
)
def test_parse_paise(raw, expected):
    assert parse_paise(raw) == expected


@pytest.mark.parametrize("raw", ["", "abc", "1.234", "1,2,3.456", "--5", "₹"])
def test_parse_paise_rejects_invalid(raw):
    with pytest.raises(ValidationError):
        parse_paise(raw)


def test_indian_grouping_and_format():
    assert indian_group(0) == "0"
    assert indian_group(999) == "999"
    assert indian_group(1234) == "1,234"
    assert indian_group(123456) == "1,23,456"
    assert indian_group(123456789) == "12,34,56,789"
    assert format_inr(12345678) == "₹1,23,456.78"
    assert format_inr(-50) == "-₹0.50"
    assert format_inr(50, show_sign=True) == "+₹0.50"
    assert format_inr(0) == "₹0.00"
    assert plain_amount(120005) == "1200.05"


def test_equal_split_is_exact_and_deterministic():
    assert equal_split(100, [3, 1, 2]) == {1: 34, 2: 33, 3: 33}
    assert equal_split(101, [2, 1]) == {1: 51, 2: 50}
    assert equal_split(1, [9, 2, 5]) == {2: 1, 5: 0, 9: 0}
    assert sum(equal_split(999, [1, 2, 3, 4]).values()) == 999
    with pytest.raises(ValidationError):
        equal_split(100, [])
    with pytest.raises(ValidationError):
        equal_split(-1, [1])


def test_validate_split():
    validate_split(10000, {1: 5000, 2: 5000})
    validate_split(100, {1: 1, 2: 99})
    with pytest.raises(ValidationError):
        validate_split(100, {})
    with pytest.raises(ValidationError):
        validate_split(100, {1: 50, 2: 49})
    with pytest.raises(ValidationError):
        validate_split(100, {1: 101, 2: -1})
    with pytest.raises(ValidationError):
        validate_split(0, {1: 0})
