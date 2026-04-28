"""Azure DevOps integration services for SGDT debt items.

The module exposes a small port (`AzureDevOpsClient`) and two implementations:

- `AzureDevOpsRestClient` for real Azure DevOps REST calls.
- `MockAzureDevOpsClient` for local development and unit tests.

Keeping SGDT business logic behind the port makes the next UI/CRUD steps usable
without live Azure credentials while preserving a production integration path.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from decimal import Decimal
from html import escape
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session

from sgdt.models import DebtItem, DebtStatus


DEFAULT_TECHNICAL_DEBT_TAG = "DetteTechnique"
ADO_DONE_STATES = frozenset({"Done", "Closed", "Resolved", "Removed"})


class AzureDevOpsIntegrationError(RuntimeError):
    """Raised when SGDT cannot complete an Azure DevOps operation."""


@dataclass(frozen=True)
class AzureDevOpsConfig:
    """Connection settings for Azure DevOps REST API calls."""

    organization_url: str
    project: str
    personal_access_token: str
    api_version: str = "7.1"

    @property
    def project_url(self) -> str:
        """Return the encoded Azure DevOps project API base URL."""

        base_url = self.organization_url.rstrip("/")
        encoded_project = quote(self.project, safe="")
        return f"{base_url}/{encoded_project}"


@dataclass(frozen=True)
class AzureDevOpsWorkItem:
    """Normalized Azure DevOps work item data used by SGDT."""

    id: int
    title: str
    state: str
    url: str | None = None
    tags: tuple[str, ...] = ()


class AzureDevOpsClient(Protocol):
    """Port implemented by real and mock Azure DevOps clients."""

    def create_work_item(
        self,
        *,
        title: str,
        description: str,
        work_item_type: str,
        tags: list[str],
    ) -> AzureDevOpsWorkItem:
        """Create a work item and return its normalized representation."""

    def get_work_item(self, work_item_id: int) -> AzureDevOpsWorkItem:
        """Fetch an existing work item by ID."""


class AzureDevOpsRestClient:
    """Azure DevOps REST API client using JSON Patch work item endpoints."""

    def __init__(self, config: AzureDevOpsConfig, timeout_seconds: int = 30) -> None:
        self._config = config
        self._timeout_seconds = timeout_seconds

    def create_work_item(
        self,
        *,
        title: str,
        description: str,
        work_item_type: str,
        tags: list[str],
    ) -> AzureDevOpsWorkItem:
        """Create a PBI or Issue in Azure DevOps from a SGDT debt item."""

        encoded_type = quote(work_item_type, safe="")
        path = (
            f"{self._config.project_url}/_apis/wit/workitems/${encoded_type}"
            f"?api-version={self._config.api_version}"
        )
        payload = [
            {"op": "add", "path": "/fields/System.Title", "value": title},
            {"op": "add", "path": "/fields/System.Description", "value": description},
            {"op": "add", "path": "/fields/System.Tags", "value": "; ".join(tags)},
        ]
        response = self._request(path, method="POST", payload=payload, content_type="application/json-patch+json")
        return self._parse_work_item(response)

    def get_work_item(self, work_item_id: int) -> AzureDevOpsWorkItem:
        """Fetch a work item's current Azure DevOps state."""

        path = (
            f"{self._config.project_url}/_apis/wit/workitems/{work_item_id}"
            f"?api-version={self._config.api_version}"
        )
        response = self._request(path, method="GET")
        return self._parse_work_item(response)

    def _request(
        self,
        url: str,
        *,
        method: str,
        payload: list[dict[str, Any]] | None = None,
        content_type: str = "application/json",
    ) -> dict[str, Any]:
        headers = {
            "Accept": "application/json",
            "Authorization": f"Basic {self._encoded_pat()}",
        }
        data = None
        if payload is not None:
            headers["Content-Type"] = content_type
            data = json.dumps(payload).encode("utf-8")

        request = Request(url, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=self._timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise AzureDevOpsIntegrationError(
                f"Azure DevOps request failed with HTTP {exc.code}: {body}"
            ) from exc
        except URLError as exc:
            raise AzureDevOpsIntegrationError(f"Azure DevOps request failed: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise AzureDevOpsIntegrationError("Azure DevOps returned an invalid JSON response.") from exc

    def _encoded_pat(self) -> str:
        token = f":{self._config.personal_access_token}".encode("utf-8")
        return base64.b64encode(token).decode("ascii")

    @staticmethod
    def _parse_work_item(payload: dict[str, Any]) -> AzureDevOpsWorkItem:
        fields = payload.get("fields", {})
        tags = fields.get("System.Tags", "")
        return AzureDevOpsWorkItem(
            id=int(payload["id"]),
            title=str(fields.get("System.Title", "")),
            state=str(fields.get("System.State", "")),
            url=payload.get("url"),
            tags=tuple(tag.strip() for tag in tags.split(";") if tag.strip()),
        )


class MockAzureDevOpsClient:
    """In-memory Azure DevOps client useful for tests and local demos."""

    def __init__(self) -> None:
        self._next_id = 1
        self._items: dict[int, AzureDevOpsWorkItem] = {}
        self.created_payloads: list[dict[str, Any]] = []

    def create_work_item(
        self,
        *,
        title: str,
        description: str,
        work_item_type: str,
        tags: list[str],
    ) -> AzureDevOpsWorkItem:
        self.created_payloads.append(
            {
                "title": title,
                "description": description,
                "work_item_type": work_item_type,
                "tags": list(tags),
            }
        )
        work_item = AzureDevOpsWorkItem(
            id=self._next_id,
            title=title,
            state="New",
            url=f"mock://ado/workitems/{self._next_id}",
            tags=tuple(tags),
        )
        self._items[work_item.id] = work_item
        self._next_id += 1
        return work_item

    def get_work_item(self, work_item_id: int) -> AzureDevOpsWorkItem:
        try:
            return self._items[work_item_id]
        except KeyError as exc:
            raise AzureDevOpsIntegrationError(f"Azure DevOps work item {work_item_id} was not found.") from exc

    def set_work_item_state(self, work_item_id: int, state: str) -> None:
        """Test helper to simulate an Azure DevOps workflow transition."""

        work_item = self.get_work_item(work_item_id)
        self._items[work_item_id] = AzureDevOpsWorkItem(
            id=work_item.id,
            title=work_item.title,
            state=state,
            url=work_item.url,
            tags=work_item.tags,
        )


def build_debt_item_tags(debt_item: DebtItem) -> list[str]:
    """Build Azure DevOps tags required by SGDT."""

    return [DEFAULT_TECHNICAL_DEBT_TAG, debt_item.taxonomy_macro.value]


def build_debt_item_description(debt_item: DebtItem) -> str:
    """Create a compact Azure DevOps HTML description for a debt item."""

    description = escape(debt_item.description or "Aucune description fournie.")
    return (
        f"<p>{description}</p>"
        "<ul>"
        f"<li><strong>Taxonomie:</strong> {debt_item.taxonomy_macro.value}</li>"
        f"<li><strong>Effort:</strong> {format_money_or_days(debt_item.effort_person_days)} jours/personne</li>"
        f"<li><strong>Principal:</strong> {format_money_or_days(debt_item.principal_amount)} $</li>"
        f"<li><strong>Interets annuels:</strong> {format_money_or_days(debt_item.annual_interest_amount)} $</li>"
        "</ul>"
    )


def format_money_or_days(value: Decimal) -> str:
    """Format Decimal values consistently for Azure DevOps descriptions."""

    return f"{value:.2f}"


def create_ado_work_item_from_debt(
    session: Session,
    client: AzureDevOpsClient,
    debt_item: DebtItem,
    *,
    work_item_type: str = "Product Backlog Item",
) -> AzureDevOpsWorkItem:
    """Create an Azure DevOps work item and update the local SGDT debt item."""

    if debt_item.azure_devops_work_item_id is not None:
        raise AzureDevOpsIntegrationError(
            f"Debt item {debt_item.id} is already linked to Azure DevOps work item "
            f"{debt_item.azure_devops_work_item_id}."
        )

    work_item = client.create_work_item(
        title=debt_item.title,
        description=build_debt_item_description(debt_item),
        work_item_type=work_item_type,
        tags=build_debt_item_tags(debt_item),
    )
    debt_item.azure_devops_work_item_id = work_item.id
    debt_item.status = DebtStatus.IN_ADO
    session.add(debt_item)
    session.flush()
    return work_item


def sync_debt_item_status_from_ado(
    session: Session,
    client: AzureDevOpsClient,
    debt_item: DebtItem,
) -> AzureDevOpsWorkItem | None:
    """Refresh a SGDT debt item status from Azure DevOps.

    Returns the fetched work item, or `None` when the debt item is not linked to
    Azure DevOps yet.
    """

    if debt_item.azure_devops_work_item_id is None:
        return None

    work_item = client.get_work_item(debt_item.azure_devops_work_item_id)
    debt_item.status = DebtStatus.REMEDIATED if work_item.state in ADO_DONE_STATES else DebtStatus.IN_ADO
    session.add(debt_item)
    session.flush()
    return work_item
