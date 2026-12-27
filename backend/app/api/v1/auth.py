from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import settings
from app.core.ratelimit import (
    LOGIN_IP,
    LOGIN_PHONE_FAILURE,
    LOGIN_PHONE_LOCK,
    REGISTER_IP,
    SMS_IP,
    SMS_PHONE_DAILY,
    SMS_PHONE_INTERVAL,
    client_ip,
    limiter,
    login_failure_key,
    login_ip_key,
    login_lock_key,
    register_ip_key,
    sms_ip_key,
    sms_phone_daily_key,
    sms_phone_key,
)
from app.core.security import create_access_token, decode_access_token
from app.crud.user import (
    PhoneAlreadyRegistered,
    authenticate_user,
    create_user,
    get_user_by_phone,
    reset_password,
)
from app.models.user import User
from app.schemas.user import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    SendSmsRequest,
)
from app.services.sms import (
    CODE_ATTEMPTS_EXCEEDED,
    CODE_PURPOSE_MISMATCH,
    PURPOSE_REGISTER,
    PURPOSE_RESET,
    SmsServiceError,
    record_code_issued,
    send_sms,
    verify_code_for_purpose,
)
from app.services.sso import (
    assert_internal_sso_request,
    sync_user_to_peer,
    verify_peer_credentials,
    verify_peer_token,
)


router = APIRouter()

# One message for every failed login: wrong password, unknown phone and
# disabled account must be indistinguishable, otherwise the endpoint can be
# used to enumerate registered phone numbers.
LOGIN_FAILED_DETAIL = "手机号或密码错误"
CODE_REJECTED_DETAIL = "验证码输入错误，请重新输入"
TOO_MANY_ATTEMPTS_DETAIL = "尝试次数过多，请 15 分钟后再试"
SMS_TOO_FREQUENT_DETAIL = "验证码发送太频繁，请稍后再试"
SMS_IP_LIMITED_DETAIL = "当前网络请求过于频繁，请稍后再试"


def _too_many_requests(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)


def _verify_sms_code(db: Session, phone: str, code: str, purpose: str) -> None:
    try:
        if verify_code_for_purpose(db, phone, code, purpose):
            return
    except SmsServiceError as exc:
        if exc.code == CODE_ATTEMPTS_EXCEEDED:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
            ) from exc
        if exc.code == CODE_PURPOSE_MISMATCH or "验证码" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=CODE_REJECTED_DETAIL
            ) from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=CODE_REJECTED_DETAIL)


@router.post("/send-sms", response_model=MessageResponse)
def send_sms_code(
    payload: SendSmsRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    # 限流必须先做：否则 409/404 的注册状态检查可以被无限次调用，用来枚举号码。
    ip = client_ip(request)
    if limiter.is_limited(sms_ip_key(ip), SMS_IP):
        raise _too_many_requests(SMS_IP_LIMITED_DETAIL)
    if limiter.is_limited(sms_phone_key(payload.phone), SMS_PHONE_INTERVAL):
        raise _too_many_requests(SMS_TOO_FREQUENT_DETAIL)
    if limiter.is_limited(sms_phone_daily_key(payload.phone), SMS_PHONE_DAILY):
        raise _too_many_requests("今日验证码发送次数已达上限，请明天再试")

    # 无论手机号是否已注册（409/404）或短信商报错，IP 探测都必须消耗配额。
    limiter.record(sms_ip_key(ip), SMS_IP)

    user = get_user_by_phone(db, payload.phone)
    if payload.scene in ("register", "register_login") and user:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="手机号已注册")
    if payload.scene == "reset_password" and not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="手机号未注册")

    try:
        send_sms(payload.phone, payload.scene)
    except SmsServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_code_issued(db, payload.phone, payload.scene)

    limiter.record(sms_phone_key(payload.phone), SMS_PHONE_INTERVAL)
    limiter.record(sms_phone_daily_key(payload.phone), SMS_PHONE_DAILY)

    if settings.is_development and settings.SMS_PROVIDER == "local":
        return MessageResponse(message=f"开发验证码：{settings.SMS_DEV_CODE}")

    return MessageResponse(message="验证码已发送")


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request = None,
    db: Session = Depends(get_db),
) -> AuthResponse:
    # 老调用方把 db 当成第二个位置参数传进来，按参数类型还原，不当成请求。
    if isinstance(request, Session):
        request, db = None, request
    ip = client_ip(request) if request is not None else "unknown"
    ip_key = register_ip_key(ip)
    if limiter.is_limited(ip_key, REGISTER_IP):
        raise _too_many_requests("当前网络注册请求过于频繁，请稍后再试")
    limiter.record(ip_key, REGISTER_IP)

    if get_user_by_phone(db, payload.phone):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="手机号已注册")

    _verify_sms_code(db, payload.phone, payload.sms_code, PURPOSE_REGISTER)

    try:
        user = create_user(db, phone=payload.phone, nickname=payload.nickname, password=payload.password)
    except PhoneAlreadyRegistered as exc:
        # Lost the race against a concurrent registration for the same phone.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="手机号已注册") from exc

    sync_user_to_peer(user.phone, user.nickname, user.password_hash)
    return AuthResponse(access_token=create_access_token(user.id, user.token_version), user=user)


def _upsert_sso_user(
    db: Session,
    phone: str,
    nickname: str,
    password_hash: str,
    *,
    bump_token_version: bool = False,
    allow_password_overwrite: bool = True,
) -> User:
    safe_nickname = (nickname or "见闻用户").strip()[:32] or "见闻用户"
    user = get_user_by_phone(db, phone)
    if user is None:
        user = User(phone=phone, nickname=safe_nickname, password_hash=password_hash)
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            user = get_user_by_phone(db, phone)
            if user is None:
                raise
            changed = False
            if allow_password_overwrite and password_hash and user.password_hash != password_hash:
                user.password_hash = password_hash
                changed = True
            if bump_token_version:
                user.token_version = int(user.token_version or 0) + 1
                changed = True
            if changed:
                db.commit()
    else:
        changed = False
        if allow_password_overwrite and password_hash and user.password_hash != password_hash:
            user.password_hash = password_hash
            changed = True
        if bump_token_version:
            user.token_version = int(user.token_version or 0) + 1
            changed = True
        if changed:
            db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    ip = client_ip(request)
    phone = payload.phone
    failure_key = login_failure_key(phone)
    lock_key = login_lock_key(phone)
    ip_key = login_ip_key(ip)

    if limiter.is_limited(ip_key, LOGIN_IP):
        raise _too_many_requests("当前网络登录请求过于频繁，请稍后再试")
    if limiter.is_limited(lock_key, LOGIN_PHONE_LOCK):
        raise _too_many_requests(TOO_MANY_ATTEMPTS_DETAIL)

    limiter.record(ip_key, LOGIN_IP)

    user = authenticate_user(db, phone, payload.password)
    # 仅在本地尚无该手机号账号时走首次 SSO 同步登录；本地已存在账号（含改过密码或已禁用）
    # 绝不能用对端旧哈希覆盖本地密码或绕过禁用状态。
    if not user and get_user_by_phone(db, phone) is None:
        peer = verify_peer_credentials(phone, payload.password)
        if peer and peer.get("phone") == phone and peer.get("password_hash"):
            candidate = _upsert_sso_user(
                db,
                phone,
                peer.get("nickname") or "见闻用户",
                peer["password_hash"],
                allow_password_overwrite=False,
            )
            if candidate.is_active and candidate.password_hash == peer["password_hash"]:
                user = candidate
    if not user:
        # Every failure looks the same to the caller, so the response cannot be
        # used to tell "unknown phone" from "wrong password".
        if limiter.record(failure_key, LOGIN_PHONE_FAILURE) >= LOGIN_PHONE_FAILURE.limit:
            limiter.record(lock_key, LOGIN_PHONE_LOCK)
            limiter.reset(failure_key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=LOGIN_FAILED_DETAIL)

    limiter.reset(failure_key)
    limiter.reset(lock_key)
    return AuthResponse(access_token=create_access_token(user.id, user.token_version), user=user)


def _forgot_password_limits(ip: str, phone: str) -> None:
    """Reset-request limits, shared by the route and callers without a request."""
    if limiter.is_limited(sms_ip_key(ip), SMS_IP):
        raise _too_many_requests(SMS_IP_LIMITED_DETAIL)
    if limiter.is_limited(sms_phone_daily_key(phone), SMS_PHONE_DAILY):
        raise _too_many_requests("今日验证码发送次数已达上限，请明天再试")
    # 故意不查 60 秒的手机号发送窗口：刚收到的验证码正是用来重设密码的，
    # 若这里也限流，正常用户在 send-sms 后的第一次重置就会被挡住。


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request = None,
    db: Session = Depends(get_db),
) -> MessageResponse:
    # 与 send-sms 同样的顺序：先限流，再查号码是否存在，否则 404 可被用来枚举。
    # 老调用方把 db 当成第二个位置参数传进来，按参数类型还原，不当成请求。
    if isinstance(request, Session):
        request, db = None, request
    ip = client_ip(request) if request is not None else "unknown"
    _forgot_password_limits(ip, payload.phone)
    # 探测未注册号码（404）或错误验证码同样消耗 IP 配额，防止枚举。
    limiter.record(sms_ip_key(ip), SMS_IP)

    user = get_user_by_phone(db, payload.phone)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="手机号未注册")

    _verify_sms_code(db, payload.phone, payload.sms_code, PURPOSE_RESET)
    # 失败的校验不占发送窗口；成功时才记一次，避免被当成“验证码已发送”后立刻挡人。
    limiter.record(sms_phone_key(payload.phone), SMS_PHONE_INTERVAL)

    reset_password(db, user, payload.new_password)
    sync_user_to_peer(user.phone, user.nickname, user.password_hash, bump_token_version=True)
    return MessageResponse(message="密码已重置，请重新登录")


class SsoExchangeRequest(BaseModel):
    access_token: str = Field(..., min_length=10, max_length=2048)


class InternalSyncUserRequest(BaseModel):
    phone: str = Field(..., min_length=11, max_length=11)
    nickname: str = Field(default="见闻用户", max_length=32)
    password_hash: str = Field(..., min_length=20, max_length=255)
    bump_token_version: bool = False


@router.post("/sso-exchange", response_model=AuthResponse)
def sso_exchange(payload: SsoExchangeRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """用拙政有效 token 换取见闻 token（同域免登互通）。"""
    peer = verify_peer_token(payload.access_token)
    if not peer or not peer.get("phone") or not peer.get("password_hash"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="互通凭证已失效，请重新登录")
    existing = get_user_by_phone(db, peer["phone"])
    if existing is not None and not existing.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被禁用")
    user = _upsert_sso_user(db, peer["phone"], peer.get("nickname") or "见闻用户", peer["password_hash"])
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被禁用")
    return AuthResponse(access_token=create_access_token(user.id, user.token_version), user=user)


@router.post("/internal/verify")
def internal_verify(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    assert_internal_sso_request(request)
    user = authenticate_user(db, payload.phone, payload.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials")
    return {"phone": user.phone, "nickname": user.nickname, "password_hash": user.password_hash}


@router.post("/internal/verify-token")
def internal_verify_token(payload: SsoExchangeRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    assert_internal_sso_request(request)
    token_data = decode_access_token(payload.access_token)
    if token_data is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid token")
    user = db.query(User).filter(User.id == token_data.user_id).first()
    if user is None or not user.is_active or int(user.token_version or 0) != token_data.token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid token")
    return {"phone": user.phone, "nickname": user.nickname, "password_hash": user.password_hash}


@router.post("/internal/sync-user")
def internal_sync_user(payload: InternalSyncUserRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    assert_internal_sso_request(request)
    user = _upsert_sso_user(
        db,
        payload.phone,
        payload.nickname,
        payload.password_hash,
        bump_token_version=payload.bump_token_version,
    )
    return {"ok": True, "user_id": user.id}
