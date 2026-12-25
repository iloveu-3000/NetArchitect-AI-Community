"""Do not include credentials or submitted request bodies in error responses."""

import re

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer
from starlette.concurrency import run_in_threadpool

from planner import control

bearer = HTTPBearer(auto_error=False)


def invoke(fn, *args):
    try:
        return fn(*args)
    except control.Rule as error:
        raise HTTPException(error.code, str(error)) from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def credentials(request: Request, auth=Depends(bearer)):
    return invoke(control.identify, request.app.state.control_engine, auth.credentials if auth else "")


async def login(request: Request):
    try:
        data = await request.json()
    except (ValueError, RecursionError):
        raise HTTPException(400, "Invalid sign-in request.") from None
    if not isinstance(data, dict) or not all(
        isinstance(data.get(key), str) and 0 < len(data[key]) <= limit
        for key, limit in [("name", 32), ("password", 128)]
    ):
        raise HTTPException(400, "Check the username and passphrase.")
    if set(data) - {"name", "password", "code"} or not re.fullmatch(
        r"[a-z][a-z0-9_-]{2,31}", data["name"]
    ):
        raise HTTPException(400, "Check the account name and fields.")
    code = data.get("code", "")
    if not isinstance(code, str) or len(code) > 6:
        raise HTTPException(400, "Check your authenticator code.")
    return await run_in_threadpool(
        invoke, control.login, request.app.state.control_engine, data["name"], data["password"], code
    )


def logout(request: Request, user=Depends(credentials), auth=Depends(bearer)):
    invoke(control.logout, request.app.state.control_engine, user, auth.credentials)
    return {"signed_out": True}
