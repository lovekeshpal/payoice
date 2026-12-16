from app.core.money import format_inr_paise


def test_format_inr_paise() -> None:
    assert format_inr_paise(0) == "₹0.00"
    assert format_inr_paise(50) == "₹0.50"
    assert format_inr_paise(100) == "₹1.00"
    assert format_inr_paise(123400) == "₹1,234.00"
    assert format_inr_paise(1234500) == "₹12,345.00"
    assert format_inr_paise(12700000) == "₹1,27,000.00"
    assert format_inr_paise(1000000000) == "₹1,00,00,000.00"
    assert format_inr_paise(-12700000) == "-₹1,27,000.00"
