from decimal import Decimal

from sqlalchemy import inspect

from sgdt.database import create_database_engine, create_session_factory, initialize_database, session_scope
from sgdt.models import Asset, BusinessCriticality, DebtItem, DebtStatus, DebtTaxonomyMacro, User, UserRole


def test_database_schema_contains_required_tables() -> None:
    engine = create_database_engine("sqlite:///:memory:")

    initialize_database(engine)

    assert set(inspect(engine).get_table_names()) == {"assets", "debt_items", "users"}


def test_debt_item_uses_required_taxonomy_and_default_status() -> None:
    engine = create_database_engine("sqlite:///:memory:")
    initialize_database(engine)
    session_factory = create_session_factory(engine)

    with session_scope(session_factory) as session:
        asset = Asset(name="Systeme critique A", business_criticality=BusinessCriticality.CRITICAL)
        user = User(name="Alice", role=UserRole.DEVELOPER)
        session.add_all([asset, user])
        session.flush()

        session.add(
            DebtItem(
                title="Couplage excessif module paiement",
                description="Dette de conception representative.",
                taxonomy_macro=DebtTaxonomyMacro.DESIGN,
                effort_person_days=Decimal("3.00"),
                principal_amount=Decimal("1500.00"),
                annual_interest_amount=Decimal("300.00"),
                asset_id=asset.id,
                created_by_user_id=user.id,
            )
        )

    with session_scope(session_factory) as session:
        item = session.query(DebtItem).one()

        assert item.taxonomy_macro == DebtTaxonomyMacro.DESIGN
        assert item.status == DebtStatus.NEW
        assert item.asset.business_criticality == BusinessCriticality.CRITICAL
