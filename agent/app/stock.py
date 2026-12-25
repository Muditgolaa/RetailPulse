"""Reorder maths, copied from the Node.js calculator (backend/src/inventory/calculator.ts).
The AI never does these sums: it only reads the results."""
import math
from dataclasses import dataclass

SALES_WINDOW_DAYS = 14
REVIEW_PERIOD_DAYS = 7
MAX_ORDER_MULTIPLE = 3


@dataclass
class StockLevel:
    on_hand: int
    reserved: int
    incoming: int
    reorder_point: int
    safety_stock: int
    lead_time_days: int
    sold_last_14_days: int


def assess(s: StockLevel) -> dict:
    available = s.on_hand - s.reserved
    position = available + s.incoming
    avg_daily_sales = s.sold_last_14_days / SALES_WINDOW_DAYS
    days_of_cover = available / avg_daily_sales if avg_daily_sales > 0 else None
    target_days = s.lead_time_days + REVIEW_PERIOD_DAYS
    needs_reorder = position <= s.reorder_point

    if not needs_reorder:
        severity = "OK"
    elif days_of_cover is not None and days_of_cover < s.lead_time_days:
        severity = "CRITICAL"  # it runs out before a new delivery could arrive
    else:
        severity = "LOW"

    raw = math.ceil(avg_daily_sales * target_days) + s.safety_stock - position if needs_reorder else 0
    suggested = min(max(raw, 0), s.reorder_point * MAX_ORDER_MULTIPLE)  # never negative, capped against bad data

    return {
        "available": available,
        "incoming": s.incoming,
        "reorder_point": s.reorder_point,
        "avg_daily_sales": round(avg_daily_sales, 2),
        "days_of_cover": None if days_of_cover is None else round(days_of_cover, 1),
        "lead_time_days": s.lead_time_days,
        "severity": severity,
        "suggested_qty": suggested,
    }