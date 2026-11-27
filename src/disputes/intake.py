"""Dispute intake from free text: the types between the request, the model and the checks."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from disputes.models import Reason


class IntakeRequest(BaseModel):
    """The body of POST /disputes/intake."""

    model_config = ConfigDict(extra="forbid")

    # Same maximum as Dispute.description: the message becomes the description, so it must fit.
    message: str = Field(min_length=1, max_length=1000)

    @field_validator("message")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        # Rejected, not turned into None: a blank message states nothing to dispute. Any other
        # message is returned exactly as sent (not trimmed), because it becomes the description.
        if not value.strip():
            raise ValueError("must not be blank")
        return value


class ExtractedDispute(BaseModel):
    """What the model says the message states. Never stored or returned.

    Every field is optional: absent means the message does not state it, and the route reports
    it as missing data. If a field were required here, an honest "not stated" from the model
    would fail validation and look like a broken answer instead.
    """

    # This is the model's answer, not a client's request: an extra field is ignored, not an
    # error. The values that matter are checked later, against the message and DisputeCreate.
    model_config = ConfigDict(extra="ignore")

    transaction_ids: list[str] = Field(default_factory=list)
    customer_id: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    reason: Reason | None = None


# Domain errors. Each one has fixed text and takes no text from outside, so neither the customer's
# message nor the model's answer can end up in an error, a traceback or a log.


class UnreliableModelAnswerError(Exception):
    """The model's answer cannot be used: bad shape, cut off, or a value the message does not
    contain. It says nothing about which value failed, on purpose."""

    def __init__(self) -> None:
        super().__init__("The model's answer could not be used")


class AmbiguousMessageError(Exception):
    """The message names more than one transaction; a dispute is about exactly one."""

    def __init__(self) -> None:
        super().__init__("The message names more than one transaction")


class MissingFieldsError(Exception):
    """The message does not state one or more required fields. `fields` holds their names."""

    def __init__(self, fields: list[str]) -> None:
        super().__init__("The message does not state every required field")
        self.fields = fields


class TransactionNotFoundError(Exception):
    """The transaction does not exist or belongs to another customer; deliberately one error."""

    def __init__(self) -> None:
        super().__init__("Transaction not found for this customer")
