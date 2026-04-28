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
│       ├── database.py
│       └── models.py
└── tests/
```

- `sgdt.models` contient le modele SQLAlchemy base sur la taxonomie macro de Li (2015).
- `sgdt.database` contient les primitives de connexion SQLite via SQLAlchemy, tout en restant compatible avec une migration future vers PostgreSQL ou Azure SQL par changement d'URL.
- `sgdt.ado_integration` contient le port Azure DevOps, un client REST et un client mock pour les tests locaux.
- Les prochaines etapes ajouteront le CRUD puis les tableaux de bord.
