import enum
from datetime import datetime

from sqlalchemy import ARRAY, Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class CustomerType(str, enum.Enum):
    NL = "nl"                    # Dutch business
    EU_BUSINESS = "eu_business"  # business in another EU member state
    NON_EU = "non_eu"            # business or person outside the EU
    PRIVATE = "private"          # private individual (consumer)


class AddressKind(str, enum.Enum):
    BILLING = "billing"
    DELIVERY = "delivery"


class ActivityKind(str, enum.Enum):
    NOTE = "note"
    CALL = "call"
    EMAIL = "email"
    MEETING = "meeting"


def _enum(e: type[enum.Enum], name: str) -> Enum:
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x])


class Relation(Base):
    __tablename__ = "relations"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str | None] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    is_company: Mapped[bool] = mapped_column(Boolean, default=True)
    is_customer: Mapped[bool] = mapped_column(Boolean, default=True)
    is_supplier: Mapped[bool] = mapped_column(Boolean, default=False)
    customer_type: Mapped[CustomerType] = mapped_column(_enum(CustomerType, "customer_type"), default=CustomerType.NL)
    email: Mapped[str] = mapped_column(String(254), default="")
    invoice_email: Mapped[str] = mapped_column(String(254), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    website: Mapped[str] = mapped_column(String(200), default="")
    kvk_number: Mapped[str] = mapped_column(String(8), default="")
    vat_number: Mapped[str] = mapped_column(String(20), default="")
    country: Mapped[str] = mapped_column(String(2), default="NL")
    language: Mapped[str] = mapped_column(String(2), default="nl", server_default="nl")  # invoice language
    payment_term_days: Mapped[int | None] = mapped_column(Integer)
    iban: Mapped[str] = mapped_column(String(34), default="")
    bic: Mapped[str] = mapped_column(String(11), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # VIES check result
    vies_valid: Mapped[bool | None] = mapped_column(Boolean)
    vies_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    vies_name: Mapped[str | None] = mapped_column(String(300))
    vies_address: Mapped[str | None] = mapped_column(String(500))
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    addresses: Mapped[list["Address"]] = relationship(
        back_populates="relation", cascade="all, delete-orphan", order_by="Address.id")
    contacts: Mapped[list["ContactPerson"]] = relationship(
        back_populates="relation", cascade="all, delete-orphan", order_by="ContactPerson.id")


class Address(Base):
    __tablename__ = "relation_addresses"

    id: Mapped[int] = mapped_column(primary_key=True)
    relation_id: Mapped[int] = mapped_column(ForeignKey("relations.id", ondelete="CASCADE"), index=True)
    kind: Mapped[AddressKind] = mapped_column(_enum(AddressKind, "address_kind"))
    street: Mapped[str] = mapped_column(String(200), default="")
    postal_code: Mapped[str] = mapped_column(String(20), default="")
    city: Mapped[str] = mapped_column(String(100), default="")
    country: Mapped[str] = mapped_column(String(2), default="NL")

    relation: Mapped[Relation] = relationship(back_populates="addresses")


class ContactPerson(Base):
    __tablename__ = "relation_contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    relation_id: Mapped[int] = mapped_column(ForeignKey("relations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    function: Mapped[str] = mapped_column(String(100), default="")
    email: Mapped[str] = mapped_column(String(254), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")

    relation: Mapped[Relation] = relationship(back_populates="contacts")


class RelationActivity(Base):
    """Manually logged timeline items: notes, calls, e-mails, meetings."""

    __tablename__ = "relation_activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    relation_id: Mapped[int] = mapped_column(ForeignKey("relations.id", ondelete="CASCADE"), index=True)
    kind: Mapped[ActivityKind] = mapped_column(_enum(ActivityKind, "activity_kind"))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    subject: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
