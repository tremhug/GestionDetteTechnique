"""SQLAlchemy data model for the SGDT application.

The model intentionally keeps the persistence layer portable: SQLite is the
initial database target, while SQLAlchemy typed mappings and standard column
types keep a future PostgreSQL or Azure SQL migration straightforward.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum as PythonEnum

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all SGDT ORM models."""


class BusinessCriticality(str, PythonEnum):
    """Business criticality levels for technical assets."""

    LOW = "Faible"
    MEDIUM = "Moyenne"
    HIGH = "Élevée"
    CRITICAL = "Critique"


class UserRole(str, PythonEnum):
    """Supported SGDT roles used for dashboard drill-downs."""

    DEVELOPER = "Développeur"
    MANAGER = "Gestionnaire"
    EXECUTIVE = "Exécutif"


class DebtTaxonomyMacro(str, PythonEnum):
    """Macro categories from Li's technical debt taxonomy (2015)."""

    REQUIREMENTS = "Exigences"
    ARCHITECTURE = "Architecture"
    DESIGN = "Conception"
    CODE = "Code"
    TESTS = "Tests"
    BUILD = "Build"
    DOCUMENTATION = "Documentation"
    INFRASTRUCTURE = "Infrastructure"
    VERSIONING = "Versionnage"


class DebtStatus(str, PythonEnum):
    """Lifecycle states for a debt item inside SGDT."""

    NEW = "Nouveau"
    IN_ADO = "Dans ADO"
    REMEDIATED = "Remédié"


class TimestampMixin:
    """Common audit columns for operational tables."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )


def enum_values(enum_class: type[PythonEnum]) -> list[str]:
    """Persist the explicit French enum values instead of Python member names."""

    return [item.value for item in enum_class]


class Asset(TimestampMixin, Base):
    """Business or technical asset that can accumulate technical debt."""

    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    business_criticality: Mapped[BusinessCriticality] = mapped_column(
        Enum(BusinessCriticality, native_enum=False, length=32, values_callable=enum_values),
        nullable=False,
    )

    debt_items: Mapped[list[DebtItem]] = relationship(
        back_populates="asset",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"Asset(id={self.id!r}, name={self.name!r}, business_criticality={self.business_criticality!r})"


class User(TimestampMixin, Base):
    """Application user with a role used by the Streamlit dashboards."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, native_enum=False, length=32, values_callable=enum_values),
        nullable=False,
    )

    reported_debt_items: Mapped[list[DebtItem]] = relationship(
        back_populates="created_by",
        foreign_keys="DebtItem.created_by_user_id",
    )

    def __repr__(self) -> str:
        return f"User(id={self.id!r}, name={self.name!r}, role={self.role!r})"


class DebtItem(TimestampMixin, Base):
    """Technical debt item classified with Li's macro taxonomy."""

    __tablename__ = "debt_items"
    __table_args__ = (
        CheckConstraint("effort_person_days > 0", name="ck_debt_items_effort_positive"),
        CheckConstraint("principal_amount >= 0", name="ck_debt_items_principal_non_negative"),
        CheckConstraint("annual_interest_amount >= 0", name="ck_debt_items_interest_non_negative"),
        Index("ix_debt_items_taxonomy_status", "taxonomy_macro", "status"),
        Index("ix_debt_items_asset_status", "asset_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    taxonomy_macro: Mapped[DebtTaxonomyMacro] = mapped_column(
        Enum(DebtTaxonomyMacro, native_enum=False, length=32, values_callable=enum_values),
        nullable=False,
        index=True,
    )
    effort_person_days: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    principal_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    annual_interest_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[DebtStatus] = mapped_column(
        Enum(DebtStatus, native_enum=False, length=32, values_callable=enum_values),
        nullable=False,
        default=DebtStatus.NEW,
        server_default=DebtStatus.NEW.value,
        index=True,
    )
    azure_devops_work_item_id: Mapped[int | None] = mapped_column(nullable=True, unique=True, index=True)

    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    asset: Mapped[Asset] = relationship(back_populates="debt_items")
    created_by: Mapped[User | None] = relationship(
        back_populates="reported_debt_items",
        foreign_keys=[created_by_user_id],
    )

    def __repr__(self) -> str:
        return (
            "DebtItem("
            f"id={self.id!r}, title={self.title!r}, taxonomy_macro={self.taxonomy_macro!r}, "
            f"status={self.status!r}, asset_id={self.asset_id!r}, "
            f"azure_devops_work_item_id={self.azure_devops_work_item_id!r})"
        )
