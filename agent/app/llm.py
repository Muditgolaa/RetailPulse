"""The chat model. Kept behind one function so tests can swap in a fake model."""
from fastapi import Depends, HTTPException
from langchain_core.language_models import BaseChatModel
from langchain_groq import ChatGroq

from app.config import Settings, get_settings


def get_chat_model(settings: Settings = Depends(get_settings)) -> BaseChatModel:
    if settings.groq_api_key is None:
        raise HTTPException(status_code=503, detail="GROQ_API_KEY is not set in agent/.env")
    return ChatGroq(
        model=settings.groq_model,
        api_key=settings.groq_api_key,
        temperature=0.2,
        timeout=settings.groq_timeout_seconds,
        max_retries=1,
        # gpt-oss models think before answering; keep that short so replies stay fast.
        reasoning_effort="low",
    )