"""Fraud flags kept in Postgres."""

INSERT_FLAG = "INSERT INTO fraud_flags (claim_id) VALUES (%s) ON CONFLICT (claim_id) DO NOTHING"
SELECT_FLAG = "SELECT 1 FROM fraud_flags WHERE claim_id = %s"
SELECT_ALL_FLAGS = "SELECT claim_id FROM fraud_flags"


class PostgresFraudFlags:
    """Claims flagged by the system, on top of the flags already in the sample data.

    Args:
        database: the connection pool (Database).
    """

    def __init__(self, database):
        self._database = database

    def flag(self, claim_id):
        """See FraudFlagStore.flag."""
        with self._database.connection() as connection:
            connection.execute(INSERT_FLAG, (claim_id,))

    def is_flagged(self, claim_id):
        """See FraudFlagStore.is_flagged."""
        with self._database.connection() as connection:
            return connection.execute(SELECT_FLAG, (claim_id,)).fetchone() is not None

    def flagged_ids(self):
        """See FraudFlagStore.flagged_ids."""
        with self._database.connection() as connection:
            return {row[0] for row in connection.execute(SELECT_ALL_FLAGS).fetchall()}
