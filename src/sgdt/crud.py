"""CRUD and query helpers for SGDT.

The functions in this module keep SQLAlchemy session handling explicit so they
can be reused from Streamlit, tests, and future API endpoints.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from sgdt.calculations import STANDARD_DAILY_RATE, calculate_financials
from sgdt.models import Asset, BusinessCriticality, DebtItem, DebtStatus, DebtTaxonomyMacro, User, UserRole


@dataclass(frozen=True)
class DebtItemInput:
    """Validated input needed to create a SGDT debt item."""

    title: str
    description: str | None
    taxonomy_macro: DebtTaxonomyMacro
    effort_person_days: Decimal
    asset_id: int
    created_by_user_id: int | None = None
    daily_rate: Decimal = STANDARD_DAILY_RATE
    annual_interest_rate: Decimal | None = None


def create_asset(session: Session, *, name: str, business_criticality: BusinessCriticality) -> Asset:
    """Create a business/technical asset."""

    if not name.strip():
        raise ValueError("Le nom de l'actif est obligatoire.")

    asset = Asset(name=name.strip(), business_criticality=business_criticality)
    session.add(asset)
    session.flush()
    return asset


def get_or_create_asset(session: Session, *, name: str, business_criticality: BusinessCriticality) -> Asset:
    """Return an existing asset by name or create it."""

    normalized_name = name.strip()
    if not normalized_name:
        raise ValueError("Le nom de l'actif est obligatoire.")

    existing = session.scalar(select(Asset).where(Asset.name == normalized_name))
    if existing is not None:
        return existing
    return create_asset(session, name=normalized_name, business_criticality=business_criticality)


def create_user(session: Session, *, name: str, role: UserRole) -> User:
    """Create a SGDT user."""

    if not name.strip():
        raise ValueError("Le nom de l'utilisateur est obligatoire.")

    user = User(name=name.strip(), role=role)
    session.add(user)
    session.flush()
    return user


def get_or_create_user(session: Session, *, name: str, role: UserRole) -> User:
    """Return an existing user by exact name and role or create it."""

    normalized_name = name.strip()
    if not normalized_name:
        raise ValueError("Le nom de l'utilisateur est obligatoire.")

    existing = session.scalar(select(User).where(User.name == normalized_name, User.role == role))
    if existing is not None:
        return existing
    return create_user(session, name=normalized_name, role=role)


def create_debt_item(session: Session, data: DebtItemInput) -> DebtItem:
    """Create a debt item and calculate principal/interest from effort."""

    if not data.title.strip():
        raise ValueError("Le titre de la dette est obligatoire.")

    financials = (
        calculate_financials(data.effort_person_days, daily_rate=data.daily_rate)
        if data.annual_interest_rate is None
        else calculate_financials(
            data.effort_person_days,
            daily_rate=data.daily_rate,
            annual_interest_rate=data.annual_interest_rate,
        )
    )
    debt_item = DebtItem(
        title=data.title.strip(),
        description=data.description.strip() if data.description else None,
        taxonomy_macro=data.taxonomy_macro,
        effort_person_days=financials.effort_person_days,
        principal_amount=financials.principal_amount,
        annual_interest_amount=financials.annual_interest_amount,
        status=DebtStatus.NEW,
        asset_id=data.asset_id,
        created_by_user_id=data.created_by_user_id,
    )
    session.add(debt_item)
    session.flush()
    return debt_item


def list_assets(session: Session) -> list[Asset]:
    """List assets alphabetically."""

    return list(session.scalars(select(Asset).order_by(Asset.name)))


def list_users(session: Session) -> list[User]:
    """List users alphabetically."""

    return list(session.scalars(select(User).order_by(User.name)))


def list_debt_items(
    session: Session,
    *,
    taxonomy_macro: DebtTaxonomyMacro | None = None,
    status: DebtStatus | None = None,
) -> list[DebtItem]:
    """List debt items with optional taxonomy/status filters."""

    statement: Select[tuple[DebtItem]] = select(DebtItem).options(
        selectinload(DebtItem.asset),
        selectinload(DebtItem.created_by),
    )
    if taxonomy_macro is not None:
        statement = statement.where(DebtItem.taxonomy_macro == taxonomy_macro)
    if status is not None:
        statement = statement.where(DebtItem.status == status)
    statement = statement.order_by(DebtItem.created_at.desc(), DebtItem.id.desc())
    return list(session.scalars(statement))


def get_debt_item(session: Session, debt_item_id: int) -> DebtItem | None:
    """Fetch one debt item with relationships loaded."""

    return session.scalar(
        select(DebtItem)
        .options(selectinload(DebtItem.asset), selectinload(DebtItem.created_by))
        .where(DebtItem.id == debt_item_id)
    )


def ensure_seed_data(session: Session) -> None:
    """Seed local demo records if the database is empty."""

    seed_demo_data(session)


def seed_demo_data(session: Session) -> None:
    """Create minimal demo data when the local database is empty."""

    asset_count = session.scalar(select(func.count()).select_from(Asset)) or 0
    if asset_count:
        return

    paiement = create_asset(session, name="Systeme de paiement", business_criticality=BusinessCriticality.CRITICAL)
    portail = create_asset(session, name="Portail citoyen", business_criticality=BusinessCriticality.HIGH)
    donnees = create_asset(session, name="Plateforme donnees", business_criticality=BusinessCriticality.MEDIUM)

    dev = create_user(session, name="Developpeur demo", role=UserRole.DEVELOPER)
    manager = create_user(session, name="Gestionnaire demo", role=UserRole.MANAGER)

    create_debt_item(
        session,
        DebtItemInput(
            title="Couplage eleve dans le module de paiement",
            description="Refactoriser les dependances directes vers les fournisseurs externes.",
            taxonomy_macro=DebtTaxonomyMacro.DESIGN,
            effort_person_days=Decimal("6"),
            asset_id=paiement.id,
            created_by_user_id=dev.id,
        ),
    )
    create_debt_item(
        session,
        DebtItemInput(
            title="Tests de regression incomplets",
            description="Ajouter des tests automatises sur les parcours critiques.",
            taxonomy_macro=DebtTaxonomyMacro.TESTS,
            effort_person_days=Decimal("4"),
            asset_id=portail.id,
            created_by_user_id=manager.id,
        ),
    )
    create_debt_item(
        session,
        DebtItemInput(
            title="Pipeline de build lent",
            description="Optimiser les etapes redondantes du pipeline CI.",
            taxonomy_macro=DebtTaxonomyMacro.BUILD,
            effort_person_days=Decimal("2.5"),
            asset_id=donnees.id,
            created_by_user_id=dev.id,
        ),
    )
