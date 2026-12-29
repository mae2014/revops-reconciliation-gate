from dataclasses import FrozenInstanceError
from decimal import Decimal, localcontext

import pytest

from rrg_workspace.money import Money


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0", "0.00"),
        ("1", "1.00"),
        ("1.2", "1.20"),
        ("1.23", "1.23"),
        ("-1.23", "-1.23"),
        ("-0.00", "0.00"),
        ("9999999999999999.99", "9999999999999999.99"),
        ("-9999999999999999.99", "-9999999999999999.99"),
    ],
)
def test_money_canonical_representation(value, expected):
    assert Money.from_text(value, "EUR").to_wire() == {
        "amount": expected,
        "currency": "EUR",
    }


@pytest.mark.parametrize("currency", ["EUR", "USD", "GBP", "KES", "XAF", "XOF"])
def test_supported_currencies(currency):
    assert Money.from_text("1", currency).currency == currency


@pytest.mark.parametrize(
    "value",
    [
        "",
        "NaN",
        "Infinity",
        "1e3",
        "1,000.00",
        "1.001",
        " 1.00",
        "+1.00",
        "01.00",
        "10000000000000000.00",
        "1.00\n",
    ],
)
def test_invalid_monetary_text(value):
    with pytest.raises(
        ValueError,
        match="Invalid monetary representation",
    ):
        Money.from_text(value, "EUR")


@pytest.mark.parametrize("value", [None, 1, True])
def test_non_text_input(value):
    with pytest.raises(
        TypeError,
        match="Monetary input must be text",
    ):
        Money.from_text(value, "EUR")


def test_non_decimal_constructor():
    with pytest.raises(
        TypeError,
        match="Monetary amount must be Decimal",
    ):
        Money(1, "EUR")


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (Decimal("NaN"), "finite"),
        (Decimal("sNaN"), "finite"),
        (Decimal("Infinity"), "finite"),
        (Decimal("-Infinity"), "finite"),
        (Decimal("0.001"), "currency precision"),
        (Decimal("10000000000000000.00"), "supported range"),
    ],
)
def test_invalid_decimal(value, message):
    with pytest.raises(ValueError, match=message):
        Money(value, "EUR")


@pytest.mark.parametrize("currency", ["JPY", "eur", ""])
def test_invalid_currency(currency):
    with pytest.raises(ValueError, match="Unsupported currency"):
        Money.from_text("1", currency)
    with pytest.raises(ValueError, match="Unsupported currency"):
        Money(Decimal(1), currency)


def test_exact_arithmetic():
    a = Money.from_text("0.10", "EUR")
    b = Money.from_text("0.20", "EUR")

    assert a.add(b).amount == Decimal("0.30")
    assert a.subtract(b).amount == Decimal("-0.10")


def test_cross_currency_addition():
    a = Money.from_text("1", "EUR")
    b = Money.from_text("1", "USD")

    with pytest.raises(ValueError, match="Currency mismatch"):
        a.add(b)


def test_cross_currency_subtraction():
    a = Money.from_text("1", "EUR")
    b = Money.from_text("1", "GBP")

    with pytest.raises(ValueError, match="Currency mismatch"):
        a.subtract(b)


def test_ambient_decimal_precision():
    with localcontext() as context:
        context.prec = 2

        a = Money.from_text("123456.78", "EUR")
        b = Money.from_text("0.01", "EUR")

        assert a.add(b).amount == Decimal("123456.79")
        assert a.subtract(b).amount == Decimal("123456.77")


def test_amount_overflow():
    a = Money.from_text("9999999999999999.99", "EUR")
    b = Money.from_text("0.01", "EUR")

    with pytest.raises(ValueError, match="supported range"):
        a.add(b)


def test_amount_underflow():
    a = Money.from_text("-9999999999999999.99", "EUR")
    b = Money.from_text("0.01", "EUR")

    with pytest.raises(ValueError, match="supported range"):
        a.subtract(b)


def test_money_is_immutable():
    a = Money.from_text("10", "EUR")

    with pytest.raises(FrozenInstanceError):
        a.amount = Decimal("20")


@pytest.mark.parametrize("currency", ["XAF", "XOF"])
def test_cfa_francs_have_no_cents(currency):
    assert Money.from_text("4800000", currency).to_wire() == {"amount": "4800000", "currency": currency}
    assert Money.from_text("-0", currency).to_wire()["amount"] == "0"
    assert Money(Decimal("10.00"), currency).to_wire()["amount"] == "10"
    for text in ("999.50", "999.00"):
        with pytest.raises(ValueError, match="Invalid monetary representation"):
            Money.from_text(text, currency)
    with pytest.raises(ValueError, match="currency precision"):
        Money(Decimal("999.50"), currency)


def test_the_two_cfa_francs_are_not_the_same_money():
    with pytest.raises(ValueError, match="Currency mismatch"):
        Money.from_text("1000", "XOF").subtract(Money.from_text("1000", "XAF"))
