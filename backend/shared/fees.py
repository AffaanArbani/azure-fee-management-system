
from datetime import date
from decimal import Decimal
from typing import Optional


def calculate_payment_status(
    total_fee: Decimal,
    paid_amount: Decimal,
    due_date: date,
    current_date: Optional[date] = None
) -> str:
    """
    Calculate student payment status.

    Rules:
    - Paid: Outstanding balance is zero.
    - Overdue: Outstanding balance exists and due date has passed.
    - Partially Paid: Outstanding balance exists and due date
      is today or in the future.

    current_date can be injected for consistent testing.
    """

    if total_fee < 0 or paid_amount < 0:
        raise ValueError("Fee amounts cannot be negative.")

    if paid_amount > total_fee:
        raise ValueError("Paid amount cannot exceed total fee.")

    if due_date is None:
        raise ValueError("Due date is required.")

    if current_date is None:
        current_date = date.today()

    balance = total_fee - paid_amount

    if balance == 0:
        return "Paid"

    if due_date < current_date:
        return "Overdue"

    return "Partially Paid"
