"""Request and response shapes. FastAPI validates every request against these and returns 422 if it doesn't fit."""
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    # Identifies one conversation: send the same thread_id again and the agent remembers earlier messages.
    thread_id: str | None = Field(default=None, pattern=r"^[\w-]{1,64}$")


class ChatResponse(BaseModel):
    reply: str
    thread_id: str
    tools_used: list[str]  # tools the agent finished for this message, in order
    pending_approval: dict | None = None  # a reorder waiting for a manager (see POST /approve)
    warnings: list[str] = []  # e.g. numbers in the reply that no tool returned


class ApproveRequest(BaseModel):
    thread_id: str = Field(pattern=r"^[\w-]{1,64}$")
    approved: bool
    note: str | None = Field(default=None, max_length=300)


class HealthResponse(BaseModel):
    status: str
