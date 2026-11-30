#!/usr/bin/env python3
"""
Banking Transaction System - educational demo.

Money is stored as integer paise (₹1 = 100 paise) to avoid floating-point errors.
SQLite transactions provide atomicity for transfers.
"""

import sqlite3
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation

DB_NAME = "bank.db"


def money_to_paise(value: str) -> int:
    """Convert user-entered rupees into integer paise."""
    try:
        amount = Decimal(value).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError("Enter a valid amount, e.g. 250 or 250.50")
    if amount <= 0:
        raise ValueError("Amount must be greater than zero.")
    return int(amount * 100)


def format_money(paise: int) -> str:
    return f"₹{paise / 100:,.2f}"


def now_timestamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Bank:
    def __init__(self, db_path=DB_NAME):
        self.db_path = db_path
        self._initialize_db()

    def connect(self):
        con = sqlite3.connect(self.db_path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        return con

    def _initialize_db(self):
        with self.connect() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    account_no TEXT PRIMARY KEY,
                    customer_name TEXT NOT NULL,
                    balance_paise INTEGER NOT NULL DEFAULT 0 CHECK(balance_paise >= 0),
                    created_at TEXT NOT NULL
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS transactions (
                    txn_id TEXT PRIMARY KEY,
                    txn_type TEXT NOT NULL,
                    from_account TEXT,
                    to_account TEXT,
                    amount_paise INTEGER NOT NULL CHECK(amount_paise > 0),
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    description TEXT,
                    failure_reason TEXT,
                    FOREIGN KEY(from_account) REFERENCES accounts(account_no),
                    FOREIGN KEY(to_account) REFERENCES accounts(account_no)
                )
            """)

    def create_account(self, account_no, customer_name, opening_balance="0"):
        opening = 0 if Decimal(opening_balance) == 0 else money_to_paise(opening_balance)
        with self.connect() as con:
            con.execute(
                "INSERT INTO accounts(account_no, customer_name, balance_paise, created_at) VALUES (?, ?, ?, ?)",
                (account_no, customer_name, opening, now_timestamp())
            )
        print(f"Account created. {account_no} | {customer_name} | Balance: {format_money(opening)}")

    def get_account(self, account_no):
        with self.connect() as con:
            row = con.execute("SELECT * FROM accounts WHERE account_no = ?", (account_no,)).fetchone()
        return row

    def list_accounts(self):
        with self.connect() as con:
            rows = con.execute("SELECT * FROM accounts ORDER BY account_no").fetchall()
        return rows

    def _record_transaction(self, txn_type, from_account, to_account, amount, status, description="", failure_reason=None):
        with self.connect() as con:
            con.execute("""
                INSERT INTO transactions
                (txn_id, txn_type, from_account, to_account, amount_paise, status, created_at, description, failure_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (str(uuid.uuid4()), txn_type, from_account, to_account, amount, status,
                  now_timestamp(), description, failure_reason))

    def deposit(self, account_no, amount_paise):
        account = self.get_account(account_no)
        if not account:
            raise ValueError("Account does not exist.")
        txn_id = str(uuid.uuid4())
        timestamp = now_timestamp()

        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("UPDATE accounts SET balance_paise = balance_paise + ? WHERE account_no = ?",
                        (amount_paise, account_no))
            con.execute("""
                INSERT INTO transactions
                (txn_id, txn_type, from_account, to_account, amount_paise, status, created_at, description)
                VALUES (?, 'DEPOSIT', NULL, ?, ?, 'SUCCESS', ?, 'Cash deposit')
            """, (txn_id, account_no, amount_paise, timestamp))
            con.commit()

        print(f"Deposit SUCCESS | Transaction ID: {txn_id} | Amount: {format_money(amount_paise)}")
        print(f"New balance: {format_money(self.get_account(account_no)['balance_paise'])}")

    def withdraw(self, account_no, amount_paise):
        account = self.get_account(account_no)
        if not account:
            raise ValueError("Account does not exist.")
        if account["balance_paise"] < amount_paise:
            raise ValueError("Insufficient balance.")

        txn_id = str(uuid.uuid4())
        timestamp = now_timestamp()
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            # Recheck balance inside the transaction to avoid a race.
            current = con.execute("SELECT balance_paise FROM accounts WHERE account_no = ?", (account_no,)).fetchone()
            if current["balance_paise"] < amount_paise:
                con.rollback()
                raise ValueError("Insufficient balance.")
            con.execute("UPDATE accounts SET balance_paise = balance_paise - ? WHERE account_no = ?",
                        (amount_paise, account_no))
            con.execute("""
                INSERT INTO transactions
                (txn_id, txn_type, from_account, to_account, amount_paise, status, created_at, description)
                VALUES (?, 'WITHDRAWAL', ?, NULL, ?, 'SUCCESS', ?, 'Cash withdrawal')
            """, (txn_id, account_no, amount_paise, timestamp))
            con.commit()

        print(f"Withdrawal SUCCESS | Transaction ID: {txn_id} | Amount: {format_money(amount_paise)}")
        print(f"New balance: {format_money(self.get_account(account_no)['balance_paise'])}")

    def transfer(self, sender, receiver, amount_paise, simulate_receiver_failure=False):
        """Transfer money atomically. Failure simulation tests rollback."""
        txn_id = str(uuid.uuid4())
        timestamp = now_timestamp()

        # Check basic validation before beginning.
        if sender == receiver:
            raise ValueError("Sender and receiver must be different accounts.")
        sender_row = self.get_account(sender)
        receiver_row = self.get_account(receiver)
        if not sender_row:
            raise ValueError("Sender account does not exist.")
        if not receiver_row:
            raise ValueError("Receiver account does not exist.")
        if sender_row["balance_paise"] < amount_paise:
            raise ValueError("Insufficient balance.")

        con = self.connect()
        try:
            con.execute("BEGIN IMMEDIATE")
            # Recheck sender balance while holding the database write lock.
            sender_current = con.execute(
                "SELECT balance_paise FROM accounts WHERE account_no = ?", (sender,)
            ).fetchone()
            if sender_current["balance_paise"] < amount_paise:
                raise ValueError("Insufficient balance.")

            # Step 1: debit sender.
            con.execute("UPDATE accounts SET balance_paise = balance_paise - ? WHERE account_no = ?",
                        (amount_paise, sender))

            # Step 2: simulated failure between debit and credit.
            if simulate_receiver_failure:
                raise RuntimeError("SIMULATED FAILURE: receiver credit service unavailable.")

            # Step 3: credit receiver.
            con.execute("UPDATE accounts SET balance_paise = balance_paise + ? WHERE account_no = ?",
                        (amount_paise, receiver))

            # Step 4: store successful transaction and commit all changes.
            con.execute("""
                INSERT INTO transactions
                (txn_id, txn_type, from_account, to_account, amount_paise, status, created_at, description)
                VALUES (?, 'TRANSFER', ?, ?, ?, 'SUCCESS', ?, 'Account-to-account transfer')
            """, (txn_id, sender, receiver, amount_paise, timestamp))
            con.commit()
            print(f"Transfer SUCCESS | Transaction ID: {txn_id}")
            print(f"From {sender} -> To {receiver} | Amount: {format_money(amount_paise)}")
            print(f"Sender balance: {format_money(self.get_account(sender)['balance_paise'])}")
            print(f"Receiver balance: {format_money(self.get_account(receiver)['balance_paise'])}")
            return txn_id

        except Exception as exc:
            con.rollback()  # Undo debit if credit/recording fails.
            reason = str(exc)
            # Persist a FAILED attempt separately, after rolling back money changes.
            try:
                self._record_transaction("TRANSFER", sender, receiver, amount_paise,
                                         "FAILED", "Transfer attempt", reason)
            except sqlite3.IntegrityError:
                # If an account is invalid, the failure record may not satisfy FK rules.
                pass
            print(f"Transfer FAILED | {reason}")
            print("Rollback completed: no money was deducted from the sender.")
            print(f"Sender balance: {format_money(self.get_account(sender)['balance_paise'])}")
            print(f"Receiver balance: {format_money(self.get_account(receiver)['balance_paise'])}")
            raise
        finally:
            con.close()

    def show_balance(self, account_no):
        account = self.get_account(account_no)
        if not account:
            raise ValueError("Account does not exist.")
        print(f"{account['customer_name']} | Account: {account_no} | Balance: {format_money(account['balance_paise'])}")

    def history(self, account_no):
        if not self.get_account(account_no):
            raise ValueError("Account does not exist.")
        with self.connect() as con:
            rows = con.execute("""
                SELECT * FROM transactions
                WHERE from_account = ? OR to_account = ?
                ORDER BY created_at DESC
            """, (account_no, account_no)).fetchall()
        if not rows:
            print("No transactions found.")
            return
        print("\\n--- Transaction History ---")
        for row in rows:
            print(f"Time: {row['created_at']} | ID: {row['txn_id']}")
            print(f"Type: {row['txn_type']} | Status: {row['status']} | Amount: {format_money(row['amount_paise'])}")
            print(f"From: {row['from_account'] or '-'} | To: {row['to_account'] or '-'}")
            if row["failure_reason"]:
                print(f"Failure reason: {row['failure_reason']}")
            print("-" * 70)

    def seed_demo_accounts(self):
        """Create demo accounts only when the database is empty."""
        if self.list_accounts():
            return
        self.create_account("1001", "Sakshi", "10000")
        self.create_account("1002", "Rahul", "5000")
        self.create_account("1003", "Asha", "2500")


def menu():
    bank = Bank()
    bank.seed_demo_accounts()
    while True:
        print("\\n========== BANKING TRANSACTION SYSTEM ==========")
        print("1. Create account")
        print("2. Deposit")
        print("3. Withdraw")
        print("4. Transfer money")
        print("5. Transfer with simulated receiver failure (ACID demo)")
        print("6. Check balance")
        print("7. Transaction history")
        print("8. List accounts")
        print("0. Exit")
        choice = input("Choose an option: ").strip()

        try:
            if choice == "1":
                acc = input("New account number: ").strip()
                name = input("Customer name: ").strip()
                opening = input("Opening balance (₹): ").strip() or "0"
                bank.create_account(acc, name, opening)
            elif choice == "2":
                acc = input("Account number: ").strip()
                amount = money_to_paise(input("Deposit amount (₹): "))
                bank.deposit(acc, amount)
            elif choice == "3":
                acc = input("Account number: ").strip()
                amount = money_to_paise(input("Withdrawal amount (₹): "))
                bank.withdraw(acc, amount)
            elif choice == "4":
                sender = input("Sender account: ").strip()
                receiver = input("Receiver account: ").strip()
                amount = money_to_paise(input("Transfer amount (₹): "))
                bank.transfer(sender, receiver, amount)
            elif choice == "5":
                sender = input("Sender account: ").strip()
                receiver = input("Receiver account: ").strip()
                amount = money_to_paise(input("Transfer amount (₹): "))
                bank.transfer(sender, receiver, amount, simulate_receiver_failure=True)
            elif choice == "6":
                bank.show_balance(input("Account number: ").strip())
            elif choice == "7":
                bank.history(input("Account number: ").strip())
            elif choice == "8":
                print("\\n--- Accounts ---")
                for row in bank.list_accounts():
                    print(f"{row['account_no']} | {row['customer_name']} | {format_money(row['balance_paise'])}")
            elif choice == "0":
                print("Thank you. Exiting.")
                break
            else:
                print("Invalid choice. Please choose again.")
        except (ValueError, sqlite3.Error) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    menu()
