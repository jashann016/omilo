"""Pricing rules (approved Day 2): delivery ₹30, free at ₹499+, GST 5%.

All arithmetic in integer paise; rupees appear only in *_inr output fields.
"""

from __future__ import annotations

DELIVERY_FEE_PAISE = 3_000        # ₹30
FREE_DELIVERY_ABOVE_PAISE = 49_900  # ₹499
GST_RATE = 0.05
RECONFIRM_ABOVE_PAISE = 200_000   # ₹2,000


def inr(paise: int) -> float:
    return round(paise / 100, 2)


def quote(subtotal_paise: int) -> dict:
    delivery = 0 if subtotal_paise >= FREE_DELIVERY_ABOVE_PAISE else DELIVERY_FEE_PAISE
    tax = round(subtotal_paise * GST_RATE)
    total = subtotal_paise + delivery + tax
    return {
        "subtotal_paise": subtotal_paise,
        "delivery_fee_paise": delivery,
        "tax_paise": tax,
        "total_paise": total,
        "subtotal_inr": inr(subtotal_paise),
        "delivery_fee_inr": inr(delivery),
        "tax_inr": inr(tax),
        "total_inr": inr(total),
    }
