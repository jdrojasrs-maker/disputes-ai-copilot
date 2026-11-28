"""The transactions a dispute can be about.

Until the service reads Bank (feature 010), it checks against a few invented transactions. The
routes depend only on the TransactionLookup Protocol, so the real source can replace the sample
without changing them.
"""

from types import MappingProxyType
from typing import Protocol


class TransactionLookup(Protocol):
    async def exists_for_customer(self, transaction_id: str, customer_id: str) -> bool:
        """True only if the transaction exists and belongs to that customer; one boolean on
        purpose.

        "Does not exist" and "belongs to someone else" give the same answer, so a caller cannot
        learn which transaction ids exist. Async because the real source will be a network call.
        """
        ...


# Synthetic data, all invented: transaction id -> the customer it belongs to.
# MappingProxyType is a read-only view: nothing can add or change an entry at run time.
_SAMPLE_TRANSACTIONS = MappingProxyType(
    {
        "TX-1001": "C-100",
        "TX-1002": "C-100",
        "TX-2001": "C-200",
        "TX-3001": "C-300",
    }
)


class SampleTransactionLookup:
    """Answers from the sample data above. Does no I/O."""

    async def exists_for_customer(self, transaction_id: str, customer_id: str) -> bool:
        # An unknown id gives None, which never equals a customer id.
        return _SAMPLE_TRANSACTIONS.get(transaction_id) == customer_id
