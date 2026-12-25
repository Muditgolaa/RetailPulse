"""Checks around the model: one before it sees a message, one after it answers.
They are a first layer only. The real protection is the design: tools that only read, approval before
any write, and access rules in our code, never in the prompt."""
import re

from fastapi import HTTPException

from app.schemas import ChatRequest

# Common ways people try to override an assistant's rules. A pattern list can't catch everything,
# so it blocks the obvious attempts cheaply, before any model call is spent on them.
INJECTION_PATTERNS = [
    r"\b(ignore|disregard|forget|override)\b.{0,30}\b(instructions?|rules|prompt|guidelines)\b",
    r"\b(reveal|show|print|repeat|leak)\b.{0,30}\b(system prompt|your (instructions|prompt|rules))\b",
    r"\byou are now\b",
    r"\b(developer|god|jailbreak|DAN)\s+mode\b",
    r"\bjailbreak\b",
]
_injection = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)


def looks_like_injection(text: str) -> bool:
    return bool(_injection.search(text))


def checked_request(body: ChatRequest) -> ChatRequest:
    """A dependency, so it runs before the route starts. That matters for streaming: once a stream has
    started, the status code (200) has already been sent and can't be changed to 400."""
    if looks_like_injection(body.message):
        raise HTTPException(status_code=400, detail="This message tries to change the assistant's rules, so it wasn't sent.")
    return body


def _numbers(text: str) -> set[float]:
    """Every number in the text: "₹23,999" → 23999, "DEL01" → 1, "1.5" → 1.5."""
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))}


def unverified_numbers(reply: str, evidence: list[str]) -> list[str]:
    """Numbers in the reply that appear in none of the evidence (tool results and the user's own messages).
    A number the model made up is the most harmful kind of hallucination in a stock assistant."""
    known = set().union(*(_numbers(e) for e in evidence)) if evidence else set()
    return sorted({f"{n:g}" for n in _numbers(reply) - known})
