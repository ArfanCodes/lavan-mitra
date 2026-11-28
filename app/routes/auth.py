"""Sign in, sign out and password change for officers, planners, nutrition staff and admins."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app import db, security
from app.schemas import LoginRequest, PasswordChange

router = APIRouter(prefix="/api/auth")


@router.post("/login", dependencies=[Depends(security.rate_limit("login", 10, 60)), Depends(security.same_origin)])
def login(req: LoginRequest, request: Request, response: Response):
    user = security.authenticate(req.username.strip(), req.password)
    if user is None:
        security.audit(None, "login.failed", req.username[:40], request)
        raise HTTPException(status_code=401, detail="Wrong username or password, or the account is locked for 15 minutes after 5 wrong tries.")
    old = request.cookies.get(security.SESSION_COOKIE)
    if old:
        security.destroy_session(request, response)
    csrf = security.create_session(response, user["id"])
    security.audit(user["id"], "login.ok", "", request)
    return {"user": {"username": user["username"], "display_name": user["display_name"], "role": user["role"],
                     "district_id": user["district_id"]}, "csrf_token": csrf}


@router.post("/logout")
def logout(request: Request, response: Response, user: dict = Depends(security.current_user)):
    security.destroy_session(request, response)
    security.audit(user["id"], "logout", "", request)
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    user, csrf = security._session_user(request)
    if user is None:
        return {"user": None}
    return {"user": user, "csrf_token": csrf}


@router.post("/password", dependencies=[Depends(security.rate_limit("pwchange", 5, 300))])
def change_password(req: PasswordChange, request: Request, response: Response, user: dict = Depends(security.current_user)):
    row = db.query_one("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
    if not security.verify_password(row["password_hash"], req.current_password):
        raise HTTPException(status_code=400, detail="Current password is wrong.")
    problem = security.password_problem(req.new_password)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (security.hash_password(req.new_password), user["id"]))
    security.destroy_user_sessions(user["id"])
    csrf = security.create_session(response, user["id"])
    security.audit(user["id"], "password.change", "", request)
    return {"ok": True, "csrf_token": csrf}
