from fastapi import Depends, HTTPException, status, Query, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.auth.security import decode_access_token

security = HTTPBearer(auto_error=False)

def get_current_user(
    request: Request = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    token: str | None = Query(None),
    db: Session = Depends(get_db)
) -> User:
    """
    FastAPI dependency that extracts the Bearer token from:
    1. Authorization Bearer header
    2. '?token=' query parameter (for direct browser file downloads/print views)
    3. 'access_token' cookie
    validates it, and returns the authenticated User instance.
    """
    raw_token = None
    if credentials and credentials.credentials:
        raw_token = credentials.credentials
    elif token:
        raw_token = token
    elif request and "access_token" in request.cookies:
        raw_token = request.cookies.get("access_token")

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    payload = decode_access_token(raw_token)
    
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    user_email = payload["sub"]
    user = db.query(User).filter(User.email == user_email).first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User associated with token no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    return user
