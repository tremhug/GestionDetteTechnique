# GestionDetteTechnique

Application SGDT (Systeme de Gestion de la Dette Technique) construite en Python.

## Etape 1 - Structure proposee

```text
.
├── pyproject.toml
├── README.md
├── src/
│   └── sgdt/
│       ├── __init__.py
│       ├── ado_integration.py
│       ├── app.py
│       ├── calculations.py
│       ├── crud.py
│       ├── dashboard_data.py
│       ├── database.py
│       ├── models.py
│       └── quebec_design.py
└── tests/
```

- `sgdt.models` contient le modele SQLAlchemy base sur la taxonomie macro de Li (2015).
- `sgdt.database` contient les primitives de connexion SQLite via SQLAlchemy, tout en restant compatible avec une migration future vers PostgreSQL ou Azure SQL par changement d'URL.
- `sgdt.ado_integration` contient le port Azure DevOps, un client REST et un client mock pour les tests locaux.
- `sgdt.crud` et `sgdt.calculations` contiennent la saisie persistante, les calculs de principal/interets et le seed demo.
- `sgdt.app` expose l'interface Streamlit avec formulaire et tableaux de bord par role.

## Lancer l'application

```bash
python3 -m pip install -e '.[dev]'
streamlit run src/sgdt/app.py
```
