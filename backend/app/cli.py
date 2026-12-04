"""Commandes d'administration : python -m app.cli <commande>."""
from __future__ import annotations

import argparse
import getpass

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import run_migrations
from app.models import Role, User
from app.services import audit, bootstrap, model_registry, seed
from app.api.auth import check_password_policy


def main() -> None:
    ap = argparse.ArgumentParser(prog="fraudshield")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="applique les migrations et crée rôles/règles/paramètres")
    sd = sub.add_parser("seed", help="crée comptes et données de démonstration")
    sd.add_argument("--no-data", action="store_true", help="comptes seulement, sans transactions")
    ca = sub.add_parser("create-admin", help="crée un administrateur")
    ca.add_argument("--email", required=True)
    ca.add_argument("--name", required=True)
    ca.add_argument("--password", default=None)
    sub.add_parser("register-models", help="enregistre les modèles présents dans ml/artifacts")
    a = ap.parse_args()

    if a.cmd != "init-db" or get_settings().auto_migrate:
        run_migrations()
    db = SessionLocal()
    try:
        if a.cmd == "init-db":
            bootstrap.ensure_base(db)
            db.commit()
            print("Base initialisée.")
        elif a.cmd == "seed":
            print("Seed :", seed.seed_all(db, demo_data=not a.no_data))
            print(f"Mot de passe de démonstration : {get_settings().demo_password}")
        elif a.cmd == "create-admin":
            bootstrap.ensure_base(db)
            pw = a.password or getpass.getpass("Mot de passe : ")
            check_password_policy(pw, None, a.email.split("@")[0])
            if db.execute(select(User).where(User.email == a.email.lower())).scalars().first():
                raise SystemExit("Cet e-mail existe déjà.")
            u = User(name=a.name, email=a.email.lower(), password_hash=hash_password(pw),
                     roles=list(db.execute(select(Role).where(Role.name == "admin")).scalars()))
            db.add(u)
            db.flush()
            audit.record(db, None, "user.create", "user", u.id, {"email": u.email, "roles": ["admin"], "via": "cli"})
            db.commit()
            print("Administrateur créé.")
        elif a.cmd == "register-models":
            new = model_registry.register_artifacts(db, None)
            db.commit()
            print("Modèles enregistrés :", [m.version for m in new])
    finally:
        db.close()


if __name__ == "__main__":
    main()
