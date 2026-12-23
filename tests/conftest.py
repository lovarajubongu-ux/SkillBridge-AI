import pytest

from app import create_app
from app.extensions import db


@pytest.fixture()
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-secret-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
        "LLM_PROVIDER": "gemini",
        "AI_PROVIDER": "gemini",
        "LLM_FALLBACK_PROVIDERS": "",
        "GEMINI_API_KEY": "",
        "GEMINI_MODEL": "gemini-helium",
        "AI_API_KEY": "",
        "AI_BASE_URL": "https://api.openai.com/v1",
        "AI_MODEL": "gpt-4.1-mini",
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        "RATELIMIT_ENABLED": False,
    })
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def register(client, email="student@example.com"):
    return client.post("/register", data={
        "full_name": "Test Student",
        "email": email,
        "password": "secure-password-123",
        "confirm_password": "secure-password-123",
        "college_name": "Example University",
        "branch": "Computer Science",
        "year_of_study": "2",
        "career_interest": "Full Stack Developer",
    }, follow_redirects=True)


@pytest.fixture()
def register_student():
    return register
