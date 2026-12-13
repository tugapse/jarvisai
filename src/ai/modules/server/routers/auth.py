"""
/api/v1/auth/*: pair a device, check it, list and revoke devices.

``require_device`` is the FastAPI dependency every protected route uses.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from ai.modules.server.services.auth import (CLIENT_HEADER, COOKIE_NAME, DEVICE_TTL, LOCAL_BROWSER_ID,
                                             AuthError, AuthService)
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The localization key to look up.
        **kwargs: Additional arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.routers.auth.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/auth")


class PairStart(BaseModel):
    """
    Represents the payload for starting a device pairing process.

    Attributes:
        device_name: The desired name for the device.
    """
    device_name: str = ""


class PairFinish(BaseModel):
    """
    Represents the payload for finishing a device pairing process.

    Attributes:
        pairing_id: The unique identifier for the pairing session.
        code: The 6-digit code provided by the server.
        return_token: If True, the authentication token is returned in the response body instead of being set as a cookie.
    """
    pairing_id: str
    code: str
    # CLI clients have no cookie jar: they get the token once in the body and send it as Bearer.
    return_token: bool = False


def _auth(request: Request) -> AuthService:
    """
    Retrieves the AuthService instance from the request state.

    Args:
        request: The incoming FastAPI Request object.

    Returns:
        The configured AuthService instance.

    Raises:
        HTTPException: If the authentication service is not configured on the application state.
    """
    service = getattr(request.app.state, "auth", None)
    if service is None:
        raise HTTPException(status_code=503, detail=_t("error.authentication_not_configured"))
    return service


def _ip(request: Request) -> str:
    """
    Extracts the client's IP address from the request.

    Args:
        request: The incoming FastAPI Request object.

    Returns:
        The client's host IP address, or an empty string if not available.
    """
    return request.client.host if request.client else ""


def require_device(request: Request) -> dict:
    """
    Dependency: Authenticates the requesting device.

    This function verifies the device's identity using cookies, headers, and IP address.

    Args:
        request: The incoming FastAPI Request object.

    Returns:
        A dictionary representing the authenticated device.

    Raises:
        HTTPException: If authentication fails (e.g., 401, 403, 429).
    """
    auth = _auth(request)
    ip = _ip(request)
    try:
        device = auth.authenticate(
            ip=ip, method=request.method, cookie=request.cookies.get(COOKIE_NAME),
            authorization=request.headers.get("authorization"),
            client_header=request.headers.get(CLIENT_HEADER),
            local=auth.is_local_request(ip, request.headers.get("host"), request.headers))
    except AuthError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    request.state.device = device
    return device


def _public(device: dict) -> dict:
    """
    Constructs a public representation of the device information.

    Args:
        device: The full device dictionary returned by the authentication service.

    Returns:
        A dictionary containing essential, non-sensitive device details.
    """
    body = {"device_id": device["device_id"], "name": device["name"], "expires_at": device["expires_at"]}
    if device.get("local"):
        body["local"] = True   # a browser on the server's machine: nothing to pair or unpair
    return body


@router.post("/pair/start")
async def pair_start(payload: PairStart, request: Request):
    """
    Starts a device pairing session.

    The server prints a 6-digit code in its terminal, which is valid for 2 minutes.

    Args:
        payload: The PairStart model containing the desired device name.
        request: The incoming FastAPI Request object.

    Returns:
        The result from the pairing start service call.

    Raises:
        HTTPException: If the pairing start fails due to an authentication error.
    """
    try:
        return _auth(request).start_pairing(payload.device_name, _ip(request))
    except AuthError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.post("/pair/finish")
async def pair_finish(payload: PairFinish, request: Request, response: Response):
    """
    Completes the device pairing process using a code.

    On success, this sets the HttpOnly session cookie on the response. If return_token is True,
    the token is returned in the body instead.

    Args:
        payload: The PairFinish model containing the pairing ID and code.
        request: The incoming FastAPI Request object.
        response: The FastAPI Response object used to set cookies.

    Returns:
        A dictionary containing the public device information and optionally the token.

    Raises:
        HTTPException: If the pairing finish fails due to an authentication error.
    """
    try:
        token, device = _auth(request).finish_pairing(payload.pairing_id, payload.code, _ip(request))
    except AuthError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    response.set_cookie(COOKIE_NAME, token, max_age=DEVICE_TTL, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", path="/api")
    body = _public(device)
    if payload.return_token:
        body["token"] = token
    return body


@router.get("/me")
async def me(device: dict = Depends(require_device)):
    """
    Retrieves information about the currently authenticated device.

    If the device is local (running on the server machine), this endpoint confirms its status.
    A 401 Unauthorized response is returned if the device is not paired.

    Args:
        device: The authenticated device dictionary provided by the require_device dependency.

    Returns:
        A dictionary containing the public details of the device.
    """
    return _public(device)


@router.post("/logout")
async def logout(request: Request, response: Response, device: dict = Depends(require_device)):
    """
    Revokes the current device's session and clears its associated cookie.

    If the device is the local browser instance, no revocation occurs as it is always trusted.

    Args:
        request: The incoming FastAPI Request object.
        response: The FastAPI Response object used to delete the cookie.
        device: The authenticated device dictionary provided by the require_device dependency.

    Returns:
        A dictionary indicating the logout status ("local" or "logged_out").
    """
    response.delete_cookie(COOKIE_NAME, path="/api")
    if device["device_id"] == LOCAL_BROWSER_ID:
        return {"status": "local"}   # this machine is always trusted: nothing to revoke
    _auth(request).revoke(device["device_id"], by=device["device_id"], ip=_ip(request))
    return {"status": "logged_out"}


@router.get("/devices")
async def devices(request: Request, device: dict = Depends(require_device)):
    """
    Lists all devices associated with the currently authenticated device.

    Args:
        request: The incoming FastAPI Request object.
        device: The authenticated device dictionary provided by the require_device dependency.

    Returns:
        The list of associated devices returned by the authentication service.
    """
    return _auth(request).list_devices(current_id=device["device_id"])


@router.delete("/devices/{device_id}")
async def revoke(device_id: str, request: Request, device: dict = Depends(require_device)):
    """
    Revokes a specific device by its ID.

    Args:
        device_id: The ID of the device to revoke.
        request: The incoming FastAPI Request object.
        device: The authenticated device dictionary provided by the require_device dependency.

    Returns:
        A dictionary confirming the revocation status.

    Raises:
        HTTPException: If the revocation fails due to an authentication error.
    """
    try:
        _auth(request).revoke(device_id, by=device["device_id"], ip=_ip(request))
    except AuthError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    return {"status": "revoked"}