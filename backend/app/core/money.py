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


def format_inr_paise(amount_paise: int) -> str:
    """Format integer paise in Indian numbering style (e.g. 12700000 -> '₹1,27,000.00')."""
    sign = "-" if amount_paise < 0 else ""
    abs_paise = abs(amount_paise)
    rupees, paise = divmod(abs_paise, 100)
    rupees_str = str(rupees)
    if len(rupees_str) > 3:
        last_three = rupees_str[-3:]
        rest = rupees_str[:-3]
        groups: list[str] = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        rupees_formatted = ",".join(reversed(groups)) + "," + last_three
    else:
        rupees_formatted = rupees_str
    return f"{sign}₹{rupees_formatted}.{paise:02d}"

