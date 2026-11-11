import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import Field
from sqlalchemy import select, delete, event, inspect
from sqlalchemy.orm import Session
from .auth_models import User, LoginSession
from .models import Company, Project, Milestone, Risk, ProjectUpdate, OperationLog
from .phase2_models import KpiIndicator, ProjectNode, ProofFile, ReportRecord
from .approval_models import Approval
from .schemas import Input
from .services import DB

router = APIRouter(prefix='/api/auth', tags=['登录'])
COOKIE = 'soe_session'
ADMIN, LEADER, OPERATOR, VIEWER = '系统管理员', '集团领导', '业务经办', '只读查看'

def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 260000).hex()
    return f'pbkdf2_sha256$260000${salt}${digest}'

def verify_password(password, stored):
    try:
        algorithm, rounds, salt, digest = stored.split('$')
        return algorithm == 'pbkdf2_sha256' and hmac.compare_digest(hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(rounds)).hex(), digest)
    except (ValueError, TypeError):
        return False

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def user_view(user):
    return {k: getattr(user, k) for k in ('id', 'username', 'name', 'role', 'tenant_id', 'company_id', 'is_platform_admin')}

def login_log(db, username, user, success):
    db.add(OperationLog(object_type='users', object_id=user.id if user else 0, project_id=None,
        action='登录成功' if success else '登录失败', field='username', old_value=None, new_value=username,
        actor_id=user.id if user else None, actor_name=username, tenant_id=user.tenant_id if user else 1))

class LoginInput(Input):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)
class PasswordInput(Input):
    old_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)

@router.post('/login')
def login(data: LoginInput, request: Request, response: Response, db: DB):
    user = db.scalar(select(User).where(User.username == data.username))
    valid = user is not None and user.enabled and verify_password(data.password, user.password_hash)
    login_log(db, data.username, user, valid)
    if not valid:
        db.commit()
        raise HTTPException(401, '用户名或密码错误，或账号已停用')
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=token_hash(token), user_id=user.id, expires_at=datetime.now(timezone.utc)+timedelta(hours=8)))
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, samesite='strict', secure=request.app.state.secure_cookies, max_age=8*3600, path='/')
    return user_view(user)

@router.get('/me')
def me(request: Request):
    return request.state.user

@router.post('/logout', status_code=204)
def logout(request: Request, response: Response, db: DB):
    db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(request.cookies.get(COOKIE, ''))))
    db.commit()
    response.delete_cookie(COOKIE, path='/')

@router.post('/password', status_code=204)
def change_password(data: PasswordInput, request: Request, response: Response, db: DB):
    user = db.get(User, request.state.user['id'])
    if not verify_password(data.old_password, user.password_hash):
        raise HTTPException(403, '原密码不正确')
    user.password_hash = hash_password(data.new_password)
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    db.add(OperationLog(object_type='users', object_id=user.id, action='修改密码', field='password', project_id=None,
        old_value=None, new_value='已修改（不记录密码）', actor_id=user.id, actor_name=user.name))
    db.commit()
    response.delete_cookie(COOKIE, path='/')

async def guard(request: Request, call_next):
    path, method = request.url.path, request.method
    if not path.startswith('/api/') or path == '/api/health':
        return await call_next(request)
    if method not in ('GET', 'HEAD', 'OPTIONS'):
        origin = request.headers.get('origin')
        if origin and urlsplit(origin).netloc != request.headers.get('host'):
            return JSONResponse(status_code=403, content={'detail': '不接受跨站写请求'})
    if path == '/api/auth/login':
        return await call_next(request)
    token = request.cookies.get(COOKIE, '')
    with request.app.state.session_factory() as db:
        session = db.get(LoginSession, token_hash(token)) if token else None
        user = db.get(User, session.user_id) if session else None
        if not session or session.expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc) or not user or not user.enabled:
            return JSONResponse(status_code=401, content={'detail': '请先登录或重新登录'})
        request.state.user = user_view(user)
    if method not in ('GET', 'HEAD', 'OPTIONS') and not path.startswith('/api/auth/'):
        role = user.role
        allowed = role == ADMIN or (role == LEADER and (path in ('/api/reports','/api/reports/draft') or path.startswith('/api/approvals/') and path.endswith('/decision'))) or role == OPERATOR
        if role == OPERATOR and any(path.startswith('/api/'+p) for p in ('structure-versions', 'workflow-templates', 'kpi-schemes')):
            allowed = False
        if not allowed:
            return JSONResponse(status_code=403, content={'detail': '当前角色没有此操作权限'})
    return await call_next(request)


def unit_id(db, obj):
    if isinstance(obj, Company):
        return obj.id
    if isinstance(obj, (Project, KpiIndicator)):
        return obj.company_id
    if isinstance(obj, (Milestone, Risk, ProjectUpdate, ProjectNode, Approval)):
        p = db.get(Project, obj.project_id)
        return p.company_id if p else None
    if isinstance(obj, ProofFile):
        node = db.get(ProjectNode, obj.node_id)
        return unit_id(db, node) if node else None
    return None

@event.listens_for(Session, 'before_flush')
def restrict_unit(db, context, instances):
    user = db.info.get('user')
    if not user or user['role'] != OPERATOR:
        return
    for obj in list(db.new) + list(db.dirty) + list(db.deleted):
        if isinstance(obj, ReportRecord):
            for pid in obj.project_ids:
                project = db.get(Project, pid)
                if project is None or project.company_id != user['company_id']:
                    raise HTTPException(403, '经办仅能生成本单位项目报告')
        if isinstance(obj, (Company, Project, KpiIndicator, Milestone, Risk, ProjectUpdate, ProjectNode, ProofFile, Approval)):
            cid = unit_id(db, obj)
            if cid is None or cid != user['company_id']:
                raise HTTPException(403, '经办仅能维护本单位数据')
            if obj in db.dirty and isinstance(obj, (Project, KpiIndicator)):
                old = inspect(obj).attrs.company_id.history.deleted
                if old and old[0] != user['company_id']:
                    raise HTTPException(403, '不能转移其他单位数据')
