from pydantic import BaseModel, EmailStr


class MedicineOut(BaseModel):
    id: int
    brand_name: str
    generic_name: str
    source: str


class DoctorDirectoryOut(BaseModel):
    id: str
    user_id: int | None
    full_name: str
    specialty: str | None
    city: str | None
    clinic_label: str | None
    is_demo: bool
    can_chat: bool
    notice: str | None


class DoctorProfileOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: str
    is_approved: bool
    pmdc_number: str | None
    specialty: str | None
    city: str | None
