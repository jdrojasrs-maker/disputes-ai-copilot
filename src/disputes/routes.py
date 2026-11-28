from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Response

from disputes.errors import DisputeNotFoundError, ErrorResponse, InvalidTransitionError
from disputes.intake import IntakeRequest, TransactionNotFoundError, checked_dispute, extract
from disputes.llm import LLMClient
from disputes.llm.factory import build_llm_client
from disputes.models import Dispute, DisputeCreate, DisputeState, TransitionRequest
from disputes.repository import DisputeRepository, InMemoryDisputeRepository
from disputes.transactions import SampleTransactionLookup, TransactionLookup
from disputes.transitions import is_allowed

router = APIRouter()

_repository = InMemoryDisputeRepository()


def get_repository() -> DisputeRepository:
    return _repository


RepositoryDep = Annotated[DisputeRepository, Depends(get_repository)]


@lru_cache
def get_llm_client() -> LLMClient:
    # Built on the first request that needs it, then reused: one client per process. Never at
    # import, because the app, its tests and the image's /health check run without model
    # settings. A configuration error is not cached, so a later request tries again.
    return build_llm_client()


LLMClientDep = Annotated[LLMClient, Depends(get_llm_client)]

_transaction_lookup = SampleTransactionLookup()


def get_transaction_lookup() -> TransactionLookup:
    return _transaction_lookup


TransactionLookupDep = Annotated[TransactionLookup, Depends(get_transaction_lookup)]


def new_dispute(data: DisputeCreate) -> Dispute:
    """Build the record of a new dispute: a fresh id, state open, both times now, no history.

    Every route that creates a dispute goes through here, so they all create it the same way.
    """
    now = datetime.now(UTC)
    return Dispute(
        **data.model_dump(),
        id=uuid4(),
        state=DisputeState.OPEN,
        created_at=now,
        updated_at=now,
        history=[],
    )


_CREATED = {
    "description": "Dispute created in state open",
    "headers": {
        "Location": {
            "description": "Path of the new dispute, /disputes/{id}",
            "schema": {"type": "string"},
        }
    },
}


@router.post(
    "/disputes",
    status_code=201,
    responses={
        201: _CREATED,
        422: {"model": ErrorResponse, "description": "Invalid input; nothing was created"},
    },
)
def create_dispute(
    data: DisputeCreate, response: Response, repository: RepositoryDep
) -> Dispute:
    dispute = new_dispute(data)
    repository.add(dispute)
    response.headers["Location"] = f"/disputes/{dispute.id}"
    return dispute


@router.post(
    "/disputes/intake",
    status_code=201,
    responses={
        201: _CREATED,
        422: {
            "model": ErrorResponse,
            "description": "Invalid body, or the message lacks data, names several "
            "transactions or a transaction that is not the customer's; nothing was created",
        },
        502: {
            "model": ErrorResponse,
            "description": "The model's answer could not be used, or the model provider "
            "failed in a way retrying will not fix; nothing was created",
        },
        503: {
            "model": ErrorResponse,
            "description": "The model provider is rate limiting or unavailable; retryable",
        },
        504: {
            "model": ErrorResponse,
            "description": "The model provider did not answer in time; retryable",
        },
        500: {
            "model": ErrorResponse,
            "description": "The service is not set up to call a language model",
        },
    },
)
async def intake_dispute(
    body: IntakeRequest,
    response: Response,
    repository: RepositoryDep,
    llm: LLMClientDep,
    lookup: TransactionLookupDep,
) -> Dispute:
    # The message is never logged: it is customer text.
    extracted = await extract(llm, body.message)
    # Every check on the model's answer, in the order of the contract (see disputes.intake).
    data = checked_dispute(extracted, body.message)
    # One yes/no answer: the caller cannot tell an unknown transaction from someone else's.
    if not await lookup.exists_for_customer(data.transaction_id, data.customer_id):
        raise TransactionNotFoundError()
    dispute = new_dispute(data)
    repository.add(dispute)
    response.headers["Location"] = f"/disputes/{dispute.id}"
    return dispute


@router.get(
    "/disputes/{dispute_id}",
    responses={
        404: {"model": ErrorResponse, "description": "No dispute with this id"},
        422: {"model": ErrorResponse, "description": "The id is not a valid UUID"},
    },
)
def get_dispute(dispute_id: UUID, repository: RepositoryDep) -> Dispute:
    dispute = repository.get(dispute_id)
    if dispute is None:
        raise DisputeNotFoundError()
    return dispute


@router.post(
    "/disputes/{dispute_id}/transitions",
    responses={
        404: {"model": ErrorResponse, "description": "No dispute with this id"},
        409: {
            "model": ErrorResponse,
            "description": "The move is not allowed from the dispute's state, or the state "
            "changed while the request was being handled; the dispute is unchanged",
        },
        422: {"model": ErrorResponse, "description": "Invalid id or body; nothing changed"},
    },
)
def transition_dispute(
    dispute_id: UUID, body: TransitionRequest, repository: RepositoryDep
) -> Dispute:
    current = repository.get(dispute_id)
    if current is None:
        raise DisputeNotFoundError()
    if not is_allowed(current.state, body.to_state):
        raise InvalidTransitionError(current.state, body.to_state)
    updated = repository.transition(
        dispute_id, current.state, body.to_state, body.note, datetime.now(UTC)
    )
    if updated is None:
        # The state changed after the read above. Say so instead of "not allowed": the move
        # may be allowed from the new state.
        latest = repository.get(dispute_id)
        if latest is None:
            raise DisputeNotFoundError()
        raise InvalidTransitionError(latest.state, body.to_state, state_changed=True)
    return updated
