from django.contrib.auth import authenticate
from ninja import Router, Schema
from ninja.errors import HttpError

from users.auth import jwt_auth
from users.security import create_access_token


router = Router(tags=["Authentication"])


class LoginIn(Schema):
    username: str
    password: str


@router.post("/login")
def login(request, payload: LoginIn):
    user = authenticate(
        username=payload.username,
        password=payload.password,
    )
    if user is None or not user.is_active:
        raise HttpError(401, "Invalid credentials")

    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
    }


@router.get("/me", auth=jwt_auth)
def me(request):
    user = request.auth
    return {
        "id": user.pk,
        "username": user.username,
        "role": user.role,
    }
