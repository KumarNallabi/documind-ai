from uuid import uuid4

from fastapi import APIRouter, HTTPException
from passlib.context import CryptContext
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import create_session_token

router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)

pwd = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


# -------------------------
# Register
# -------------------------

@router.post("/register")
async def register(data: RegisterRequest):

    db = get_db()

    existing = await db.users.find_one({
        "email": data.email
    })

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Email already exists"
        )

    user = {
        "user_id": str(uuid4()),
        "name": data.name,
        "email": data.email,
        "password": pwd.hash(data.password)
    }

    await db.users.insert_one(user)

    token = create_session_token(
        user["user_id"],
        user["email"]
    )

    return {
        "message": "Registration successful",
        "token": token,
        "user": {
            "user_id": user["user_id"],
            "name": user["name"],
            "email": user["email"]
        }
    }


# -------------------------
# Login
# -------------------------

@router.post("/login")
async def login(data: LoginRequest):

    db = get_db()

    user = await db.users.find_one({
        "email": data.email
    })

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not pwd.verify(data.password, user["password"]):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    token = create_session_token(
        user["user_id"],
        user["email"]
    )

    return {
        "message": "Login successful",
        "token": token,
        "user": {
            "user_id": user["user_id"],
            "name": user["name"],
            "email": user["email"]
        }
    }