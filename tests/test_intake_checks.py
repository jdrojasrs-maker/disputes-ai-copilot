from decimal import Decimal

import pytest

from disputes.intake import amount_in_text, identifier_in_text


@pytest.mark.parametrize(
    ("text", "amount", "expected"),
    [
        ("45.000", "45000", True),
        ("45.000", "45", False),
        ("45,000", "45000", True),
        ("$45000", "45000", True),
        ("1.234,56", "1234.56", True),
        ("12.50", "12.5", True),
        ("45 mil", "45000", False),
    ],
    ids=[
        "dot-thousands",
        "dot-thousands-is-not-45",
        "comma-thousands",
        "currency-symbol",
        "comma-decimals",
        "two-decimals",
        "words-not-supported",
    ],
)
def test_an_amount_is_found_only_as_the_message_writes_it(text, amount, expected):
    assert amount_in_text(Decimal(amount), text) is expected


@pytest.mark.parametrize(
    ("identifier", "text", "expected"),
    [
        ("T-7", "transaction T-789", False),
        ("TX-1001", "ref TX-1001.", True),
        ("tx-1001", "ref TX-1001.", False),
    ],
    ids=["inside-a-longer-id", "whole-id-before-a-period", "different-case"],
)
def test_an_identifier_is_found_only_as_a_whole_exact_token(identifier, text, expected):
    assert identifier_in_text(identifier, text) is expected
