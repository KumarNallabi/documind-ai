"""
Issues and verifies short-lived JWT session tokens for the SPA frontend.
These are separate from the OAuth access tokens for GitHub/Slack/Atlassian,
which are stored server-side (encrypted-at-rest in Mongo) and never sent to
the browser.
"""
from datetime import datetime, timedelta, timezone

from jose import jwt, JWTError
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.core.config import get_settings

settings = get_settings()
bearer_scheme = HTTPBearer()


def create_session_token(user_id: str, email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {"sub": user_id, "email": email, "exp": expire}
    return jwt.encode(payload, settings.APP_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


# def decode_session_token(token: str) -> dict:
#     try:
#         return jwt.decode(token, settings.APP_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
#     except JWTError:
#         raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")

def decode_session_token(token: str) -> dict:
    print("========== JWT DEBUG ==========")
    print("Incoming Token:", token)

    try:
        payload = jwt.decode(
            token,
            settings.APP_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )

        print("Decoded Payload:", payload)
        print("===============================")
        return payload

    except JWTError as e:
        print("JWT ERROR:", e)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session"
        )
async def get_current_user(creds: HTTPAuthorizationCredentials = Depends(bearer_scheme)) -> dict:
    payload = decode_session_token(creds.credentials)
    return {"user_id": payload["sub"], "email": payload["email"]}
