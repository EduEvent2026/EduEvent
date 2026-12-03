import os
from functools import lru_cache
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def jwks_client(issuer: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{issuer}/protocol/openid-connect/certs", timeout=5)


def unauthorized() -> HTTPException:
    return HTTPException(401, "Wymagany prawidłowy token Bearer", headers={"WWW-Authenticate": "Bearer"})


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict | None:
    if credentials is None:
        return None

    issuer = os.getenv("KEYCLOAK_ISSUER", "http://localhost:8080/realms/eduevent")
    client_id = os.getenv("KEYCLOAK_CLIENT_ID", "eduevent-frontend")
    token = credentials.credentials
    try:
        key = jwks_client(issuer).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token, key.key, algorithms=["RS256"], issuer=issuer,
            options={"verify_aud": False, "require": ["exp", "sub"]},
        )
        UUID(claims["sub"])
    except jwt.PyJWKClientConnectionError as exc:
        raise HTTPException(503, "Keycloak jest niedostępny") from exc
    except (jwt.PyJWTError, ValueError) as exc:
        raise unauthorized() from exc

    if claims.get("azp") != client_id:
        raise unauthorized()
    return claims


def require_user(claims: dict | None = Depends(current_user)) -> UUID:
    if claims is None:
        raise unauthorized()
    return UUID(claims["sub"])


def require_role(role: str):
    def check(claims: dict | None = Depends(current_user)) -> UUID:
        if claims is None:
            raise unauthorized()
        roles = claims.get("realm_access", {}).get("roles", [])
        if role not in {value.lower() for value in roles}:
            raise HTTPException(403, "Brak wymaganej roli")
        return UUID(claims["sub"])

    return check
