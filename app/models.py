from datetime import datetime

from sqlalchemy import (
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)

from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Internship(Base):
    __tablename__ = "internships"

    __table_args__ = (
        UniqueConstraint(
            "source",
            "source_id",
            name="uq_internship_source_source_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    source: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="jooble",
    )

    source_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        index=True,
    )

    company: Mapped[str | None] = mapped_column(
        String(255)
    )

    location: Mapped[str | None] = mapped_column(
        String(255),
        index=True,
    )

    city: Mapped[str | None] = mapped_column(
        String(120),
        index=True,
    )

    state: Mapped[str | None] = mapped_column(
        String(80)
    )

    modality: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="nao_informado",
        index=True,
    )

    area: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="nao_informado",
        index=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text
    )

    salary: Mapped[str | None] = mapped_column(
        String(255)
    )

    url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
  )
  
