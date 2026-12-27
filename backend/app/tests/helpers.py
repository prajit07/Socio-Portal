"""Shared setup for the routing tests: an API client plus ready-made accounts."""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.security import create_access_token
from app.models.enums import RoleEnum
from app.models.org import University, UniversityMember
from app.models.problem import Problem
from app.models.user import User

_connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(settings.DATABASE_URL, connect_args=_connect_args)
Session = sessionmaker(bind=engine, autoflush=False)

API = "/api/v1"
# Unrelated texts, so the duplicate check does not link the test problems.
TEXTS = [
    ("Broken classroom projector", "Teachers cannot display lessons because bulbs fail weekly"),
    ("Crops eaten by wild boar", "Farmers near forest lose maize harvest every monsoon night"),
    ("Hospital queue confusion", "Elderly patients wait hours without knowing token numbers"),
    ("River foam near tannery", "Chemical smell rises along banks after factory discharge"),
    ("Dark lane beside temple", "Women avoid walking there since lamps stopped glowing"),
    ("Stray cattle on highway", "Motorcyclists crash into cows sleeping across asphalt"),
]


class Api:
    """The test client, acting as one user (or as a guest)."""

    def __init__(self, client, user=None):
        self.client, self.user = client, user
        self.id = user.id if user else None
        token = create_access_token(subject=user.id, role=user.role.value) if user else None
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}

    def __call__(self, method, path, expect=None, **kwargs):
        r = self.client.request(method, API + path, headers=self.headers, **kwargs)
        if expect is not None:
            assert r.status_code == expect, f"{method} {path}: {r.status_code} {r.text}"
        return r

    def problem_ids(self):
        return {p["id"] for p in self("GET", "/problems", 200, params={"limit": 100}).json()}


class World:
    """Creates accounts, institutes and problems for a test."""

    def __init__(self, client, db):
        self.client, self.db = client, db
        self._posted = 0

    def guest(self):
        return Api(self.client)

    def user(self, role, name=None, institute=None):
        name = name or role
        user = User(
            name=name, email=f"{name}@example.com", password_hash="x", role=RoleEnum(role), is_approved=True
        )
        self.db.add(user)
        self.db.commit()
        if institute:
            member_role = {"faculty": "faculty_mentor", "university_admin": "admin"}.get(role, "student")
            self.db.add(UniversityMember(university_id=institute, user_id=user.id, member_role=member_role))
            self.db.commit()
        return Api(self.client, user)

    def set_user(self, api, **fields):
        self.db.query(User).filter(User.id == api.id).update(fields)
        self.db.commit()

    def institute(self, name="Institute"):
        uni = University(name=name)
        self.db.add(uni)
        self.db.commit()
        return uni.id

    def post(self, api, **extra):
        title, description = TEXTS[self._posted % len(TEXTS)]
        self._posted += 1
        return api("POST", "/problems", 201, json={"title": title, "description": description, **extra}).json()["id"]

    def problem(self, problem_id) -> Problem:
        self.db.expire_all()
        return self.db.get(Problem, problem_id)

    def set(self, problem_id, **fields):
        self.db.query(Problem).filter(Problem.id == problem_id).update(fields)
        self.db.commit()
