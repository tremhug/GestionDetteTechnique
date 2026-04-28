from decimal import Decimal

import pytest

from sgdt.ado_integration import (
    AzureDevOpsConfig,
    AzureDevOpsIntegrationError,
    MockAzureDevOpsClient,
    build_debt_item_description,
    build_debt_item_tags,
    create_ado_work_item_from_debt,
    sync_debt_item_status_from_ado,
)
from sgdt.database import create_database_engine, create_session_factory, initialize_database, session_scope
from sgdt.models import Asset, BusinessCriticality, DebtItem, DebtStatus, DebtTaxonomyMacro, User, UserRole


def create_debt_item() -> DebtItem:
    engine = create_database_engine("sqlite:///:memory:")
    initialize_database(engine)
    session_factory = create_session_factory(engine)

    with session_scope(session_factory) as session:
        asset = Asset(name="Systeme critique A", business_criticality=BusinessCriticality.CRITICAL)
        user = User(name="Alice", role=UserRole.DEVELOPER)
        session.add_all([asset, user])
        session.flush()
        debt_item = DebtItem(
            title="Couplage excessif module paiement",
            description="Dette <critique> de conception.",
            taxonomy_macro=DebtTaxonomyMacro.DESIGN,
            effort_person_days=Decimal("3.00"),
            principal_amount=Decimal("1500.00"),
            annual_interest_amount=Decimal("300.00"),
            asset_id=asset.id,
            created_by_user_id=user.id,
        )
        session.add(debt_item)
        session.flush()
        session.expunge(debt_item)

    debt_item._test_session_factory = session_factory  # type: ignore[attr-defined]
    return debt_item


def get_session_factory(debt_item: DebtItem):
    return debt_item._test_session_factory  # type: ignore[attr-defined]


def test_build_debt_item_payload_values() -> None:
    debt_item = create_debt_item()

    assert build_debt_item_tags(debt_item) == ["DetteTechnique", "Conception"]
    description = build_debt_item_description(debt_item)

    assert "Dette &lt;critique&gt; de conception." in description
    assert "3.00 jours/personne" in description
    assert "1500.00 $" in description


def test_create_ado_work_item_updates_local_debt_item() -> None:
    debt_item = create_debt_item()
    session_factory = get_session_factory(debt_item)
    client = MockAzureDevOpsClient()

    with session_scope(session_factory) as session:
        managed_item = session.get(DebtItem, debt_item.id)
        assert managed_item is not None

        work_item = create_ado_work_item_from_debt(session, client, managed_item, work_item_type="Issue")

        assert work_item.id == 1
        assert managed_item.azure_devops_work_item_id == 1
        assert managed_item.status == DebtStatus.IN_ADO

    assert client.created_payloads == [
        {
            "title": "Couplage excessif module paiement",
            "description": build_debt_item_description(debt_item),
            "work_item_type": "Issue",
            "tags": ["DetteTechnique", "Conception"],
        }
    ]


def test_create_ado_work_item_rejects_already_linked_debt_item() -> None:
    debt_item = create_debt_item()
    session_factory = get_session_factory(debt_item)
    client = MockAzureDevOpsClient()

    with session_scope(session_factory) as session:
        managed_item = session.get(DebtItem, debt_item.id)
        assert managed_item is not None
        managed_item.azure_devops_work_item_id = 42

        with pytest.raises(AzureDevOpsIntegrationError):
            create_ado_work_item_from_debt(session, client, managed_item)


def test_sync_debt_item_status_marks_done_items_remediated() -> None:
    debt_item = create_debt_item()
    session_factory = get_session_factory(debt_item)
    client = MockAzureDevOpsClient()

    with session_scope(session_factory) as session:
        managed_item = session.get(DebtItem, debt_item.id)
        assert managed_item is not None
        work_item = create_ado_work_item_from_debt(session, client, managed_item)
        client.set_work_item_state(work_item.id, "Done")

        synced_work_item = sync_debt_item_status_from_ado(session, client, managed_item)

        assert synced_work_item is not None
        assert synced_work_item.state == "Done"
        assert managed_item.status == DebtStatus.REMEDIATED


def test_sync_debt_item_status_ignores_unlinked_items() -> None:
    debt_item = create_debt_item()
    session_factory = get_session_factory(debt_item)
    client = MockAzureDevOpsClient()

    with session_scope(session_factory) as session:
        managed_item = session.get(DebtItem, debt_item.id)
        assert managed_item is not None

        assert sync_debt_item_status_from_ado(session, client, managed_item) is None
        assert managed_item.status == DebtStatus.NEW


def test_azure_devops_config_encodes_project_in_url() -> None:
    config = AzureDevOpsConfig(
        organization_url="https://dev.azure.com/example/",
        project="Projet SGDT",
        personal_access_token="token",
    )

    assert config.project_url == "https://dev.azure.com/example/Projet%20SGDT"
