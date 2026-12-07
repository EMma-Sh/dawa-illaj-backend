from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, require_role
from ..models import (
    ChatMessage,
    Conversation,
    DemoDoctor,
    DemoMedicine,
    DoctorProfile,
    Role,
    User,
)
from ..schemas import (
    ChatMessageCreate,
    ChatMessageOut,
    ConversationCreate,
    ConversationOut,
    DoctorDirectoryOut,
    DoctorProfileOut,
    MedicineOut,
    UserOut,
)

router = APIRouter(prefix="/api", tags=["patient and doctor portal"])


@router.get("/medicines", response_model=list[MedicineOut])
def list_medicines(
    q: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    user: User = Depends(require_role(Role.patient)),
):
    query = select(DemoMedicine)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.where(
            or_(
                DemoMedicine.brand_name.ilike(term),
                DemoMedicine.generic_name.ilike(term),
            )
        )
    return db.scalars(query.order_by(DemoMedicine.brand_name)).all()


@router.get("/doctors", response_model=list[DoctorDirectoryOut])
def list_doctors(
    db: Session = Depends(get_db),
    user: User = Depends(require_role(Role.patient)),
):
    listings: list[DoctorDirectoryOut] = []
    real_doctors = db.execute(
        select(User, DoctorProfile)
        .outerjoin(DoctorProfile, DoctorProfile.user_id == User.id)
        .where(
            User.role == Role.doctor,
            User.is_active.is_(True),
            User.is_approved.is_(True),
        )
        .order_by(User.full_name)
    )
    for doctor, profile in real_doctors:
        listings.append(
            DoctorDirectoryOut(
                id=str(doctor.id),
                user_id=doctor.id,
                full_name=doctor.full_name,
                specialty=profile.specialty if profile else None,
                city=profile.city if profile else None,
                clinic_label=None,
                is_demo=False,
                can_chat=True,
                notice=None,
            )
        )

    for doctor in db.scalars(select(DemoDoctor).order_by(DemoDoctor.city, DemoDoctor.id)):
        listings.append(
            DoctorDirectoryOut(
                id=f"demo-{doctor.id}",
                user_id=None,
                full_name=doctor.display_name,
                specialty=doctor.specialty,
                city=doctor.city,
                clinic_label=doctor.clinic_label,
                is_demo=True,
                can_chat=False,
                notice=doctor.notice,
            )
        )
    return listings


@router.get("/patient/profile", response_model=UserOut)
def patient_profile(user: User = Depends(require_role(Role.patient))):
    return user


@router.get("/doctor/profile", response_model=DoctorProfileOut)
def doctor_profile(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != Role.doctor:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed for your role")
    profile = db.get(DoctorProfile, user.id)
    return DoctorProfileOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.value,
        is_approved=user.is_approved,
        pmdc_number=profile.pmdc_number if profile else None,
        specialty=profile.specialty if profile else None,
        city=profile.city if profile else None,
    )


def _conversation_response(db: Session, conversation: Conversation) -> ConversationOut:
    patient = db.get(User, conversation.patient_id)
    doctor = db.get(User, conversation.doctor_id)
    if patient is None or doctor is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation participant not found")
    return ConversationOut(
        id=conversation.id,
        patient_id=conversation.patient_id,
        doctor_id=conversation.doctor_id,
        patient_name=patient.full_name,
        doctor_name=doctor.full_name,
        created_at=conversation.created_at,
    )


def _get_participant_conversation(
    db: Session, conversation_id: int, user_id: int
) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or user_id not in (
        conversation.patient_id,
        conversation.doctor_id,
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return conversation


@router.post("/chat/conversations", response_model=ConversationOut, status_code=201)
def start_conversation(
    data: ConversationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(Role.patient)),
):
    doctor = db.get(User, data.doctor_id)
    if (
        doctor is None
        or doctor.role != Role.doctor
        or not doctor.is_active
        or not doctor.is_approved
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approved doctor not found")

    conversation = db.scalar(
        select(Conversation).where(
            Conversation.patient_id == user.id,
            Conversation.doctor_id == doctor.id,
        )
    )
    if conversation is None:
        conversation = Conversation(patient_id=user.id, doctor_id=doctor.id)
        db.add(conversation)
        try:
            db.commit()
        except IntegrityError:
            # The unique pair prevents duplicate threads if two start requests race.
            db.rollback()
            conversation = db.scalar(
                select(Conversation).where(
                    Conversation.patient_id == user.id,
                    Conversation.doctor_id == doctor.id,
                )
            )
            if conversation is None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "Could not start conversation"
                )
        else:
            db.refresh(conversation)
    return _conversation_response(db, conversation)


@router.get("/chat/conversations", response_model=list[ConversationOut])
def list_conversations(
    db: Session = Depends(get_db),
    user: User = Depends(require_role(Role.patient, Role.doctor)),
):
    conversations = db.scalars(
        select(Conversation)
        .where(
            or_(
                Conversation.patient_id == user.id,
                Conversation.doctor_id == user.id,
            )
        )
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
    ).all()
    return [_conversation_response(db, item) for item in conversations]


@router.get(
    "/chat/conversations/{conversation_id}/messages",
    response_model=list[ChatMessageOut],
)
def list_messages(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(Role.patient, Role.doctor)),
):
    _get_participant_conversation(db, conversation_id, user.id)
    return db.scalars(
        select(ChatMessage)
        .where(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.created_at, ChatMessage.id)
    ).all()


@router.post(
    "/chat/conversations/{conversation_id}/messages",
    response_model=ChatMessageOut,
    status_code=201,
)
def send_message(
    conversation_id: int,
    data: ChatMessageCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(Role.patient, Role.doctor)),
):
    _get_participant_conversation(db, conversation_id, user.id)
    message = ChatMessage(
        conversation_id=conversation_id,
        sender_id=user.id,
        body=data.body,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message
