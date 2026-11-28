from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from disputes.intake import (
    AmbiguousMessageError,
    MissingFieldsError,
    TransactionNotFoundError,
    UnreliableModelAnswerError,
)
from disputes.llm import (
    LLMAuthenticationError,
    LLMBadRequestError,
    LLMConfigurationError,
    LLMError,
    LLMProviderUnavailableError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from disputes.models import DisputeState


class DisputeNotFoundError(Exception):
    """Raised when a dispute id has no matching dispute."""


class InvalidTransitionError(Exception):
    """Raised when a dispute cannot move to the requested state.

    `from_state` is the state the dispute is in. With `state_changed` the dispute moved
    after the caller read it, so the move may be allowed from the new state.
    """

    def __init__(
        self,
        from_state: DisputeState,
        to_state: DisputeState,
        state_changed: bool = False,
    ) -> None:
        super().__init__(from_state, to_state)
        self.from_state = from_state
        self.to_state = to_state
        self.state_changed = state_changed


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail]


class ErrorResponse(BaseModel):
    error: ErrorBody


def _field_name(error: dict) -> str:
    """Drop the leading 'body' or 'path' part; use 'body' if nothing is left.

    Malformed JSON is reported with the character position as location, so it is
    mapped to 'body' directly.
    """
    if error["type"] == "json_invalid":
        return "body"
    location = error["loc"]
    parts = [str(part) for part in location if part not in ("body", "path", "query")]
    return ".".join(parts) if parts else "body"


async def validation_error_handler(request: Request, exc: RequestValidationError):
    details = [
        ErrorDetail(field=_field_name(error), message=error["msg"])
        for error in exc.errors()
    ]
    body = ErrorResponse(
        error=ErrorBody(
            code="validation_error",
            message="Request validation failed",
            details=details,
        )
    )
    return JSONResponse(status_code=422, content=body.model_dump())


async def not_found_handler(request: Request, exc: DisputeNotFoundError):
    body = ErrorResponse(
        error=ErrorBody(code="not_found", message="Dispute not found", details=[])
    )
    return JSONResponse(status_code=404, content=body.model_dump())


async def invalid_transition_handler(request: Request, exc: InvalidTransitionError):
    if exc.state_changed:
        message = (
            f"The dispute changed to {exc.from_state.value} while this request was being "
            "handled; read it again and retry if the move is still wanted"
        )
    else:
        message = f"Cannot change state from {exc.from_state.value} to {exc.to_state.value}"
    body = ErrorResponse(
        error=ErrorBody(code="invalid_transition", message=message, details=[])
    )
    return JSONResponse(status_code=409, content=body.model_dump())


async def missing_fields_handler(request: Request, exc: MissingFieldsError):
    # Fixed text only: the names come from the service's own list, never from the message.
    body = ErrorResponse(
        error=ErrorBody(
            code="missing_fields",
            message="The message does not state every required field",
            details=[
                ErrorDetail(field=field, message="Not stated in the message")
                for field in exc.fields
            ],
        )
    )
    return JSONResponse(status_code=422, content=body.model_dump())


async def transaction_not_found_handler(request: Request, exc: TransactionNotFoundError):
    # The same body whether the transaction does not exist or belongs to another customer.
    body = ErrorResponse(
        error=ErrorBody(
            code="transaction_not_found",
            message="Transaction not found for this customer",
            details=[],
        )
    )
    return JSONResponse(status_code=422, content=body.model_dump())


async def unreliable_model_answer_handler(request: Request, exc: UnreliableModelAnswerError):
    # 502: the failure is upstream (the model), not in the caller's input. The text never says
    # which value failed, and never repeats the message or the model's answer.
    body = ErrorResponse(
        error=ErrorBody(
            code="unreliable_model_answer",
            message="The model's answer could not be used; nothing was created",
            details=[],
        )
    )
    return JSONResponse(status_code=502, content=body.model_dump())


async def ambiguous_message_handler(request: Request, exc: AmbiguousMessageError):
    body = ErrorResponse(
        error=ErrorBody(
            code="ambiguous_message",
            message="The message names more than one transaction; send one per message",
            details=[],
        )
    )
    return JSONResponse(status_code=422, content=body.model_dump())


# Provider failures (contract table). 502: the provider failed and retrying will not help.
# 503 and 504: retryable, the statuses clients already retry. 429 is avoided on purpose: the
# limit is the service's own quota with the provider, not the caller calling too often.
LLM_ERRORS: dict[type[LLMError], tuple[int, str]] = {
    LLMAuthenticationError: (502, "llm_authentication_error"),
    LLMBadRequestError: (502, "llm_bad_request"),
    LLMRateLimitError: (503, "llm_rate_limited"),
    LLMProviderUnavailableError: (503, "llm_unavailable"),
    LLMTimeoutError: (504, "llm_timeout"),
}


async def llm_error_handler(request: Request, exc: LLMError):
    # Registered for LLMError, so it receives every subclass too; type(exc) picks the row.
    status, code = LLM_ERRORS.get(type(exc), (502, "llm_error"))
    # Fixed text only: the exception's own message may hold the provider's words.
    message = "The model provider failed; nothing was created"
    if exc.retryable:
        message += ". Retrying later may work"
    body = ErrorResponse(error=ErrorBody(code=code, message=message, details=[]))
    return JSONResponse(status_code=status, content=body.model_dump())


async def llm_not_configured_handler(request: Request, exc: LLMConfigurationError):
    # A setup mistake of the service, not of the caller. The text names no setting: the
    # exception's message does, and that is for whoever runs the service, not for the API.
    body = ErrorResponse(
        error=ErrorBody(
            code="llm_not_configured",
            message="The service is not set up to call a language model",
            details=[],
        )
    )
    return JSONResponse(status_code=500, content=body.model_dump())


HTTP_ERROR_CODES = {404: "not_found", 405: "method_not_allowed"}


async def http_error_handler(request: Request, exc: StarletteHTTPException):
    """Wrap the framework's own HTTP errors (unknown route, wrong method)."""
    body = ErrorResponse(
        error=ErrorBody(
            code=HTTP_ERROR_CODES.get(exc.status_code, "http_error"),
            message=str(exc.detail),
            details=[],
        )
    )
    return JSONResponse(
        status_code=exc.status_code, content=body.model_dump(), headers=exc.headers
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(DisputeNotFoundError, not_found_handler)
    app.add_exception_handler(InvalidTransitionError, invalid_transition_handler)
    app.add_exception_handler(MissingFieldsError, missing_fields_handler)
    app.add_exception_handler(TransactionNotFoundError, transaction_not_found_handler)
    app.add_exception_handler(UnreliableModelAnswerError, unreliable_model_answer_handler)
    app.add_exception_handler(AmbiguousMessageError, ambiguous_message_handler)
    app.add_exception_handler(LLMError, llm_error_handler)
    app.add_exception_handler(LLMConfigurationError, llm_not_configured_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
