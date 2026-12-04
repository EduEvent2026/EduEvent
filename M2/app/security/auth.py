import os
from functools import lru_cache
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.errors import ApiError

bearer = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, timeout=5)


def unauthorized() -> ApiError:
    return ApiError(401, "UNAUTHORIZED", "Wymagany prawidłowy token Bearer", headers={"WWW-Authenticate": "Bearer"})


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict | None:
    if credentials is None:
        return None

    issuer = os.getenv("KEYCLOAK_ISSUER", "http://localhost:8080/realms/eduevent")
    # W kontenerze klucze pobiera się spod innego adresu niż wystawca zapisany w tokenie.
    jwks_url = os.getenv("KEYCLOAK_JWKS_URL", f"{issuer}/protocol/openid-connect/certs")
    client_id = os.getenv("KEYCLOAK_CLIENT_ID", "eduevent-frontend")
    token = credentials.credentials
    try:
        key = jwks_client(jwks_url).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token, key.key, algorithms=["RS256"], issuer=issuer,
            options={"verify_aud": False, "require": ["exp", "sub"]},
        )
        UUID(claims["sub"])
    except jwt.PyJWKClientConnectionError as exc:
        raise ApiError(503, "KEYCLOAK_UNAVAILABLE", "Keycloak jest niedostępny") from exc
    except (jwt.PyJWTError, ValueError) as exc:
        raise unauthorized() from exc

    if claims.get("azp") != client_id:
        raise unauthorized()
    return claims


def require_user(claims: dict | None = Depends(current_user)) -> UUID:
    if claims is None:
        raise unauthorized()
    return UUID(claims["sub"])


def bearer_token(
    _: UUID = Depends(require_user), credentials: HTTPAuthorizationCredentials = Depends(bearer),
) -> str:
    return credentials.credentials


def require_role(role: str):
    def check(claims: dict | None = Depends(current_user)) -> UUID:
        if claims is None:
            raise unauthorized()
        roles = claims.get("realm_access", {}).get("roles", [])
        if role not in {value.lower() for value in roles}:
            raise ApiError(403, "FORBIDDEN", "Brak wymaganej roli")
        return UUID(claims["sub"])

    return check
