"""Engineering Organisation Model (EOM): departments, roles and members (v4 §4.4; ADR-0014).

The organisation is data (``config/organisation.toml``), validated here and stored in PostgreSQL. Members are people
or AI agents; an agent runs one registered service. Approval and release are human authority (v4 §4.4, AD-12): a
role that grants them may not be held by an agent.
"""

import logging
import tomllib
from collections.abc import Collection
from pathlib import Path
from typing import Literal, Self
from uuid import UUID

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from iaiep.db import Connection
from iaiep.skills.vocabulary import VOCABULARY

log = logging.getLogger(__name__)
ORG_SCHEMA_VERSION = 1
HUMAN_ONLY = frozenset({"approval.grant", "artifact.release", "rule.approve"})
SLUG = r"^[a-z][a-z0-9_]*$"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Department(_Model):
    id: str = Field(pattern=SLUG)
    name: str = Field(min_length=1)


class Role(_Model):
    id: str = Field(pattern=SLUG)
    name: str = Field(min_length=1)
    permissions: list[str] = Field(min_length=1)


class Member(_Model):
    id: str = Field(pattern=SLUG)
    uuid: UUID
    name: str = Field(min_length=1)
    kind: Literal["human", "agent"]
    department: str
    roles: list[str] = Field(min_length=1)
    competencies: list[str] = []  # equipment domains, for example "esp"
    service: str | None = None  # agents only: the service the agent runs


class Organisation(_Model):
    schema_version: int
    name: str = Field(min_length=1)
    departments: list[Department] = Field(min_length=1)
    roles: list[Role] = Field(min_length=1)
    members: list[Member] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        errors = []
        if self.schema_version != ORG_SCHEMA_VERSION:
            errors.append(f"unsupported organisation schema_version {self.schema_version}")
        for what, ids in (
            ("department", [d.id for d in self.departments]),
            ("role", [r.id for r in self.roles]),
            ("member", [m.id for m in self.members]),
            ("member UUID", [str(m.uuid) for m in self.members]),
        ):
            if len(ids) != len(set(ids)):
                errors.append(f"{what} IDs must be unique")
        departments = {d.id for d in self.departments}
        roles = {r.id: r for r in self.roles}
        for r in self.roles:
            errors += [f"role {r.id}: unknown permission {p!r}" for p in r.permissions if p not in VOCABULARY]
        for m in self.members:
            if m.department not in departments:
                errors.append(f"member {m.id}: unknown department {m.department!r}")
            errors += [f"member {m.id}: unknown role {r!r}" for r in m.roles if r not in roles]
            if (m.kind == "agent") != (m.service is not None):
                errors.append(f"member {m.id}: an agent runs exactly one service, a person none")
            if m.kind == "agent":
                held = {p for r in m.roles if r in roles for p in roles[r].permissions} & HUMAN_ONLY
                errors += [f"member {m.id}: an agent may not hold {p!r} (human authority)" for p in sorted(held)]
        if errors:
            raise ValueError("; ".join(errors))
        return self

    @classmethod
    def load(cls, path: Path) -> "Organisation":
        with path.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))


def store(conn: Connection, org: Organisation, services: Collection[str]) -> None:
    """Write the organisation to the database (insert or update by ID). Every agent's service must be registered.
    Members, roles or departments that disappeared from the file are removed only if nothing refers to them."""
    unknown = [
        f"member {m.id}: service {m.service!r} is not registered"
        for m in org.members
        if m.service and m.service not in services
    ]
    if unknown:
        raise ValueError("; ".join(unknown))
    with conn.transaction():
        for d in org.departments:
            conn.execute(
                "INSERT INTO org_department (id, name) VALUES (%s, %s) "
                "ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name",
                (d.id, d.name),
            )
        for r in org.roles:
            conn.execute(
                "INSERT INTO org_role (id, name, permissions) VALUES (%s, %s, %s) "
                "ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, permissions = EXCLUDED.permissions",
                (r.id, r.name, r.permissions),
            )
        for m in org.members:
            conn.execute(
                "INSERT INTO org_member (id, uuid, name, kind, department, roles, competencies, service) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO UPDATE SET uuid = EXCLUDED.uuid, "
                "name = EXCLUDED.name, kind = EXCLUDED.kind, department = EXCLUDED.department, roles = EXCLUDED.roles, "
                "competencies = EXCLUDED.competencies, service = EXCLUDED.service",
                (m.id, m.uuid, m.name, m.kind, m.department, m.roles, m.competencies, m.service),
            )
        conn.execute("DELETE FROM org_member WHERE NOT (id = ANY(%s))", ([m.id for m in org.members],))
        conn.execute("DELETE FROM org_role WHERE NOT (id = ANY(%s))", ([r.id for r in org.roles],))
        conn.execute("DELETE FROM org_department WHERE NOT (id = ANY(%s))", ([d.id for d in org.departments],))
        conn.execute(
            "INSERT INTO event (actor, action, detail) VALUES ('system', 'organisation.loaded', %s)",
            (Jsonb({"name": org.name, "members": len(org.members)}),),
        )
    log.info(
        "organisation %r loaded: %d departments, %d roles, %d members",
        org.name,
        len(org.departments),
        len(org.roles),
        len(org.members),
    )


def permissions(conn: Connection, member: str) -> set[str]:
    rows = conn.execute(
        "SELECT r.permissions FROM org_member m JOIN org_role r ON r.id = ANY(m.roles) WHERE m.id = %s", (member,)
    ).fetchall()
    return {p for row in rows for p in row["permissions"]}  # type: ignore[attr-defined]
