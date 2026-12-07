from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


class DemoMedicine(Base):
    __tablename__ = "demo_medicines"

    id: Mapped[int] = mapped_column(primary_key=True)
    brand_name: Mapped[str] = mapped_column(String(100), unique=True)
    generic_name: Mapped[str] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(
        String(80), default="DEMO DATA - not medical advice"
    )


class DemoDoctor(Base):
    __tablename__ = "demo_doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80))
    specialty: Mapped[str] = mapped_column(String(100))
    clinic_label: Mapped[str] = mapped_column(String(120))
    notice: Mapped[str] = mapped_column(
        String(120), default="DEMO PROFILE - not a real doctor"
    )
