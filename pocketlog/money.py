"""Money handling.

All monetary values are stored as integer paise (1 INR = 100 paise).
Floating point is never used for money, which keeps splits and balances exact.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from .errors import ValidationError

INR_SYMBOL = "\u20b9"
_AMOUNT_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$")
_PREFIXES = (INR_SYMBOL, "INR", "Rs.", "Rs")


def parse_paise(value: object) -> int:
    """Parse user input (e.g. "1,23,456.78" or "500") into integer paise.

    Accepts at most two decimal places. Raises ValidationError otherwise.
    """
    if isinstance(value, bool):
        raise ValidationError("Enter a valid amount.")
    if isinstance(value, int):
        return value * 100
    if isinstance(value, Decimal):
        text = format(value, "f")
    else:
        text = str(value).strip()
    for prefix in _PREFIXES:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix) :].strip()
            break
    text = text.replace(",", "").replace(" ", "")
    if not text or not _AMOUNT_RE.match(text):
        raise ValidationError("Enter a valid amount with up to 2 decimal places.")
    try:
        amount = Decimal(text)
    except InvalidOperation as exc:  # pragma: no cover - regex already guards this
        raise ValidationError("Enter a valid amount.") from exc
    paise = amount * 100
    if paise != paise.to_integral_value():
        raise ValidationError("Amounts can have at most 2 decimal places.")
    return int(paise)


def indian_group(number: int) -> str:
    """Group an integer using the Indian numbering system (12,34,567)."""
    digits = str(abs(int(number)))
    if len(digits) <= 3:
        return digits
    last3 = digits[-3:]
    rest = digits[:-3]
    parts = []
    while len(rest) > 2:
        parts.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        parts.insert(0, rest)
    return ",".join(parts) + "," + last3


def format_inr(paise: int, show_sign: bool = False) -> str:
    """Format paise as INR, e.g. -12345678 -> '-₹1,23,456.78'."""
    paise = int(paise)
    sign = ""
    if paise < 0:
        sign = "-"
    elif show_sign and paise > 0:
        sign = "+"
    rupees, fraction = divmod(abs(paise), 100)
    return f"{sign}{INR_SYMBOL}{indian_group(rupees)}.{fraction:02d}"


def plain_amount(paise: int) -> str:
    """Format paise without symbol/grouping, suitable for input fields."""
    paise = int(paise)
    sign = "-" if paise < 0 else ""
    rupees, fraction = divmod(abs(paise), 100)
    return f"{sign}{rupees}.{fraction:02d}"


def equal_split(total_paise: int, participant_ids) -> dict[int, int]:
    """Split total_paise equally with deterministic remainder distribution.

    The first participants by ascending id receive one extra paise each until
    the remainder is exhausted. The returned shares always sum to the total.
    """
    total_paise = int(total_paise)
    if total_paise < 0:
        raise ValidationError("Amount cannot be negative.")
    ids = sorted({int(pid) for pid in participant_ids})
    if not ids:
        raise ValidationError("Select at least one participant to share the expense.")
    base, remainder = divmod(total_paise, len(ids))
    return {pid: base + (1 if index < remainder else 0) for index, pid in enumerate(ids)}


def validate_split(total_paise: int, shares: dict[int, int]) -> None:
    """Validate a custom split, raising ValidationError if it is invalid."""
    total_paise = int(total_paise)
    if total_paise <= 0:
        raise ValidationError("Amount must be greater than zero.")
    if not shares:
        raise ValidationError("Select at least one participant to share the expense.")
    total = 0
    for pid, share in shares.items():
        if not isinstance(share, int) or isinstance(share, bool):
            raise ValidationError("Each share must be a whole number of paise.")
        if share < 0:
            raise ValidationError("Shares cannot be negative.")
        total += share
    if total != total_paise:
        difference = total_paise - total
        if difference > 0:
            message = f"Shares are short by {format_inr(difference)}."
        else:
            message = f"Shares exceed the total by {format_inr(-difference)}."
        raise ValidationError(f"Custom shares must add up to the total. {message}")


def auto_balance(total_paise: int, participant_ids, fixed: dict[int, int]) -> dict[int, int]:
    """Custom split helper: keep the shares the user typed, share the rest equally.

    ``fixed`` holds the shares the user entered themself. Everyone else in
    ``participant_ids`` gets an equal part of what is left, so the last person
    without a typed share always receives exactly the remainder. When the typed
    shares already reach or pass the total, the others get zero.
    """
    ids = [int(pid) for pid in dict.fromkeys(participant_ids)]
    kept = {pid: int(fixed[pid]) for pid in ids if pid in fixed}
    others = [pid for pid in ids if pid not in kept]
    result = dict(kept)
    if others:
        left = max(0, int(total_paise) - sum(kept.values()))
        result.update(equal_split(left, others))
    return result


CHARGE_UNITS = {"rupee": 100, "paise": 1}


def split_charges(
    charges_paise: int,
    base_shares: dict[int, int],
    payer_id: int,
    mode: str = "equal",
    unit: int = 100,
) -> dict[int, int]:
    """Share extra charges (delivery / convenience fee) among the sharers.

    ``mode`` "equal" splits per head; "proportional" by each person's base
    share. Everyone except the absorber is rounded *up* to ``unit`` paise
    (100 = whole rupees); the absorber (the payer when sharing, else the first
    sharer by id) gets the exact rest, which may be negative.
    E.g. ₹12 among five with whole rupees: four pay ₹3, the payer ₹0.
    """
    ids = sorted(base_shares)
    if not ids:
        raise ValidationError("Select at least one participant to share the expense.")
    charges_paise = int(charges_paise)
    if charges_paise <= 0:
        return {pid: 0 for pid in ids}
    weights = {pid: int(base_shares[pid]) for pid in ids}
    if mode != "proportional" or sum(weights.values()) <= 0:
        weights = {pid: 1 for pid in ids}
    total_weight = sum(weights.values())
    absorber = payer_id if payer_id in weights else ids[0]
    result = {
        pid: -(-charges_paise * weights[pid] // (total_weight * unit)) * unit
        for pid in ids
        if pid != absorber
    }
    result[absorber] = charges_paise - sum(result.values())
    return result
