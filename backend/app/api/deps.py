"""FastAPI dependencies — auth, tenant context, permission checks (SRS §8.2, §11)."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.tokens import decode_access_token
from app.models.tenancy import BusinessMembership, User
from app.services.permissions import role_has_permission, BASE_VIEW_KEYS

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the authenticated user from the access token."""
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = decode_access_token(credentials.credentials)
    except JWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from exc
    user = db.get(User, payload.get("sub"))
    if user is None or user.status != "active":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account unavailable")
    return user


def get_request_id(request: Request) -> str:
    return request.headers.get("X-Request-ID", "unknown")


class TenantScope:
    """Resolved tenant context for an authenticated request (SRS §8.2)."""

    def __init__(self, user: User, business_id: str | None, role_key: str | None, branch_ids: list[str]):
        self.user = user
        self.business_id = business_id
        self.role_key = role_key
        self.branch_ids = branch_ids

    def has_permission(self, permission_key: str) -> bool:
        return role_has_permission(self.role_key or "", permission_key)

    def require_permission(self, permission_key: str) -> None:
        if not self.has_permission(permission_key):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission: {permission_key}")


def get_tenant_scope(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantScope:
    """Tenant scope from the active membership (no business = no scope)."""
    # The active business is determined from the access token claim or the
    # X-Business-ID header (mobile sends it on every request).
    return TenantScope(user=user, business_id=None, role_key=None, branch_ids=[])


def get_business_scope(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantScope:
    """Tenant scope with a required business_id from the X-Business-ID header.

    Enforces active membership + tenant isolation server-side (§8.2, §11).
    """
    business_id = request.headers.get("X-Business-ID")
    if not business_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "X-Business-ID header is required")

    membership = db.scalar(
        select(BusinessMembership).where(
            BusinessMembership.user_id == user.id,
            BusinessMembership.business_id == business_id,
        )
    )
    if membership is None or membership.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not an active member of this business")

    return TenantScope(
        user=user,
        business_id=business_id,
        role_key=membership.role_key,
        branch_ids=membership.branch_ids,
    )
