"""The reorder maths. Same cases as the Node.js calculator, so both apps agree."""
from app.stock import StockLevel, assess


def level(**changes) -> StockLevel:
    base = dict(on_hand=6, reserved=0, incoming=0, reorder_point=10, safety_stock=4, lead_time_days=5, sold_last_14_days=28)
    return StockLevel(**{**base, **changes})


def test_worked_example_from_the_study_guide():
    # 2 a day, 6 left, 5-day lead time: ceil(2 × 12) + 4 − 6 = 22, and 3 days of cover < 5 → CRITICAL
    result = assess(level())
    assert result["avg_daily_sales"] == 2
    assert result["days_of_cover"] == 3
    assert result["severity"] == "CRITICAL"
    assert result["suggested_qty"] == 22


def test_enough_stock_needs_nothing():
    result = assess(level(on_hand=50))
    assert result["severity"] == "OK"
    assert result["suggested_qty"] == 0


def test_incoming_stock_counts_towards_the_position():
    # position = 6 available + 4 incoming = 10: ceil(2 × 12) + 4 − 10 = 18
    assert assess(level(incoming=4))["suggested_qty"] == 18
    # with 10 incoming the position (16) is above the reorder point (10), so nothing is needed
    assert assess(level(incoming=10))["suggested_qty"] == 0


def test_no_recent_sales_means_no_days_of_cover():
    result = assess(level(sold_last_14_days=0))
    assert result["days_of_cover"] is None
    assert result["severity"] == "LOW"
    assert result["suggested_qty"] == 0  # 0 demand + 4 safety − 6 on hand is negative, so nothing


def test_quantity_is_capped_at_three_times_the_reorder_point():
    assert assess(level(sold_last_14_days=1400, reorder_point=10))["suggested_qty"] == 30