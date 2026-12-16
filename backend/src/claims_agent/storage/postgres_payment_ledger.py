"""PaymentLedger kept in Postgres."""
from claims_agent.claims.payment_ledger import AlreadyPaidError, PaymentRecord

INSERT_PAYMENT = ("INSERT INTO payments (claim_id, amount, approved_by, issued_by, issued_at) VALUES (%s, %s, %s, %s, %s::timestamp) "
                  "ON CONFLICT (claim_id) DO NOTHING")
SELECT_PAYMENT = "SELECT claim_id, amount, approved_by, issued_by, issued_at FROM payments WHERE claim_id = %s"
SELECT_ALL_PAYMENTS = "SELECT claim_id, amount, approved_by, issued_by, issued_at FROM payments ORDER BY claim_id"


class PostgresPaymentLedger:
    """One payment per claim; the primary key decides when two requests race.

    Args:
        database: the connection pool (Database).
    """

    def __init__(self, database):
        self._database = database

    def issue(self, record):
        """See PaymentLedger.issue."""
        with self._database.connection() as connection:
            inserted = connection.execute(INSERT_PAYMENT, (record.claim_id, record.amount, record.approved_by,
                                                           record.issued_by, record.issued_at)).rowcount
        if inserted == 0:
            raise AlreadyPaidError(f"{record.claim_id} is already paid")

    def payment_for(self, claim_id):
        """See PaymentLedger.payment_for."""
        with self._database.connection() as connection:
            row = connection.execute(SELECT_PAYMENT, (claim_id,)).fetchone()
        return None if row is None else _to_payment(row)

    def all_payments(self):
        """See PaymentLedger.all_payments."""
        with self._database.connection() as connection:
            return [_to_payment(row) for row in connection.execute(SELECT_ALL_PAYMENTS).fetchall()]


def _to_payment(row):
    """Turn a payments row into a PaymentRecord.

    Args:
        row: claim_id, amount, approved_by, issued_by, issued_at (tuple).
    Returns:
        PaymentRecord: with the time as an ISO string.
    """
    return PaymentRecord(row[0], row[1], row[2], row[3], row[4].isoformat())
