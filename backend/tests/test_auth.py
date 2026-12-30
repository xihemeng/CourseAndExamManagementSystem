from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.deps import get_db, require_role
from app.core import security
from app.core.errors import Unauthorized
from app.main import app, create_app
from app.models import Class, User

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
TEACHER_ONLY = "/test/teacher"
PASSWORD = "only-for-pytest"
STUDENT = {"username": "learner", "name": "小林", "password": PASSWORD, "class_code": "A"}


@pytest.fixture
def group(db_session):
    row = Class(code="A", name="测试一班")
    db_session.add(row)
    db_session.commit()
    return row


@pytest.fixture(scope="module")
def password_hash():
    return security.hash_password(PASSWORD)


@pytest.fixture
def accounts(db_session, group, password_hash):
    student = User(
        username="student",
        name="学生甲",
        role="student",
        class_id=group.id,
        password_hash=password_hash,
    )
    teacher = User(username="teacher", name="张老师", role="teacher", password_hash=password_hash)
    db_session.add_all([student, teacher])
    db_session.commit()
    return student, teacher


@pytest.fixture
def client(db_session):
    test_app = create_app()
    test_app.dependency_overrides[get_db] = lambda: db_session

    @test_app.get(TEACHER_ONLY)
    def teacher_only(user: User = Depends(require_role("teacher"))):
        return {"username": user.username}

    with TestClient(test_app) as test_client:
        yield test_client


def login(client, username):
    response = client.post(LOGIN, data={"username": username, "password": PASSWORD})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["token_type"] == "bearer"
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_register_login_and_profile(client, db_session, group):
    response = client.post(REGISTER, json=STUDENT)
    assert response.status_code == 201
    account = db_session.scalar(select(User).where(User.username == "learner"))
    assert account.password_hash != PASSWORD
    assert security.verify_password(PASSWORD, account.password_hash)
    expected = {
        "id": account.id,
        "username": "learner",
        "name": "小林",
        "role": "student",
        "class_id": group.id,
        "class_code": "A",
        "class_name": "测试一班",
    }
    assert response.json() == expected
    assert client.get(ME, headers=login(client, "learner")).json() == expected


@pytest.mark.parametrize("extra", [{"role": "teacher"}, {"role": "admin"}, {"class_id": 1}])
def test_registration_rejects_privileged_fields(client, group, db_session, extra):
    response = client.post(REGISTER, json={**STUDENT, **extra})
    assert response.status_code == 422
    assert PASSWORD not in response.text
    assert db_session.scalar(select(User).where(User.username == "learner")) is None


def test_unknown_class_and_duplicate_username(client, group):
    assert client.post(REGISTER, json={**STUDENT, "class_code": "X"}).status_code == 400
    assert client.post(REGISTER, json=STUDENT).status_code == 201
    duplicate = client.post(REGISTER, json={**STUDENT, "name": "改名"})
    assert duplicate.status_code == 409
    assert client.get(ME, headers=login(client, "learner")).json()["name"] == "小林"


@pytest.mark.parametrize("password", ["   ", "a\0b", "密" * 25])
def test_registration_rejects_invalid_password_without_echoing_it(client, password):
    response = client.post(REGISTER, json={**STUDENT, "password": password})
    assert response.status_code == 422
    assert set(response.json()) == {"detail"}
    assert password not in response.text


def test_bad_credentials_have_same_response(client, accounts):
    missing = client.post(LOGIN, data={"username": "absent", "password": PASSWORD})
    wrong = client.post(LOGIN, data={"username": "student", "password": "wrong"})
    assert missing.status_code == wrong.status_code == 401
    assert missing.json() == wrong.json() == {"detail": "账号或密码错误"}


def test_login_uses_form_and_never_reflects_json_password(client):
    response = client.post(LOGIN, json={"username": "student", "password": PASSWORD})
    assert response.status_code == 422
    assert PASSWORD not in response.text


def test_login_observes_bcrypt_byte_limit(client, group):
    password = "密" * 24
    registration = client.post(REGISTER, json={**STUDENT, "password": password})
    assert registration.status_code == 201
    form = {"username": STUDENT["username"], "password": password}
    assert client.post(LOGIN, data=form).status_code == 200
    assert client.post(LOGIN, data={**form, "password": password + "X"}).status_code == 401


def test_missing_or_invalid_bearer(client):
    for headers in ({}, {"Authorization": "Bearer invalid"}):
        response = client.get(ME, headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_expired_token_and_missing_user(client, accounts):
    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": str(accounts[0].id),
            "aud": security.AUDIENCE,
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        security.auth.jwt_secret.get_secret_value(),
        algorithm=security.ALGORITHM,
    )
    for token in (expired, security.create_access_token(2_147_483_647)):
        assert client.get(ME, headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_token_lifetime_and_environment(monkeypatch):
    monkeypatch.setattr(security.auth, "jwt_expire_minutes", 7)
    token = security.create_access_token(42)
    claims = jwt.decode(
        token,
        security.auth.jwt_secret.get_secret_value(),
        algorithms=[security.ALGORITHM],
        audience=security.AUDIENCE,
    )
    assert claims["sub"] == "42" and claims["exp"] - claims["iat"] == 7 * 60
    assert set(claims) == {"sub", "iat", "exp", "aud"}
    assert security.decode_access_token(token) == 42
    monkeypatch.setattr(security, "AUDIENCE", "course-exam-development")
    with pytest.raises(Unauthorized):
        security.decode_access_token(token)


def test_teacher_route_checks_database_role(client, accounts, db_session):
    student = login(client, "student")
    teacher = login(client, "teacher")
    assert client.get(TEACHER_ONLY, headers=student).status_code == 403
    response = client.get(TEACHER_ONLY, headers=teacher)
    assert response.status_code == 200
    assert response.json() == {"username": "teacher"}
    profile = client.get(ME, headers=teacher).json()
    assert profile["role"] == "teacher"
    assert profile["class_id"] is profile["class_code"] is profile["class_name"] is None

    # The original token remains valid, but the user no longer has this role.
    accounts[1].role = "admin"
    db_session.commit()
    assert client.get(TEACHER_ONLY, headers=teacher).status_code == 403


def test_production_openapi_and_cors():
    with TestClient(app) as client:
        assert client.get(TEACHER_ONLY).status_code == 404
        schema = client.get("/openapi.json").json()
        assert TEACHER_ONLY not in schema["paths"]
        assert {REGISTER, LOGIN, ME} <= schema["paths"].keys()
        scheme = schema["components"]["securitySchemes"]["OAuth2PasswordBearer"]
        assert scheme["flows"]["password"]["tokenUrl"] == LOGIN
        assert schema["paths"][ME]["get"]["security"] == [{"OAuth2PasswordBearer": []}]
        assert "password_hash" not in schema["components"]["schemas"]["UserProfile"]["properties"]
        origin = "http://localhost:5173"
        headers = {
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization",
        }
        allowed = client.options(ME, headers=headers)
        assert allowed.headers["access-control-allow-origin"] == origin
        headers["Origin"] = "http://localhost:5174"
        assert "access-control-allow-origin" not in client.options(ME, headers=headers).headers


def test_internal_error_hides_exception_details():
    def unavailable():
        raise RuntimeError("internal connection details")

    test_app = create_app()
    test_app.dependency_overrides[get_db] = unavailable
    with TestClient(test_app, raise_server_exceptions=False) as browser:
        response = browser.get(ME)
    assert response.status_code == 500
    assert response.json() == {"detail": "服务器内部错误"}
