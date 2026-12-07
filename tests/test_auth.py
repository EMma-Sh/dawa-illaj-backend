from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.config import settings
from app.security import decode_token, verify_password


def signup(client, email="a@example.com", role="patient", password="password123"):
    return client.post("/auth/signup", json={
        "email": email, "password": password,
        "full_name": "Test User", "role": role,
    })


def test_signup_cannot_create_admin(client):
    assert signup(client, role="admin").status_code == 422


def test_signup_patient_ok_and_no_password_in_response(client):
    r = signup(client)
    assert r.status_code == 201
    assert "password" not in r.text
    assert r.json()["is_approved"] is True


def test_duplicate_email_returns_409(client):
    signup(client)
    assert signup(client).status_code == 409


def test_doctor_signup_saves_profile(client, db):
    response = client.post(
        "/auth/signup",
        json={
            "email": "doctor@example.com",
            "password": "password123",
            "full_name": "Doctor Example",
            "role": "doctor",
            "pmdc_number": "PMDC-1001",
            "specialty": "Family medicine",
            "city": "Lahore",
        },
    )
    assert response.status_code == 201
    assert response.json()["is_approved"] is False

    from app.models import DoctorProfile

    profile = db.get(DoctorProfile, response.json()["id"])
    assert profile is not None
    assert profile.pmdc_number == "PMDC-1001"
    assert profile.city == "Lahore"


def test_duplicate_doctor_pmdc_returns_409(client):
    doctor_data = {
        "password": "password123",
        "full_name": "Doctor Example",
        "role": "doctor",
        "pmdc_number": "PMDC-DUPLICATE",
    }
    first = client.post(
        "/auth/signup",
        json={"email": "first-doctor@example.com", **doctor_data},
    )
    second = client.post(
        "/auth/signup",
        json={"email": "second-doctor@example.com", **doctor_data},
    )
    assert first.status_code == 201
    assert second.status_code == 409


def test_signup_strips_full_name(client):
    response = client.post(
        "/auth/signup",
        json={
            "email": "trim@example.com",
            "password": "password123",
            "full_name": "  Test User  ",
            "role": "patient",
        },
    )
    assert response.status_code == 201
    assert response.json()["full_name"] == "Test User"


def test_signup_rejects_whitespace_only_name(client):
    response = client.post(
        "/auth/signup",
        json={
            "email": "blank@example.com",
            "password": "password123",
            "full_name": "   ",
            "role": "patient",
        },
    )
    assert response.status_code == 422


def test_verify_password_rejects_invalid_hash():
    assert verify_password("password123", "not-an-argon2-hash") is False


@pytest.mark.parametrize(
    "payload",
    [
        {"exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        {"sub": "1"},
    ],
)
def test_decode_token_requires_exp_and_sub(payload):
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_token(token)


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "origin",
    [
        "https://mera-ilaj-hub-avgu.vercel.app",
        "https://mera-ilaj-hub-avgu-o3axlgau-emma-shs-projects.vercel.app",
        "https://mera-ilaj-hub.vercel.app",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ],
)
def test_cors_preflight_allows_frontend_origins(client, origin):
    response = client.options(
        "/auth/signup",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,accept",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers
    allowed_methods = {
        method.strip()
        for method in response.headers["access-control-allow-methods"].split(",")
    }
    assert {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}.issubset(allowed_methods)
    allowed_headers = response.headers["access-control-allow-headers"].lower()
    assert {"authorization", "content-type", "accept"}.issubset(
        {header.strip() for header in allowed_headers.split(",")}
    )