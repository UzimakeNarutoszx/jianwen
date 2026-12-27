"""见闻 ↔ 拙政同机双向账号互通工具（仅限 127.0.0.1 + 共享密钥）。"""
from __future__ import annotations

import hmac
import json
import logging
import urllib.error
import urllib.request

from fastapi import HTTPException, Request, status

from app.core.config import settings


logger = logging.getLogger(__name__)
SSO_HEADER = "X-Internal-SSO-Secret"
SSO_TIMEOUT_SECONDS = 3.0


def assert_internal_sso_request(request: Request) -> None:
    """只允许本机回环地址且携带正确共享密钥的内部调用。"""
    secret = (settings.INTERNAL_SSO_SECRET or "").strip()
    if not secret:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    host = request.client.host if request.client else ""
    if host not in {"127.0.0.1", "::1"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    provided = request.headers.get(SSO_HEADER, "")
    if not provided or not hmac.compare_digest(provided.encode("utf-8"), secret.encode("utf-8")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")


def _peer_post(path: str, payload: dict) -> dict | None:
    base = (settings.SSO_PEER_BASE_URL or "").strip().rstrip("/")
    secret = (settings.INTERNAL_SSO_SECRET or "").strip()
    if not base or not secret:
        return None
    url = f"{base}{path}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            SSO_HEADER: secret,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=SSO_TIMEOUT_SECONDS) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError:
        return None
    except Exception as exc:
        logger.warning("SSO peer call failed (%s): %s", path, exc)
        return None


def verify_peer_credentials(phone: str, password: str) -> dict | None:
    return _peer_post("/api/v1/auth/internal/verify", {"phone": phone, "password": password})


def verify_peer_token(access_token: str) -> dict | None:
    return _peer_post("/api/v1/auth/internal/verify-token", {"access_token": access_token})


def sync_user_to_peer(phone: str, nickname: str, password_hash: str, *, bump_token_version: bool = False) -> bool:
    base = (settings.SSO_PEER_BASE_URL or "").strip()
    secret = (settings.INTERNAL_SSO_SECRET or "").strip()
    if not base or not secret:
        return False
    result = _peer_post(
        "/api/v1/auth/internal/sync-user",
        {
            "phone": phone,
            "nickname": nickname,
            "password_hash": password_hash,
            "bump_token_version": bump_token_version,
        },
    )
    if not result or not result.get("ok"):
        logger.warning("SSO user sync to peer failed for phone=%s", phone)
        return False
    return True
