"""Privileged accounts: public sign-up limits, admin approval and the CLI scripts."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.models.enums import RoleEnum
from app.models.user import User
from scripts.create_admin import create_admin, promote_admin
from scripts.review_accounts import privileged_accounts, set_approval

engine = create_engine(settings.DATABASE_URL, connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine, autoflush=False)
PASSWORD = "TestPass12345"


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = Session()
    yield session
    session.close()
    Base.metadata.drop_all(engine)


@pytest.fixture()
def client(db):
    def override():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    if previous:
        app.dependency_overrides[get_db] = previous


def register(client, email, role):
    return client.post(
        "/api/v1/auth/register",
        json={"name": "Someone", "email": email, "password": PASSWORD, "role": role},
    )


def login(client, email):
    return client.post("/api/v1/auth/login", data={"username": email, "password": PASSWORD})


def headers(client, email):
    r = login(client, email)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_public_admin_signup_is_refused(client, db):
    assert register(client, "a@example.com", "admin").status_code == 403
    assert db.query(User).count() == 0


def test_government_waits_for_admin_approval(client, db):
    gov = register(client, "gov@example.com", "government")
    assert gov.status_code == 201
    assert gov.json()["is_approved"] is False
    assert login(client, "gov@example.com").status_code == 403

    create_admin(db, "Root@example.com", "Root", PASSWORD)
    admin = headers(client, "root@example.com")
    url = f"/api/v1/admin/users/{gov.json()['id']}"
    assert client.patch(url, json={"is_approved": True}, headers=admin).status_code == 200
    session = headers(client, "gov@example.com")
    assert client.get("/api/v1/auth/me", headers=session).status_code == 200

    # Revoking approval also ends a session that is already open.
    client.patch(url, json={"is_approved": False}, headers=admin)
    assert client.get("/api/v1/auth/me", headers=session).status_code == 403


def test_wrong_password_does_not_reveal_pending_approval(client, db):
    register(client, "gov@example.com", "government")
    r = client.post("/api/v1/auth/login", data={"username": "gov@example.com", "password": "nope"})
    assert r.status_code == 401


def test_create_admin_validates_input(db):
    with pytest.raises(ValueError):
        create_admin(db, "root@example.com", "Root", "short")
    with pytest.raises(ValueError):
        create_admin(db, "not-an-email", "Root", PASSWORD)
    create_admin(db, "root@example.com", "Root", PASSWORD)
    with pytest.raises(ValueError):
        create_admin(db, "ROOT@example.com", "Root", PASSWORD)


def test_promote_and_review(client, db):
    register(client, "c@example.com", "citizen")
    register(client, "gov@example.com", "government")
    promote_admin(db, "c@example.com")
    assert {u.email: u.is_approved for u in privileged_accounts(db)} == {
        "c@example.com": True,
        "gov@example.com": False,
    }
    set_approval(db, "gov@example.com", True)
    assert login(client, "gov@example.com").status_code == 200
    register(client, "d@example.com", "citizen")
    with pytest.raises(ValueError):
        set_approval(db, "d@example.com", False)
    assert db.query(User).filter(User.email == "d@example.com").one().role == RoleEnum.CITIZEN
