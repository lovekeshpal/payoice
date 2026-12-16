from decimal import ROUND_HALF_UP, Decimal


def round_half_up(value: Decimal) -> int:
    """Round a Decimal to the nearest integer using half-up rounding."""
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def compute_line_total_paise(quantity: Decimal, unit_price_paise: int) -> int:
    """Compute an exact integer-paise line total from quantity and unit price."""
    return round_half_up(quantity * Decimal(unit_price_paise))


def compute_invoice_totals_paise(
    line_totals_paise: list[int],
    tax_rate_bps: int,
) -> tuple[int, int, int]:
    """Return (subtotal_paise, tax_paise, total_paise) using half-up rounding."""
    subtotal_paise = sum(line_totals_paise)
    tax_paise = round_half_up(
        Decimal(subtotal_paise) * Decimal(tax_rate_bps) / Decimal(10000)
    )
    return subtotal_paise, tax_paise, subtotal_paise + tax_paise
