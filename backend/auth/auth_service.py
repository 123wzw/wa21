import logging
import uuid
import secrets
from typing import Optional, Dict, Any, Tuple, List
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)

try:
    import jwt
    from passlib.context import CryptContext
    HAS_AUTH_LIBS = True
except ImportError:
    HAS_AUTH_LIBS = False
    logger.warning("未安装 PyJWT 或 passlib，将使用模拟认证模式")


class UserRole(str, Enum):
    ADMIN = "admin"
    ENGINEER = "engineer"
    VIEWER = "viewer"


@dataclass
class AuthConfig:
    secret_key: str = secrets.token_hex(32)
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24
    refresh_token_expire_days: int = 7
    password_hash_rounds: int = 12


@dataclass
class TenantInfo:
    id: str
    name: str
    code: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'name': self.name,
            'code': self.code
        }


@dataclass
class User:
    id: str
    username: str
    role: UserRole
    created_at: datetime
    last_login: Optional[datetime] = None
    tenant_id: Optional[str] = None
    is_global_admin: bool = False
    tenant_roles: Dict[str, UserRole] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'createdAt': int(self.created_at.timestamp() * 1000),
            'lastLogin': int(self.last_login.timestamp() * 1000) if self.last_login else None,
            'tenantId': self.tenant_id,
            'isGlobalAdmin': self.is_global_admin,
            'tenantRoles': {k: v.value for k, v in self.tenant_roles.items()}
        }


@dataclass
class TokenData:
    user_id: str
    username: str
    role: str
    exp: datetime
    token_type: str = "access"
    tenant_id: Optional[str] = None
    is_global_admin: bool = False
    tenant_roles: Dict[str, str] = field(default_factory=dict)
    current_tenant: Optional[TenantInfo] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'userId': self.user_id,
            'username': self.username,
            'role': self.role,
            'exp': int(self.exp.timestamp()),
            'tokenType': self.token_type,
            'tenantId': self.tenant_id,
            'isGlobalAdmin': self.is_global_admin,
            'tenantRoles': self.tenant_roles,
            'currentTenant': self.current_tenant.to_dict() if self.current_tenant else None
        }


class AuthService:
    def __init__(self, config: Optional[AuthConfig] = None):
        self.config = config or AuthConfig()
        self._users: Dict[str, Dict[str, Any]] = {}
        self._refresh_tokens: Dict[str, str] = {}
        self._revoked_tokens: set = set()

        if HAS_AUTH_LIBS:
            self._pwd_context = CryptContext(
                schemes=["bcrypt"],
                deprecated="auto",
                bcrypt_rounds=self.config.password_hash_rounds
            )

        self._init_default_users()

    def _init_default_users(self):
        self._tenants: Dict[str, TenantInfo] = {
            'tenant_001': TenantInfo(id='tenant_001', name='第一变电站', code='SUB_001'),
            'tenant_002': TenantInfo(id='tenant_002', name='第二变电站', code='SUB_002'),
            'tenant_003': TenantInfo(id='tenant_003', name='第三变电站', code='SUB_003')
        }

        default_users = [
            {
                'id': str(uuid.uuid4()),
                'username': 'admin',
                'password': 'admin123',
                'role': UserRole.ADMIN,
                'created_at': datetime.now() - timedelta(days=365),
                'tenant_id': None,
                'is_global_admin': True,
                'tenant_roles': {
                    'tenant_001': UserRole.ADMIN,
                    'tenant_002': UserRole.ADMIN,
                    'tenant_003': UserRole.ADMIN
                }
            },
            {
                'id': str(uuid.uuid4()),
                'username': 'engineer',
                'password': 'engineer123',
                'role': UserRole.ENGINEER,
                'created_at': datetime.now() - timedelta(days=180),
                'tenant_id': 'tenant_001',
                'is_global_admin': False,
                'tenant_roles': {
                    'tenant_001': UserRole.ENGINEER
                }
            },
            {
                'id': str(uuid.uuid4()),
                'username': 'viewer',
                'password': 'viewer123',
                'role': UserRole.VIEWER,
                'created_at': datetime.now() - timedelta(days=90),
                'tenant_id': 'tenant_002',
                'is_global_admin': False,
                'tenant_roles': {
                    'tenant_002': UserRole.VIEWER
                }
            },
            {
                'id': str(uuid.uuid4()),
                'username': 'tenant2_admin',
                'password': 'tenant2123',
                'role': UserRole.ADMIN,
                'created_at': datetime.now() - timedelta(days=60),
                'tenant_id': 'tenant_002',
                'is_global_admin': False,
                'tenant_roles': {
                    'tenant_002': UserRole.ADMIN
                }
            },
            {
                'id': str(uuid.uuid4()),
                'username': 'tenant3_viewer',
                'password': 'tenant3123',
                'role': UserRole.VIEWER,
                'created_at': datetime.now() - timedelta(days=30),
                'tenant_id': 'tenant_003',
                'is_global_admin': False,
                'tenant_roles': {
                    'tenant_003': UserRole.VIEWER
                }
            }
        ]

        for user_data in default_users:
            password = user_data.pop('password')
            password_hash = self._hash_password(password)
            user_data['password_hash'] = password_hash
            self._users[user_data['username']] = user_data
            tenant_info = f", 厂区: {user_data['tenant_id'] or '全局'}" if not user_data['is_global_admin'] else ", 全局管理员"
            logger.info(f"初始化默认用户: {user_data['username']} ({user_data['role']}{tenant_info})")

    def get_all_tenants(self) -> List[TenantInfo]:
        return list(self._tenants.values())

    def get_user_tenants(self, user_id: str) -> List[TenantInfo]:
        for user_data in self._users.values():
            if user_data['id'] == user_id:
                tenant_roles = user_data.get('tenant_roles', {})
                return [self._tenants[t] for t in tenant_roles.keys() if t in self._tenants]
        return []

    def switch_tenant(self, user_id: str, tenant_id: str) -> Optional[TenantInfo]:
        for user_data in self._users.values():
            if user_data['id'] == user_id:
                tenant_roles = user_data.get('tenant_roles', {})
                if user_data.get('is_global_admin') or tenant_id in tenant_roles:
                    user_data['tenant_id'] = tenant_id
                    return self._tenants.get(tenant_id)
        return None

    def _hash_password(self, password: str) -> str:
        if HAS_AUTH_LIBS:
            return self._pwd_context.hash(password)
        return f"mock_hash_{password}"

    def _verify_password(self, plain_password: str, hashed_password: str) -> bool:
        if HAS_AUTH_LIBS:
            return self._pwd_context.verify(plain_password, hashed_password)
        return hashed_password == f"mock_hash_{plain_password}"

    def _create_token(self, user: User, token_type: str = "access") -> str:
        expire_minutes = self.config.access_token_expire_minutes if token_type == "access" \
            else self.config.refresh_token_expire_days * 24 * 60

        expire = datetime.utcnow() + timedelta(minutes=expire_minutes)

        tenant_roles_str = {k: v.value for k, v in user.tenant_roles.items()} if user.tenant_roles else {}
        current_tenant = self._tenants.get(user.tenant_id) if user.tenant_id else None

        to_encode = {
            'user_id': user.id,
            'username': user.username,
            'role': user.role.value,
            'exp': expire,
            'token_type': token_type,
            'jti': secrets.token_hex(16),
            'tenant_id': user.tenant_id,
            'is_global_admin': user.is_global_admin,
            'tenant_roles': tenant_roles_str,
            'current_tenant': {
                'id': current_tenant.id,
                'name': current_tenant.name,
                'code': current_tenant.code
            } if current_tenant else None
        }

        if HAS_AUTH_LIBS:
            encoded_jwt = jwt.encode(to_encode, self.config.secret_key, algorithm=self.config.algorithm)
            return encoded_jwt
        else:
            import base64
            import json
            token_bytes = json.dumps(to_encode, default=str).encode('utf-8')
            return base64.b64encode(token_bytes).decode('utf-8')

    def _decode_token(self, token: str) -> Optional[TokenData]:
        if token in self._revoked_tokens:
            logger.warning("Token 已被吊销")
            return None

        if HAS_AUTH_LIBS:
            try:
                payload = jwt.decode(token, self.config.secret_key, algorithms=[self.config.algorithm])
                current_tenant_data = payload.get('current_tenant')
                current_tenant = TenantInfo(
                    id=current_tenant_data['id'],
                    name=current_tenant_data['name'],
                    code=current_tenant_data['code']
                ) if current_tenant_data else None

                return TokenData(
                    user_id=payload.get('user_id', ''),
                    username=payload.get('username', ''),
                    role=payload.get('role', ''),
                    exp=datetime.fromtimestamp(payload.get('exp', 0)),
                    token_type=payload.get('token_type', 'access'),
                    tenant_id=payload.get('tenant_id'),
                    is_global_admin=payload.get('is_global_admin', False),
                    tenant_roles=payload.get('tenant_roles', {}),
                    current_tenant=current_tenant
                )
            except jwt.ExpiredSignatureError:
                logger.warning("Token 已过期")
                return None
            except jwt.JWTError as e:
                logger.warning(f"Token 验证失败: {e}")
                return None
        else:
            try:
                import base64
                import json
                token_bytes = base64.b64decode(token)
                payload = json.loads(token_bytes.decode('utf-8'))

                if datetime.utcnow() > datetime.fromtimestamp(payload.get('exp', 0)):
                    logger.warning("Token 已过期")
                    return None

                current_tenant_data = payload.get('current_tenant')
                current_tenant = TenantInfo(
                    id=current_tenant_data['id'],
                    name=current_tenant_data['name'],
                    code=current_tenant_data['code']
                ) if current_tenant_data else None

                return TokenData(
                    user_id=payload.get('user_id', ''),
                    username=payload.get('username', ''),
                    role=payload.get('role', ''),
                    exp=datetime.fromtimestamp(payload.get('exp', 0)),
                    token_type=payload.get('token_type', 'access'),
                    tenant_id=payload.get('tenant_id'),
                    is_global_admin=payload.get('is_global_admin', False),
                    tenant_roles=payload.get('tenant_roles', {}),
                    current_tenant=current_tenant
                )
            except Exception as e:
                logger.warning(f"Token 解析失败: {e}")
                return None

    async def login(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        user_data = self._users.get(username)
        if not user_data:
            logger.warning(f"登录失败: 用户不存在 - {username}")
            return None

        if not self._verify_password(password, user_data['password_hash']):
            logger.warning(f"登录失败: 密码错误 - {username}")
            return None

        tenant_roles = user_data.get('tenant_roles', {})
        user = User(
            id=user_data['id'],
            username=user_data['username'],
            role=user_data['role'],
            created_at=user_data['created_at'],
            last_login=user_data.get('last_login'),
            tenant_id=user_data.get('tenant_id'),
            is_global_admin=user_data.get('is_global_admin', False),
            tenant_roles=tenant_roles
        )

        access_token = self._create_token(user, "access")
        refresh_token = self._create_token(user, "refresh")

        self._refresh_tokens[user.id] = refresh_token
        user_data['last_login'] = datetime.now()

        user_tenants = self.get_user_tenants(user.id)
        current_tenant = self._tenants.get(user.tenant_id) if user.tenant_id else None

        logger.info(f"用户登录成功: {username} ({user.role}), 厂区: {current_tenant.name if current_tenant else '全局'}")

        return {
            'accessToken': access_token,
            'refreshToken': refresh_token,
            'expiresIn': self.config.access_token_expire_minutes * 60,
            'userInfo': user.to_dict(),
            'tenants': [t.to_dict() for t in user_tenants],
            'currentTenant': current_tenant.to_dict() if current_tenant else None
        }

    async def logout(self, token: str) -> bool:
        token_data = self._decode_token(token)
        if not token_data:
            return False

        self._revoked_tokens.add(token)
        if token_data.user_id in self._refresh_tokens:
            del self._refresh_tokens[token_data.user_id]

        logger.info(f"用户登出: {token_data.username}")
        return True

    async def refresh_token(self, refresh_token: str) -> Optional[Dict[str, Any]]:
        token_data = self._decode_token(refresh_token)
        if not token_data or token_data.token_type != "refresh":
            logger.warning("刷新 Token 失败: 无效的 refresh token")
            return None

        if refresh_token in self._revoked_tokens:
            logger.warning("刷新 Token 失败: Token 已被吊销")
            return None

        expected_token = self._refresh_tokens.get(token_data.user_id)
        if expected_token != refresh_token:
            logger.warning("刷新 Token 失败: Token 不匹配")
            return None

        user_data = self._users.get(token_data.username)
        if not user_data:
            return None

        user = User(
            id=user_data['id'],
            username=user_data['username'],
            role=user_data['role'],
            created_at=user_data['created_at'],
            last_login=user_data.get('last_login')
        )

        new_access_token = self._create_token(user, "access")
        new_refresh_token = self._create_token(user, "refresh")

        self._revoked_tokens.add(refresh_token)
        self._refresh_tokens[user.id] = new_refresh_token

        logger.info(f"Token 刷新成功: {user.username}")

        return {
            'accessToken': new_access_token,
            'refreshToken': new_refresh_token,
            'expiresIn': self.config.access_token_expire_minutes * 60
        }

    async def validate_token(self, token: str) -> Optional[TokenData]:
        return self._decode_token(token)

    async def get_user_by_id(self, user_id: str) -> Optional[User]:
        for user_data in self._users.values():
            if user_data['id'] == user_id:
                return User(
                    id=user_data['id'],
                    username=user_data['username'],
                    role=user_data['role'],
                    created_at=user_data['created_at'],
                    last_login=user_data.get('last_login')
                )
        return None

    def check_permission(self, user_role: UserRole, required_role: UserRole) -> bool:
        role_hierarchy = {
            UserRole.ADMIN: [UserRole.ADMIN, UserRole.ENGINEER, UserRole.VIEWER],
            UserRole.ENGINEER: [UserRole.ENGINEER, UserRole.VIEWER],
            UserRole.VIEWER: [UserRole.VIEWER]
        }

        if user_role not in role_hierarchy:
            return False

        return required_role in role_hierarchy[user_role]

    async def change_password(self, user_id: str, old_password: str, new_password: str) -> bool:
        user_data = None
        for data in self._users.values():
            if data['id'] == user_id:
                user_data = data
                break

        if not user_data:
            return False

        if not self._verify_password(old_password, user_data['password_hash']):
            logger.warning(f"修改密码失败: 原密码错误 - {user_data['username']}")
            return False

        user_data['password_hash'] = self._hash_password(new_password)
        logger.info(f"密码修改成功: {user_data['username']}")
        return True

    async def create_user(self, current_user_role: UserRole, username: str,
                          password: str, role: UserRole) -> Optional[User]:
        if not self.check_permission(current_user_role, UserRole.ADMIN):
            logger.warning("创建用户失败: 权限不足")
            return None

        if username in self._users:
            logger.warning(f"创建用户失败: 用户名已存在 - {username}")
            return None

        user = User(
            id=str(uuid.uuid4()),
            username=username,
            role=role,
            created_at=datetime.now()
        )

        self._users[username] = {
            'id': user.id,
            'username': user.username,
            'password_hash': self._hash_password(password),
            'role': user.role,
            'created_at': user.created_at
        }

        logger.info(f"创建用户成功: {username} ({role})")
        return user

    def get_stats(self) -> Dict[str, Any]:
        return {
            'has_auth_libs': HAS_AUTH_LIBS,
            'users_count': len(self._users),
            'active_refresh_tokens': len(self._refresh_tokens),
            'revoked_tokens_count': len(self._revoked_tokens),
            'algorithm': self.config.algorithm,
            'access_token_expire_hours': self.config.access_token_expire_minutes // 60
        }
