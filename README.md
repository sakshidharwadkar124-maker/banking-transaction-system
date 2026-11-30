# Banking Transaction System (Python + SQLite)

Educational banking application demonstrating:
- Account creation and account balance
- Deposits and withdrawals
- Account-to-account transfer
- Transaction ID and local timestamp
- Transaction history, including failed transfer attempts
- ACID properties using SQLite transactions
- Rollback when receiver credit is simulated to fail
- Automated test cases using Python `unittest`

> This is a learning/demo application, not production banking software. It does not implement authentication, encryption, KYC, regulatory compliance, distributed transaction protocols, or real payment-network integration.

## Requirements
- Python 3.8+ (SQLite is included with Python)

## Run
```bash
python3 bank.py
```
On first run, it creates `bank.db` and three demo accounts:
- `1001` Sakshi — ₹10,000
- `1002` Rahul — ₹5,000
- `1003` Asha — ₹2,500

## Demo flow
1. Choose `8` to list accounts.
2. Choose `4` to transfer money (example: 1001 -> 1002, ₹200).
3. Choose `6` to check balances.
4. Choose `7` to view transaction history.
5. Choose `5` to simulate a failure after sender debit but before receiver credit.
6. Check balances again: the attempted transfer is rolled back, so neither account balance changes.
7. View history: the failed attempt is recorded as `FAILED`, with the reason.

## Run tests
```bash
python3 -m unittest -v
```

Tests cover:
- Deposit
- Withdrawal
- Successful transfer
- Insufficient funds
- Receiver-credit failure and rollback
- Same-account transfer validation

## Database tables
### `accounts`
Account number, customer name, balance in paise, account creation timestamp.

### `transactions`
Transaction ID, type, sender, receiver, amount, status, timestamp, description and failure reason.

## ACID implementation
- **Atomicity:** transfer updates and successful transaction record are committed together; an exception rolls the transaction back.
- **Consistency:** balance check and `CHECK(balance_paise >= 0)` prevent negative balances; validations prevent invalid transfers.
- **Isolation:** `BEGIN IMMEDIATE` obtains a SQLite write lock before balance changes, reducing conflicting concurrent writes. SQLite serializes writers.
- **Durability:** `commit()` writes the transaction to the persistent SQLite database file.

Money is represented as integer paise (₹1 = 100 paise) to avoid binary floating-point rounding issues.

## GitHub and HCL server workflow
```bash
git init
git add bank.py test_bank.py README.md
git commit -m "Initial banking transaction system"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/banking-transaction-system.git
git push -u origin main
```

Clone on your Linux server:
```bash
git clone https://github.com/YOUR_USERNAME/banking-transaction-system.git
cd banking-transaction-system
python3 bank.py
```

Run tests on the server:
```bash
python3 -m unittest -v
```

SQLite database `bank.db` is generated at runtime. Do not commit real customer or financial data.
