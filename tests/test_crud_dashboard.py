from decimal import Decimal

import pytest

from sgdt.calculations import calculate_financials, calculate_principal
from sgdt.crud import DebtItemInput, create_asset, create_debt_item, create_user, list_debt_items
from sgdt.dashboard_data import build_developer_dashboard, build_executive_dashboard, build_manager_dashboard
from sgdt.database import create_database_engine, create_session_factory, initialize_database, session_scope
from sgdt.models import BusinessCriticality, DebtTaxonomyMacro, UserRole


@pytest.fixture
def session_factory():
    engine = create_database_engine("sqlite:///:memory:")
    initialize_database(engine)
    return create_session_factory(engine)


def test_calculate_financials_uses_standard_daily_rate() -> None:
    financials = calculate_financials(Decimal("2.5"))

    assert financials.principal_amount == Decimal("1250.00")
    assert financials.annual_interest_amount == Decimal("250.00")


def test_calculate_principal_rejects_invalid_effort() -> None:
    with pytest.raises(ValueError):
        calculate_principal(Decimal("0"))


def test_create_debt_item_calculates_principal_and_interest(session_factory) -> None:
    with session_scope(session_factory) as session:
        asset = create_asset(session, name="Systeme paiement", business_criticality=BusinessCriticality.CRITICAL)
        user = create_user(session, name="Alice", role=UserRole.DEVELOPER)

        debt_item = create_debt_item(
            session,
            DebtItemInput(
                title="Dette tests",
                description="Tests manquants",
                taxonomy_macro=DebtTaxonomyMacro.TESTS,
                effort_person_days=Decimal("4"),
                asset_id=asset.id,
                created_by_user_id=user.id,
            ),
        )

        assert debt_item.principal_amount == Decimal("2000.00")
        assert debt_item.annual_interest_amount == Decimal("400.00")


def test_dashboard_builders_return_role_specific_data(session_factory) -> None:
    with session_scope(session_factory) as session:
        asset = create_asset(session, name="Portail citoyen", business_criticality=BusinessCriticality.HIGH)
        user = create_user(session, name="Bob", role=UserRole.MANAGER)
        create_debt_item(
            session,
            DebtItemInput(
                title="Pipeline lent",
                description=None,
                taxonomy_macro=DebtTaxonomyMacro.BUILD,
                effort_person_days=Decimal("3"),
                asset_id=asset.id,
                created_by_user_id=user.id,
            ),
        )
        items = list_debt_items(session)

        executive = build_executive_dashboard(items)
        manager = build_manager_dashboard(items)
        developer = build_developer_dashboard(items)

        assert executive.total_principal == Decimal("1500.00")
        assert executive.debt_by_criticality == {"Élevée": Decimal("1500.00")}
        assert manager.debt_by_asset == {"Portail citoyen": Decimal("1500.00")}
        assert manager.risk_effort_matrix[0]["Taxonomie"] == "Build"
        assert developer.taxonomy_counts == {"Build": 1}
        assert developer.items[0]["ADO ID"] is None
