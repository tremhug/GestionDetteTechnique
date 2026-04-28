"""Business calculations for SGDT debt economics and dashboards."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from sgdt.models import BusinessCriticality, DebtStatus


STANDARD_DAILY_RATE = Decimal("500.00")
DEFAULT_DAILY_RATE = STANDARD_DAILY_RATE
DEFAULT_INTEREST_RATE = Decimal("0.20")


@dataclass(frozen=True)
class DebtFinancials:
    """Calculated financial values for a technical debt item."""

    effort_person_days: Decimal
    principal_amount: Decimal
    annual_interest_amount: Decimal


def quantize_money(value: Decimal) -> Decimal:
    """Return a monetary amount rounded to cents."""

    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_principal(effort_person_days: Decimal, daily_rate: Decimal = STANDARD_DAILY_RATE) -> Decimal:
    """Calculate remediation cost from effort and the standard daily rate."""

    if effort_person_days <= 0:
        raise ValueError("L'effort doit etre superieur a zero.")
    if daily_rate <= 0:
        raise ValueError("Le taux journalier doit etre superieur a zero.")
    return quantize_money(effort_person_days * daily_rate)


def calculate_annual_interest(
    effort_person_days: Decimal,
    daily_rate: Decimal = STANDARD_DAILY_RATE,
    interest_rate: Decimal = DEFAULT_INTEREST_RATE,
) -> Decimal:
    """Calculate yearly maintenance overhead as a percentage of principal."""

    if interest_rate < 0:
        raise ValueError("Le taux d'interet doit etre positif ou nul.")
    return quantize_money(calculate_principal(effort_person_days, daily_rate) * interest_rate)


def calculate_financials(
    effort_person_days: Decimal,
    daily_rate: Decimal = STANDARD_DAILY_RATE,
    annual_interest_rate: Decimal | None = DEFAULT_INTEREST_RATE,
) -> DebtFinancials:
    """Calculate principal and annual interest from effort inputs."""

    interest_rate = DEFAULT_INTEREST_RATE if annual_interest_rate is None else annual_interest_rate
    effort = effort_person_days.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    principal = calculate_principal(effort, daily_rate)
    annual_interest = calculate_annual_interest(effort, daily_rate, interest_rate)
    return DebtFinancials(
        effort_person_days=effort,
        principal_amount=principal,
        annual_interest_amount=annual_interest,
    )


def calculate_health_index(total_principal: Decimal, total_interest: Decimal) -> int:
    """Compute a global health index from 0 to 100.

    The index intentionally favours a simple explainable formula for an
    executive dashboard: annual carrying cost is compared to the total economic
    exposure. A system with no active debt is reported as perfectly healthy.
    """

    exposure = total_principal + total_interest
    if exposure <= 0:
        return 100
    ratio = total_interest / exposure
    score = 100 - int((ratio * Decimal("100")).to_integral_value(rounding=ROUND_HALF_UP))
    return max(0, min(100, score))


def calculate_allocation_ratio(remediated_effort: Decimal, active_effort: Decimal) -> Decimal:
    """Return the remediation allocation ratio used for the 20 percent rule."""

    total_effort = remediated_effort + active_effort
    if total_effort <= 0:
        return Decimal("0.00")
    return (remediated_effort / total_effort).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def criticality_weight(criticality: BusinessCriticality) -> int:
    """Translate business criticality into a dashboard risk weight."""

    weights = {
        BusinessCriticality.LOW: 1,
        BusinessCriticality.MEDIUM: 2,
        BusinessCriticality.HIGH: 3,
        BusinessCriticality.CRITICAL: 4,
    }
    return weights[criticality]


def is_active_status(status: DebtStatus) -> bool:
    """Return whether a debt item still contributes to active debt exposure."""

    return status in {DebtStatus.NEW, DebtStatus.IN_ADO}


def sum_decimals(values: Iterable[Decimal]) -> Decimal:
    """Sum Decimal values without falling back to integer zero."""

    return sum(values, Decimal("0.00"))
