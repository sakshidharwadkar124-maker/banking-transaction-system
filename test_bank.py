import tempfile
import unittest
from pathlib import Path

from bank import Bank, money_to_paise


class BankingSystemTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = str(Path(self.temp_dir.name) / "test_bank.db")
        self.bank = Bank(self.db)
        self.bank.create_account("A001", "Alice", "1000")
        self.bank.create_account("B001", "Bob", "500")

    def tearDown(self):
        self.temp_dir.cleanup()

    def balances(self):
        return (
            self.bank.get_account("A001")["balance_paise"],
            self.bank.get_account("B001")["balance_paise"],
        )

    def test_deposit(self):
        self.bank.deposit("A001", money_to_paise("200.50"))
        self.assertEqual(self.bank.get_account("A001")["balance_paise"], 120050)

    def test_withdrawal(self):
        self.bank.withdraw("A001", money_to_paise("100"))
        self.assertEqual(self.bank.get_account("A001")["balance_paise"], 90000)

    def test_successful_transfer(self):
        self.bank.transfer("A001", "B001", money_to_paise("250"))
        self.assertEqual(self.balances(), (75000, 75000))

    def test_insufficient_funds(self):
        with self.assertRaises(ValueError):
            self.bank.transfer("A001", "B001", money_to_paise("5000"))
        self.assertEqual(self.balances(), (100000, 50000))

    def test_receiver_failure_rolls_back_sender_debit(self):
        with self.assertRaises(RuntimeError):
            self.bank.transfer("A001", "B001", money_to_paise("250"),
                              simulate_receiver_failure=True)
        # Both balances must remain unchanged after rollback.
        self.assertEqual(self.balances(), (100000, 50000))

    def test_same_account_transfer_rejected(self):
        with self.assertRaises(ValueError):
            self.bank.transfer("A001", "A001", money_to_paise("50"))
        self.assertEqual(self.balances(), (100000, 50000))


if __name__ == "__main__":
    unittest.main(verbosity=2)
