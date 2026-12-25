"""Who may approve reorders. A shared key for now; a real system would use manager logins (JWT), like the Node app."""
import secrets

from fastapi import Depends, Header, HTTPException

from app.config import Settings, get_settings


def require_manager(
    x_manager_key: str | None = Header(default=None),  # FastAPI reads the X-Manager-Key header into this
    settings: Settings = Depends(get_settings),
) -> None:
    if settings.manager_api_key is None:
        raise HTTPException(status_code=503, detail="MANAGER_API_KEY is not set, so approvals are switched off")
    # compare_digest takes the same time whether the first or last character is wrong, so the key can't be guessed by timing.
    if x_manager_key is None or not secrets.compare_digest(x_manager_key, settings.manager_api_key.get_secret_value()):
        raise HTTPException(status_code=401, detail="A valid X-Manager-Key header is required")