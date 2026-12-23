import io
from unittest.mock import Mock, patch

from app import create_app
from config import database_engine_options, normalize_database_url
from app.extensions import db
from app.models import LearningProgress, LearningRoadmap, RoadmapTopic, User


def test_public_auth_pages_render(client):
    for path in ("/", "/login", "/register", "/forgot-password"):
        assert client.get(path).status_code == 200
    registration_page = client.get("/register")
    assert b'minlength="7"' in registration_page.data
    assert b"At least 7 characters" in registration_page.data


def test_hosted_postgres_urls_use_psycopg_and_tls():
    url = normalize_database_url(
        "postgresql://postgres.projectref:encoded-password@pooler.example.test:5432/postgres"
    )
    assert url.startswith("postgresql+psycopg://")
    assert "sslmode=require" in url


def test_hosted_postgres_preserves_explicit_ssl_mode():
    url = normalize_database_url(
        "postgres://postgres:encoded-password@db.example.test:5432/postgres?sslmode=verify-full"
    )
    assert url.startswith("postgresql+psycopg://")
    assert "sslmode=verify-full" in url


def test_empty_database_url_keeps_local_sqlite_fallback():
    assert normalize_database_url("").startswith("sqlite:///")


def test_database_engine_options_follow_final_database_url():
    options = database_engine_options(
        "sqlite:///test.db",
        {"pool_pre_ping": True, "connect_args": {"connect_timeout": 10}},
    )
    assert "connect_args" not in options

    options = database_engine_options("postgresql+psycopg://user:pass@db.example.test/postgres")
    assert options["connect_args"] == {"connect_timeout": 10}


def test_registration_creates_hashed_password_and_profile(client, app):
    password = "abc123!"
    response = client.post("/register", data={
        "full_name": "A Student",
        "email": "student@example.com",
        "password": password,
        "confirm_password": password,
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        user = User.query.filter_by(email="student@example.com").one()
        assert user.password_hash != password
        assert user.check_password(password)
        assert user.profile is not None


def test_registration_rejects_password_shorter_than_seven_characters(client, app):
    response = client.post("/register", data={
        "full_name": "A Student",
        "email": "student@example.com",
        "password": "abc123",
        "confirm_password": "abc123",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"at least 7 characters" in response.data
    with app.app_context():
        assert User.query.filter_by(email="student@example.com").first() is None


def test_login_and_dashboard(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    client.post("/logout")
    response = client.post("/login", data={
        "email": "student@example.com", "password": "secure-password-123",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Welcome Back" in response.data


def test_dashboard_renders_saved_skills_and_assessment_score(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    with app.app_context():
        from app.models import Assessment, AssessmentResult, Skill, StudentSkill
        user = User.query.filter_by(email="student@example.com").one()
        skill = Skill(name="Python", category="Programming")
        db.session.add(skill)
        assessment = Assessment(title="Python Basics")
        db.session.add(assessment)
        db.session.flush()
        db.session.add(StudentSkill(user_id=user.id, skill=skill, current_level=75))
        db.session.add(AssessmentResult(user_id=user.id, assessment_id=assessment.id, score=82))
        db.session.commit()
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert b"Python" in response.data
    assert b">82<" in response.data
    assert b"Python Basics" in response.data
    assert b'<progress class="sidebar-progress-meter" max="100" value="75" aria-label="Skill readiness">75%</progress>' in response.data


def test_login_rejects_external_next_redirect(client):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    client.post("/logout")
    response = client.post("/login?next=https://example.com", data={
        "email": "student@example.com", "password": "secure-password-123",
    })
    assert response.status_code == 302
    assert response.location.endswith("/dashboard")


def test_password_reset_changes_password(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    with app.app_context():
        from app.models import User
        from app.routes.auth import _reset_serializer
        user = User.query.filter_by(email="student@example.com").one()
        token = _reset_serializer().dumps({"user_id": user.id, "password_hash": user.password_hash})
    reset_page = client.get(f"/reset-password/{token}")
    assert b'minlength="7"' in reset_page.data
    assert b"Use at least 7 characters" in reset_page.data
    response = client.post(f"/reset-password/{token}", data={
        "password": "abc123!",
        "confirm_password": "abc123!",
    }, follow_redirects=True)
    assert response.status_code == 200
    login_response = client.post("/login", data={
        "email": "student@example.com", "password": "abc123!",
    })
    assert login_response.status_code == 302


def test_private_pages_redirect_unauthenticated_user(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/login" in response.location


def test_settings_update_persists_student_profile(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    response = client.post("/settings", data={
        "full_name": "Updated Student",
        "email": "updated@example.com",
        "college_name": "New College",
        "branch": "Engineering",
        "year_of_study": "3",
        "career_interest": "Data Analyst",
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        from app.models import User
        user = User.query.filter_by(email="updated@example.com").one()
        assert user.full_name == "Updated Student"
        assert user.profile.college_name == "New College"
        assert user.profile.year_of_study == 3


def test_module_pages_render_after_signup(client):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    for path in (
        "/tutor", "/career", "/coding", "/interview", "/resume",
        "/placement", "/analytics", "/settings", "/skills", "/roadmap",
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        assert b'class="app-shell dashboard-shell"' in response.data
        assert b'class="topbar dashboard-topbar"' in response.data
        assert b'class="sidebar-close"' in response.data
        assert b"css/dashboard.css" in response.data


def test_career_dataset_seeds_careers_and_skills_idempotently(app):
    from app.models import CareerPath, Skill
    from app.services.career_catalog import CAREER_SKILLS
    from app.services.seed_data import seed_career_dataset

    expected_skills = {name for names in CAREER_SKILLS.values() for name in names}
    with app.app_context():
        first = seed_career_dataset()
        assert first == {"careers": len(CAREER_SKILLS), "skills": len(expected_skills)}
        assert CareerPath.query.filter_by(title="Cybersecurity Analyst").one().required_skills
        assert Skill.query.filter_by(name="Threat Modeling").one().category == "Cybersecurity"
        assert seed_career_dataset() == {"careers": 0, "skills": 0}


def test_expanded_career_catalog_is_available_in_skills_and_settings(client):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    skills_page = client.get("/skills")
    settings_page = client.get("/settings")
    assert b"Data Scientist" in skills_page.data
    assert b"Cybersecurity Analyst" in settings_page.data


def test_roadmap_progress_is_saved_and_owner_scoped(client, app, register_student):
    register_student(client)
    client.post("/roadmap", data={"title": "Full Stack Developer"})
    with app.app_context():
        topic = RoadmapTopic.query.first()
        topic_id = topic.id
    response = client.post(f"/roadmap/topics/{topic_id}/toggle")
    assert response.status_code == 200
    assert response.json["completed"] is True
    with app.app_context():
        assert LearningProgress.query.first().completed is True


def test_skill_levels_and_interview_answers_are_persisted(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    client.post("/skills/update", data={"skill": "Python", "level": "65"})
    started = client.post("/interview/start", data={"interview_type": "technical"})
    assert started.status_code == 200
    with app.app_context():
        from app.models import InterviewAnswer, InterviewQuestion, StudentSkill
        question_id = InterviewQuestion.query.first().id
        assert StudentSkill.query.first().current_level == 65
    response = client.post(f"/interview/answer/{question_id}", data={"answer": "I would explain the concept with an example."})
    assert response.status_code == 200
    with app.app_context():
        assert InterviewAnswer.query.first().feedback


def test_coding_submission_is_saved_without_execution(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    source_code = 'print("practice solution")'
    response = client.post("/coding/submit", data={
        "language": "Python",
        "source_code": source_code,
    })
    assert response.status_code == 302
    with app.app_context():
        from app.models import CodingSubmission
        submission = CodingSubmission.query.one()
        assert submission.language == "Python"
        assert submission.source_code == source_code
        assert "Execution is disabled" in submission.result


def test_resume_upload_extracts_and_saves_text_pdf(client, app):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    resources = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
    })
    page[NameObject("/Resources")] = resources
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 72 720 Td (Resume integration test) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    pdf = io.BytesIO()
    writer.write(pdf)
    pdf.seek(0)

    response = client.post("/resume/upload", data={
        "resume": (pdf, "resume.pdf"),
    }, content_type="multipart/form-data")
    assert response.status_code == 200
    assert b"Resume analyzed successfully" in response.data
    with app.app_context():
        from app.models import ResumeUpload
        upload = ResumeUpload.query.one()
        assert upload.filename == "resume.pdf"
        assert upload.extracted_text == "Resume integration test"
        assert upload.analysis


def test_ai_endpoint_identifies_demo_mode(client):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    response = client.post("/api/ai/tutor", json={"message": "Explain a loop"})
    assert response.status_code == 200
    assert response.json["mode"] == "demo"
    assert "Demo mode" in response.json["answer"]
    assert "A loop repeats a block" in response.json["answer"]


def test_ai_endpoint_reuses_conversation_for_followup_messages(client):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    with patch("app.routes.ai.respond", side_effect=[
        ("First reply", "demo"),
        ("Follow-up reply", "demo"),
    ]) as respond:
        first = client.post("/api/ai/tutor", json={"message": "First question"})
        conversation_id = first.json["conversation_id"]
        second = client.post("/api/ai/tutor", json={
            "message": "Follow-up question",
            "conversation_id": conversation_id,
        })

    assert first.status_code == second.status_code == 200
    assert second.json["conversation_id"] == conversation_id
    follow_up_context = respond.call_args_list[1].args[2]
    assert "Previous user: First question" in follow_up_context
    assert "Previous assistant: First reply" in follow_up_context


def test_ai_endpoint_rejects_non_string_messages_and_payloads(client):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    for payload in ({"message": 42}, {"message": ["Explain a loop"]}, ["unexpected"]):
        response = client.post("/api/ai/tutor", json=payload)
        assert response.status_code == 400
        assert response.json["error"] == "invalid_message"


def test_ai_endpoint_uses_configured_openai_chat_api(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    app.config.update(AI_API_KEY="test-api-key", AI_MODEL="test-model")
    response_payload = {"choices": [{"message": {"content": "A loop repeats a block of instructions."}}]}
    provider_response = Mock()
    provider_response.json.return_value = response_payload
    with patch("app.services.ai_service.requests.post", return_value=provider_response) as post:
        response = client.post("/api/ai/tutor", json={"message": "What is a loop?"})
    assert response.status_code == 200
    assert response.json["mode"] == "live"
    assert response.json["answer"] == response_payload["choices"][0]["message"]["content"]
    assert post.call_args.args[0] == "https://api.openai.com/v1/chat/completions"
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer test-api-key"
    assert "Loops and iteration" in post.call_args.kwargs["json"]["messages"][0]["content"]


def test_ai_endpoint_uses_local_ollama_without_api_key(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    app.config.update(
        AI_PROVIDER="ollama",
        AI_API_KEY="",
        AI_BASE_URL="http://127.0.0.1:11434/v1",
        AI_MODEL="qwen2.5:1.5b",
    )
    provider_response = Mock()
    provider_response.json.return_value = {
        "choices": [{"message": {"content": "A loop repeats a block of instructions."}}]
    }
    with patch("app.services.ai_service.requests.post", return_value=provider_response) as post:
        response = client.post("/api/ai/tutor", json={"message": "Explain a loop"})
    assert response.status_code == 200
    assert response.json["mode"] == "local"
    assert post.call_args.args[0] == "http://127.0.0.1:11434/v1/chat/completions"
    assert "Authorization" not in post.call_args.kwargs["headers"]
    assert post.call_args.kwargs["timeout"] == (5, 180)


def test_ai_career_agent_uses_curated_career_dataset_in_demo_mode(client):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    response = client.post(
        "/api/ai/career",
        json={"message": "What skills does a Data Scientist need?"},
    )
    assert response.status_code == 200
    assert response.json["mode"] == "demo"
    assert "Data Scientist career profile" in response.json["answer"]
    assert "Statistics" in response.json["answer"]


def test_health_endpoint_reports_database_and_ai_configuration(client, app):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json == {
        "status": "ok", "database": "connected", "database_engine": "sqlite", "ai": "demo",
    }
    app.config["AI_API_KEY"] = "test-api-key"
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json["ai"] == "configured"
    app.config.update(AI_PROVIDER="ollama", AI_API_KEY="")
    response = client.get("/api/health")
    assert response.json["ai"] == "local"


def test_health_endpoint_reports_unavailable_database(tmp_path):
    app = create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-secret-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'missing' / 'database.db'}",
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        "RATELIMIT_ENABLED": False,
    })
    response = app.test_client().get("/api/health")
    assert response.status_code == 503
    assert response.json["database"] == "unavailable"
    assert response.json["database_engine"] == "sqlite"


def test_resume_upload_rejects_non_pdf(client):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    response = client.post("/resume/upload", data={
        "resume": (io.BytesIO(b"not a pdf"), "resume.txt"),
    }, content_type="multipart/form-data", follow_redirects=True)
    assert response.status_code == 200
    assert b"Only PDF resumes are supported" in response.data


def test_resume_upload_requires_consent_before_sending_to_live_ai(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    app.config["AI_API_KEY"] = "test-api-key"
    response = client.post("/resume/upload", data={
        "resume": (io.BytesIO(b"resume bytes"), "resume.pdf"),
    }, content_type="multipart/form-data", follow_redirects=True)
    assert response.status_code == 200
    assert b"Confirm that you want the extracted resume text sent" in response.data


def test_resume_upload_requires_consent_for_local_ollama(client, app):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    app.config.update(AI_PROVIDER="ollama", AI_API_KEY="")
    response = client.post("/resume/upload", data={
        "resume": (io.BytesIO(b"resume bytes"), "resume.pdf"),
    }, content_type="multipart/form-data", follow_redirects=True)
    assert response.status_code == 200
    assert b"Confirm that you agree to process the extracted resume text locally with Ollama" in response.data


def test_resume_upload_rejects_invalid_pdf_content(client):
    client.post("/register", data={
        "full_name": "A Student", "email": "student@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    response = client.post("/resume/upload", data={
        "resume": (io.BytesIO(b"not actually a pdf"), "resume.pdf"),
    }, content_type="multipart/form-data", follow_redirects=True)
    assert response.status_code == 200
    assert b"Could not read this PDF" in response.data


def test_user_cannot_toggle_another_users_roadmap(client, app):
    client.post("/register", data={
        "full_name": "First Student", "email": "first@example.com",
        "password": "secure-password-123", "confirm_password": "secure-password-123",
    })
    with app.app_context():
        other = User(full_name="Other Student", email="other@example.com")
        other.set_password("secure-password-456")
        db.session.add(other)
        db.session.flush()
        roadmap = LearningRoadmap(user_id=other.id, title="Private roadmap")
        roadmap.topics = [RoadmapTopic(title="Private topic", position=1)]
        db.session.add(roadmap)
        db.session.commit()
        topic_id = roadmap.topics[0].id
    assert client.post(f"/roadmap/topics/{topic_id}/toggle").status_code == 404
