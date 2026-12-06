
import unittest
from datetime import date, timedelta
from decimal import Decimal

from backend.shared.fees import calculate_payment_status


class TestPaymentStatus(unittest.TestCase):

    def test_paid(self):
        result = calculate_payment_status(
            Decimal("75000"),
            Decimal("75000"),
            date.today() - timedelta(days=5)
        )
        self.assertEqual(result, "Paid")

    def test_partially_paid(self):
        result = calculate_payment_status(
            Decimal("80000"),
            Decimal("40000"),
            date.today() + timedelta(days=10)
        )
        self.assertEqual(result, "Partially Paid")

    def test_overdue(self):
        result = calculate_payment_status(
            Decimal("60000"),
            Decimal("20000"),
            date.today() - timedelta(days=10)
        )
        self.assertEqual(result, "Overdue")

    def test_zero_payment_before_due_date(self):
        result = calculate_payment_status(
            Decimal("85000"),
            Decimal("0"),
            date.today() + timedelta(days=5)
        )
        self.assertEqual(result, "Partially Paid")

    def test_payment_exceeds_fee(self):
        with self.assertRaises(ValueError):
            calculate_payment_status(
                Decimal("50000"),
                Decimal("60000"),
                date.today()
            )

    def test_due_today_is_partially_paid(self):
        result = calculate_payment_status(
            Decimal("50000"),
            Decimal("10000"),
            date(2026, 12, 5),
            current_date=date(2026, 12, 5)
        )
        self.assertEqual(result, "Partially Paid")


if __name__ == "__main__":
    unittest.main()
