import pytest
from fastapi import status

from app.models import (
    DemoDoctor,
    DemoMedicine,
    DoctorProfile,
    Role,
    User,
)
from app.security import create_access_token, hash_password


@pytest.fixture()
def portal_accounts(db):
    patient = User(
        email="portal-patient@example.com",
        password_hash=hash_password("password123"),
        full_name="Portal Patient",
        role=Role.patient,
        is_approved=True,
    )
    doctor = User(
        email="portal-doctor@example.com",
        password_hash=hash_password("password123"),
        full_name="Approved Doctor",
        role=Role.doctor,
        is_approved=True,
    )
    pending_doctor = User(
        email="pending-doctor@example.com",
        password_hash=hash_password("password123"),
        full_name="Pending Doctor",
        role=Role.doctor,
        is_approved=False,
    )
    outsider = User(
        email="outsider@example.com",
        password_hash=hash_password("password123"),
        full_name="Outsider",
        role=Role.patient,
        is_approved=True,
    )
    db.add_all([patient, doctor, pending_doctor, outsider])
    db.flush()
    db.add_all(
        [
            DoctorProfile(
                user_id=doctor.id,
                pmdc_number="PMDC-PORTAL-1",
                specialty="Family medicine",
                city="Lahore",
            ),
            DoctorProfile(
                user_id=pending_doctor.id,
                pmdc_number="PMDC-PORTAL-2",
                specialty="Cardiology",
                city="Karachi",
            ),
            DemoMedicine(
                brand_name="Demo Paracetamol",
                generic_name="paracetamol",
                source="DEMO DATA - not medical advice",
            ),
            DemoDoctor(
                display_name="Demo Doctor - Lahore 01",
                city="Lahore",
                specialty="Family medicine (demo)",
                clinic_label="Sample clinic (demo)",
            ),
        ]
    )
    db.commit()
    return {
        "patient": patient,
        "doctor": doctor,
        "pending_doctor": pending_doctor,
        "outsider": outsider,
    }


def bearer(user):
    token = create_access_token(user.id, user.role.value)
    return {"Authorization": f"Bearer {token}"}


def test_portal_catalog_requires_patient_login(client):
    assert client.get("/api/medicines").status_code == status.HTTP_401_UNAUTHORIZED
    assert client.get("/api/doctors").status_code == status.HTTP_401_UNAUTHORIZED


def test_patient_sees_demo_medicines_and_local_doctor_list(client, portal_accounts):
    headers = bearer(portal_accounts["patient"])

    medicine_response = client.get("/api/medicines?q=paracetamol", headers=headers)
    assert medicine_response.status_code == 200
    medicines = medicine_response.json()
    assert len(medicines) == 1
    assert medicines[0]["source"] == "DEMO DATA - not medical advice"

    doctors_response = client.get("/api/doctors", headers=headers)
    assert doctors_response.status_code == 200
    doctors = doctors_response.json()
    demo_doctor = next(item for item in doctors if item["is_demo"])
    approved_doctor = next(item for item in doctors if item["user_id"])
    assert demo_doctor["city"] == "Lahore"
    assert demo_doctor["can_chat"] is False
    assert approved_doctor["can_chat"] is True
    assert approved_doctor["specialty"] == "Family medicine"
    assert all(item["full_name"] != "Pending Doctor" for item in doctors)


def test_unapproved_doctor_can_view_own_profile_status(client, portal_accounts):
    response = client.get(
        "/api/doctor/profile", headers=bearer(portal_accounts["pending_doctor"])
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["is_approved"] is False


def test_patient_and_approved_doctor_can_exchange_messages(
    client, portal_accounts
):
    patient = portal_accounts["patient"]
    doctor = portal_accounts["doctor"]
    conversation_response = client.post(
        "/api/chat/conversations",
        json={"doctor_id": doctor.id},
        headers=bearer(patient),
    )
    assert conversation_response.status_code == status.HTTP_201_CREATED
    conversation_id = conversation_response.json()["id"]

    message_response = client.post(
        f"/api/chat/conversations/{conversation_id}/messages",
        json={"body": "Hello, I would like to ask a question."},
        headers=bearer(patient),
    )
    assert message_response.status_code == status.HTTP_201_CREATED

    doctor_messages = client.get(
        f"/api/chat/conversations/{conversation_id}/messages",
        headers=bearer(doctor),
    )
    assert doctor_messages.status_code == status.HTTP_200_OK
    assert doctor_messages.json()[0]["body"] == "Hello, I would like to ask a question."


def test_chat_rejects_unknown_doctor_and_nonparticipant(client, portal_accounts):
    patient = portal_accounts["patient"]
    response = client.post(
        "/api/chat/conversations",
        json={"doctor_id": 99999},
        headers=bearer(patient),
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND

    doctor = portal_accounts["doctor"]
    conversation = client.post(
        "/api/chat/conversations",
        json={"doctor_id": doctor.id},
        headers=bearer(patient),
    ).json()

    hidden = client.get(
        f"/api/chat/conversations/{conversation['id']}/messages",
        headers=bearer(portal_accounts["outsider"]),
    )
    assert hidden.status_code == status.HTTP_404_NOT_FOUND


def test_chat_rejects_blank_message(client, portal_accounts):
    patient = portal_accounts["patient"]
    doctor = portal_accounts["doctor"]
    conversation = client.post(
        "/api/chat/conversations",
        json={"doctor_id": doctor.id},
        headers=bearer(patient),
    ).json()

    response = client.post(
        f"/api/chat/conversations/{conversation['id']}/messages",
        json={"body": "   "},
        headers=bearer(patient),
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
