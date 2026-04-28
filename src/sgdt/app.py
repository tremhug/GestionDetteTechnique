"""Streamlit user interface for SGDT."""

from __future__ import annotations

import os
from decimal import Decimal, InvalidOperation

import streamlit as st
from sqlalchemy.orm import Session

from sgdt.ado_integration import AzureDevOpsIntegrationError, MockAzureDevOpsClient, create_ado_work_item_from_debt
from sgdt.calculations import DEFAULT_INTEREST_RATE, STANDARD_DAILY_RATE, calculate_financials
from sgdt.crud import (
    create_asset,
    create_debt_item,
    create_user,
    seed_demo_data,
    DebtItemInput,
    list_assets,
    list_debt_items,
    list_users,
)
from sgdt.dashboard_data import build_developer_dashboard, build_executive_dashboard, build_manager_dashboard
from sgdt.database import create_database_engine, create_session_factory, initialize_database, session_scope
from sgdt.models import Asset, BusinessCriticality, DebtItem, DebtStatus, DebtTaxonomyMacro, User, UserRole
from sgdt.quebec_design import streamlit_css


DATABASE_URL = os.getenv("SGDT_DATABASE_URL", "sqlite:///sgdt.db")


@st.cache_resource
def get_session_factory():
    engine = create_database_engine(DATABASE_URL)
    initialize_database(engine)
    return create_session_factory(engine)


@st.cache_resource
def get_mock_ado_client() -> MockAzureDevOpsClient:
    return MockAzureDevOpsClient()


def main() -> None:
    st.set_page_config(page_title="SGDT - Dette technique", page_icon="SGDT", layout="wide")
    st.markdown(streamlit_css(), unsafe_allow_html=True)
    render_header()

    session_factory = get_session_factory()
    with session_scope(session_factory) as session:
        seed_demo_data(session)

    selected_role = st.sidebar.selectbox("Rôle d'affichage", [role.value for role in UserRole])
    role = UserRole(selected_role)
    st.sidebar.caption("Système de design gouvernemental du Québec appliqué par styles CSS locaux.")

    tab_entry, tab_dashboard = st.tabs(["Saisie", "Tableaux de bord"])
    with tab_entry:
        render_entry_module(session_factory)
    with tab_dashboard:
        render_role_dashboard(session_factory, role)


def render_header() -> None:
    st.markdown(
        """
        <div class="sgdt-header">
            <h1>SGDT - Systeme de gestion de la dette technique</h1>
            <p>Tableaux de bord et formulaires alignes sur la taxonomie de Li (2015).</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_entry_module(session_factory) -> None:
    st.subheader("Module de saisie")
    st.write("Ajoutez un item de dette technique selon la taxonomie macro de Li (2015).")

    with session_scope(session_factory) as session:
        assets = list_assets(session)
        users = list_users(session)
        if not assets or not users:
            st.warning("Aucun actif ou utilisateur disponible.")
            return

        with st.form("debt_item_form", clear_on_submit=False):
            title = st.text_input("Titre", max_chars=255)
            description = st.text_area("Description")
            asset_label = st.selectbox("Actif", [format_asset(asset) for asset in assets])
            user_label = st.selectbox("Créateur", [format_user(user) for user in users])
            taxonomy_label = st.selectbox("Taxonomie macro", [taxonomy.value for taxonomy in DebtTaxonomyMacro])
            effort = st.number_input("Effort (jours/personne)", min_value=0.25, step=0.25, value=1.0)
            daily_rate = st.number_input(
                "Taux journalier standard ($)",
                min_value=1.0,
                step=50.0,
                value=float(STANDARD_DAILY_RATE),
            )
            interest_rate = st.slider(
                "Taux d'intérêts annuel estimé",
                min_value=0,
                max_value=100,
                value=int(DEFAULT_INTEREST_RATE * 100),
                format="%d%%",
            )
            financials = calculate_financials(
                Decimal(str(effort)),
                daily_rate=Decimal(str(daily_rate)),
                annual_interest_rate=Decimal(interest_rate) / Decimal("100"),
            )
            st.info(
                f"Principal calculé: {financials.principal_amount:.2f} $ | "
                f"Intérêts annuels: {financials.annual_interest_amount:.2f} $"
            )
            submitted = st.form_submit_button("Enregistrer")

        if submitted:
            try:
                selected_asset_id = parse_id(asset_label)
                selected_user_id = parse_id(user_label)
                debt_item = create_debt_item(
                    session,
                    DebtItemInput(
                        title=title,
                        description=description,
                        taxonomy_macro=DebtTaxonomyMacro(taxonomy_label),
                        effort_person_days=Decimal(str(effort)),
                        asset_id=selected_asset_id,
                        created_by_user_id=selected_user_id,
                        daily_rate=Decimal(str(daily_rate)),
                        annual_interest_rate=Decimal(interest_rate) / Decimal("100"),
                    ),
                )
                st.success(f"Item de dette #{debt_item.id} enregistré.")
            except (InvalidOperation, ValueError) as exc:
                st.error(f"Impossible d'enregistrer l'item: {exc}")

    render_reference_data_forms(session_factory)


def render_reference_data_forms(session_factory) -> None:
    with st.expander("Administration rapide des actifs et utilisateurs"):
        col_asset, col_user = st.columns(2)
        with col_asset:
            st.markdown("#### Nouvel actif")
            asset_name = st.text_input("Nom de l'actif", key="asset_name")
            criticality = st.selectbox(
                "Criticité affaires",
                [value.value for value in BusinessCriticality],
                key="asset_criticality",
            )
            if st.button("Ajouter l'actif"):
                with session_scope(session_factory) as session:
                    try:
                        create_asset(session, name=asset_name, business_criticality=BusinessCriticality(criticality))
                        st.success("Actif ajouté.")
                    except ValueError as exc:
                        st.error(str(exc))
        with col_user:
            st.markdown("#### Nouvel utilisateur")
            user_name = st.text_input("Nom de l'utilisateur", key="user_name")
            role = st.selectbox("Rôle", [value.value for value in UserRole], key="user_role")
            if st.button("Ajouter l'utilisateur"):
                with session_scope(session_factory) as session:
                    try:
                        create_user(session, name=user_name, role=UserRole(role))
                        st.success("Utilisateur ajouté.")
                    except ValueError as exc:
                        st.error(str(exc))


def render_role_dashboard(session_factory, role: UserRole) -> None:
    with session_scope(session_factory) as session:
        debt_items = list_debt_items(session)

        if role is UserRole.EXECUTIVE:
            render_executive_dashboard(debt_items)
        elif role is UserRole.MANAGER:
            render_manager_dashboard(debt_items)
        else:
            render_developer_dashboard(session, debt_items)


def render_executive_dashboard(debt_items: list[DebtItem]) -> None:
    st.subheader("Vue exécutive")
    metrics = build_executive_dashboard(debt_items)
    col_health, col_principal, col_interest = st.columns(3)
    col_health.metric("Indice de santé global", f"{metrics.health_index:.0f} / 100")
    col_principal.metric("Principal accumulé", f"{metrics.total_principal:,.2f} $")
    col_interest.metric("Intérêts annuels perdus", f"{metrics.total_annual_interest:,.2f} $")
    st.markdown("#### Répartition par criticité affaires")
    st.bar_chart(metrics.debt_by_criticality)


def render_manager_dashboard(debt_items: list[DebtItem]) -> None:
    st.subheader("Vue gestionnaire")
    metrics = build_manager_dashboard(debt_items)
    col_ratio, col_open = st.columns(2)
    col_ratio.metric("Capacité cible pour réserver 20%", f"{metrics.allocation_20_percent:,.2f} jours")
    col_open.metric("Items dans la matrice", str(len(metrics.risk_effort_matrix)))

    st.markdown("#### Dette par projet / actif")
    st.bar_chart(metrics.debt_by_asset)
    st.markdown("#### Matrice d'arbitrage Risque / Effort")
    st.dataframe(metrics.risk_effort_matrix, use_container_width=True, hide_index=True)


def render_developer_dashboard(session: Session, debt_items: list[DebtItem]) -> None:
    st.subheader("Vue développeur")
    taxonomy = st.selectbox("Filtrer par taxonomie", ["Toutes"] + [item.value for item in DebtTaxonomyMacro])
    taxonomy_filter = None if taxonomy == "Toutes" else DebtTaxonomyMacro(taxonomy)
    dashboard = build_developer_dashboard(debt_items, taxonomy_filter=taxonomy_filter)
    st.dataframe(dashboard.items, use_container_width=True, hide_index=True)
    if dashboard.taxonomy_counts:
        st.markdown("#### Repartition des code smells par taxonomie")
        st.bar_chart(dashboard.taxonomy_counts)

    eligible_items = [
        debt_item
        for debt_item in debt_items
        if debt_item.status == DebtStatus.NEW and (taxonomy == "Toutes" or debt_item.taxonomy_macro.value == taxonomy)
    ]
    if not eligible_items:
        st.info("Aucun nouvel item disponible pour envoi vers Azure DevOps.")
        return

    selected_label = st.selectbox("Action rapide ADO", [format_debt_item(item) for item in eligible_items])
    work_item_type = st.selectbox("Type de work item", ["Product Backlog Item", "Issue"])
    if st.button("Envoyer vers Azure DevOps (mock local)"):
        selected_item = next(item for item in eligible_items if item.id == parse_id(selected_label))
        try:
            work_item = create_ado_work_item_from_debt(session, get_mock_ado_client(), selected_item, work_item_type=work_item_type)
            st.success(f"Work item ADO #{work_item.id} créé avec les tags SGDT.")
        except AzureDevOpsIntegrationError as exc:
            st.error(str(exc))


def format_asset(asset: Asset) -> str:
    return f"{asset.id} - {asset.name} ({asset.business_criticality.value})"


def format_user(user: User) -> str:
    return f"{user.id} - {user.name} ({user.role.value})"


def format_debt_item(debt_item: DebtItem) -> str:
    return f"{debt_item.id} - {debt_item.title}"


def parse_id(label: str) -> int:
    return int(label.split(" - ", 1)[0])


if __name__ == "__main__":
    main()
