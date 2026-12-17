"""Keep the manager's PostgreSQL binding and Django signing key in the runtime env."""

import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile


REQUIRED = {
    "USE_POSTGRES": "true",
    "DB_ENGINE": "django.db.backends.postgresql",
    "DB_NAME": "smart_farming_db",
    "DB_USER": "arna_smart_farming_app",
    "DB_HOST": "pg-prod.arnatech.internal",
    "DB_PORT": "15432",
    "PGHOSTADDR": "172.18.0.1",
    "PGSSLMODE": "verify-full",
    "PGSSLROOTCERT": "/run/secrets/arna_pg_vps_ca",
}
PRIVATE_KEYS = {"DB_PASSWORD", "DJANGO_SECRET_KEY"}
MANAGER_KEYS = {*REQUIRED, *PRIVATE_KEYS}
ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")


def manager_values(lines):
    binding = {}
    for line in lines:
        match = ASSIGNMENT.match(line)
        if match is not None and match[1] in MANAGER_KEYS:
            key, value = match.groups()
            if key in binding:
                raise ValueError("Duplicate manager-owned setting in the runtime env")
            binding[key] = value
    if any(binding.get(key, "").strip("'\"").lower() != expected
           for key, expected in REQUIRED.items()):
        raise ValueError("Runtime env does not contain the approved PostgreSQL binding")
    if any(not binding.get(key, "").strip("'\"") for key in PRIVATE_KEYS):
        raise ValueError("A manager-owned credential is missing from the runtime env")
    return binding


def prepare(candidate, active):
    incoming = candidate.read_text().splitlines()
    binding = manager_values(active.read_text().splitlines() if active.exists() else incoming)
    kept = []
    for line in incoming:
        match = ASSIGNMENT.match(line)
        if match is None or match[1] not in MANAGER_KEYS:
            kept.append(line)
    kept.extend(f"{key}={value}" for key, value in binding.items())
    with NamedTemporaryFile(mode="w", dir=active.parent, delete=False) as output:
        staged = Path(output.name)
        try:
            output.write("\n".join(kept) + "\n")
            output.close()
            os.replace(staged, active)
        finally:
            staged.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        prepare(Path(sys.argv[1]), Path(sys.argv[2]))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
