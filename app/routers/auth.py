from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..limiting import limiter
from ..models import DoctorProfile, Role, User
from ..schemas import SignupIn, TokenOut, UserOut
from ..security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=UserOut, status_code=201)
@limiter.limit("10/minute")
def signup(request: Request, data: SignupIn, db: Session = Depends(get_db)):
    role = Role(data.role)
    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        role=role,
        is_approved=(role == Role.patient),  # doctor ko admin approve karega
    )
    db.add(user)
    try:
        if role == Role.doctor:
            db.flush()
            db.add(
                DoctorProfile(
                    user_id=user.id,
                    pmdc_number=data.pmdc_number.strip(),
                    specialty=data.specialty.strip() if data.specialty else None,
                    city=data.city.strip() if data.city else None,
                )
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Email or PMDC number already registered"
        )
    return user


@router.post("/login", response_model=TokenOut)
@limiter.limit("10/minute")
def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    ok = verify_password(form.password, user.password_hash if user else None)
    if not user or not ok or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    return TokenOut(access_token=create_access_token(user.id, user.role.value))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user