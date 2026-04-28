"""Dashboard aggregation helpers for SGDT."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from sgdt.models import BusinessCriticality, DebtItem, DebtStatus, DebtTaxonomyMacro


@dataclass(frozen=True)
class ExecutiveDashboardData:
    health_index: Decimal
    total_principal: Decimal
    total_annual_interest: Decimal
    debt_by_criticality: dict[str, Decimal]


@dataclass(frozen=True)
class ManagerDashboardData:
    debt_by_asset: dict[str, Decimal]
    risk_effort_matrix: list[dict[str, str | float]]
    allocation_20_percent: Decimal


@dataclass(frozen=True)
class DeveloperDashboardData:
    items: list[dict[str, str | int | float | None]]
    taxonomy_counts: dict[str, int]


CRITICALITY_WEIGHTS = {
    BusinessCriticality.LOW: Decimal("1"),
    BusinessCriticality.MEDIUM: Decimal("2"),
    BusinessCriticality.HIGH: Decimal("3"),
    BusinessCriticality.CRITICAL: Decimal("4"),
}


def build_executive_dashboard(items: list[DebtItem]) -> ExecutiveDashboardData:
    """Aggregate global executive KPIs."""

    active_items = [item for item in items if item.status != DebtStatus.REMEDIATED]
    total_principal = sum((Decimal(item.principal_amount) for item in active_items), Decimal("0"))
    total_interest = sum((Decimal(item.annual_interest_amount) for item in active_items), Decimal("0"))
    debt_by_criticality: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    weighted_risk = Decimal("0")

    for item in active_items:
        criticality = item.asset.business_criticality
        principal = Decimal(item.principal_amount)
        debt_by_criticality[criticality.value] += principal
        weighted_risk += principal * CRITICALITY_WEIGHTS[criticality]

    risk_denominator = total_principal * Decimal("4")
    if risk_denominator <= 0:
        health_index = Decimal("100")
    else:
        health_index = max(Decimal("0"), Decimal("100") - (weighted_risk / risk_denominator * Decimal("100")))

    return ExecutiveDashboardData(
        health_index=health_index.quantize(Decimal("0.01")),
        total_principal=total_principal,
        total_annual_interest=total_interest,
        debt_by_criticality=dict(debt_by_criticality),
    )


def build_manager_dashboard(items: list[DebtItem]) -> ManagerDashboardData:
    """Aggregate data for Product Owner and Scrum Master arbitration."""

    active_items = [item for item in items if item.status != DebtStatus.REMEDIATED]
    debt_by_asset: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    matrix: list[dict[str, str | float]] = []
    total_effort = Decimal("0")

    for item in active_items:
        principal = Decimal(item.principal_amount)
        effort = Decimal(item.effort_person_days)
        debt_by_asset[item.asset.name] += principal
        total_effort += effort
        matrix.append(
            {
                "Dette": item.title,
                "Actif": item.asset.name,
                "Risque": float(CRITICALITY_WEIGHTS[item.asset.business_criticality]),
                "Effort": float(effort),
                "Taxonomie": item.taxonomy_macro.value,
            }
        )

    return ManagerDashboardData(
        debt_by_asset=dict(debt_by_asset),
        risk_effort_matrix=matrix,
        allocation_20_percent=(total_effort / Decimal("0.20")).quantize(Decimal("0.01"))
        if total_effort > 0
        else Decimal("0"),
    )


def build_developer_dashboard(
    items: list[DebtItem],
    taxonomy_filter: DebtTaxonomyMacro | None = None,
) -> DeveloperDashboardData:
    """Prepare detailed debt items for the developer dashboard."""

    active_items = [item for item in items if item.status != DebtStatus.REMEDIATED]
    if taxonomy_filter is not None:
        active_items = [item for item in active_items if item.taxonomy_macro == taxonomy_filter]

    taxonomy_counts: dict[str, int] = defaultdict(int)
    rows: list[dict[str, str | int | float | None]] = []

    for item in active_items:
        taxonomy_counts[item.taxonomy_macro.value] += 1
        rows.append(
            {
                "ID": item.id,
                "Titre": item.title,
                "Actif": item.asset.name,
                "Taxonomie": item.taxonomy_macro.value,
                "Effort JP": float(item.effort_person_days),
                "Principal $": float(item.principal_amount),
                "Interets annuels $": float(item.annual_interest_amount),
                "Statut": item.status.value,
                "ADO ID": item.azure_devops_work_item_id,
            }
        )

    return DeveloperDashboardData(items=rows, taxonomy_counts=dict(taxonomy_counts))
