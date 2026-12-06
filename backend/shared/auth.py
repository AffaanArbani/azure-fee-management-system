
import logging
import os

import jwt
from jwt import PyJWKClient

logger = logging.getLogger(__name__)

# Reuse the JWKS client across Function invocations.
_jwks_client = None


class AuthenticationError(Exception):
    """Raised when an Entra access token is invalid."""
    pass


class AuthorizationError(Exception):
    """Raised when the authenticated user lacks permission."""
    pass


def validate_access_token(auth_header: str) -> dict:
    """
    Validate a Microsoft Entra ID access token.

    Checks signature, issuer, audience, expiry, tenant and scope.
    Returns verified identity claims.
    """

    global _jwks_client

    if not auth_header or not auth_header.startswith("Bearer "):
        raise AuthenticationError("Bearer access token is required.")

    token = auth_header.split(" ", 1)[1].strip()

    if not token:
        raise AuthenticationError("Access token is missing.")

    tenant_id = os.getenv("ENTRA_TENANT_ID")
    api_client_id = os.getenv("ENTRA_API_CLIENT_ID")

    if not tenant_id or not api_client_id:
        logger.error("Entra ID configuration is missing.")
        raise RuntimeError("Entra ID authentication is not configured.")

    issuer = f"https://sts.windows.net/{tenant_id}/"

    jwks_url = (
        f"https://login.microsoftonline.com/{tenant_id}"
        "/discovery/v2.0/keys"
    )

    expected_audience = f"api://{api_client_id}"

    try:
        if _jwks_client is None:
            _jwks_client = PyJWKClient(jwks_url)

        signing_key = _jwks_client.get_signing_key_from_jwt(token)

        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=expected_audience,
            issuer=issuer,
            options={
                "require": [
                    "exp",
                    "iat",
                    "nbf",
                    "iss",
                    "aud",
                    "tid",
                    "oid"
                ]
            }
        )

    except jwt.PyJWKClientError as exc:
        logger.warning("Unable to retrieve Entra signing key.")
        raise AuthenticationError(
            "Unable to validate access token signing key."
        ) from exc

    except jwt.PyJWTError as exc:
        logger.warning("Entra access token validation failed.")
        raise AuthenticationError(
            "Invalid or expired access token."
        ) from exc

    if claims.get("tid") != tenant_id:
        raise AuthenticationError(
            "Access token belongs to an unauthorized tenant."
        )

    scopes = claims.get("scp", "")

    if not isinstance(scopes, str):
        raise AuthorizationError("Invalid delegated scope claim.")

    granted_scopes = set(scopes.split())

    if "access_as_user" not in granted_scopes:
        raise AuthorizationError(
            "Required API delegated permission is missing."
        )

    roles = claims.get("roles", [])

    if not isinstance(roles, list):
        raise AuthorizationError("Invalid application role claim.")

    return {
        "object_id": claims.get("oid"),
        "tenant_id": claims.get("tid"),
        "roles": roles,
        "scopes": list(granted_scopes),
        "claims": claims
    }


def validate_student_token(auth_header: str) -> dict:
    """Require a valid Entra token with the Student app role."""

    identity = validate_access_token(auth_header)

    if "Student" not in identity["roles"]:
        raise AuthorizationError("Student role is required.")

    return identity


def validate_admin_token(auth_header: str) -> dict:
    """Require a valid Entra token with an administrator app role."""

    identity = validate_access_token(auth_header)

    allowed_roles = {"FeeAdmin", "SuperAdmin"}

    if not allowed_roles.intersection(identity["roles"]):
        raise AuthorizationError("Administrator role is required.")

    claims = identity["claims"]

    email = (
        claims.get("email")
        or claims.get("preferred_username")
        or claims.get("upn")
    )

    if not email or not email.strip():
        raise AuthenticationError(
            "Verified token does not contain an email identity."
        )

    identity["email"] = email.strip().lower()

    return identity
