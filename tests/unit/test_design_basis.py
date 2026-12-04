"""The design basis (ADR-0019): table lookup, layers and what a record receives."""

from typing import Any

import pytest

from iaiep.ekm.design_basis import DesignBasis, apply, in_effect, resolve
from iaiep.ekm.model import EkmRecord, Parameter, Status
from iaiep.rules.expressions import ExpressionError, evaluate

TABLE = [["S235*", [0, 3], "*", 0.40], ["S235*", [3, 8], "*", 0.42], ["*", "*", "*", 0.33]]
COLUMNS = ["material", "thickness_mm", "inner_radius_mm", "k_factor"]


def basis(id_: str, level: str, values: dict[str, Any]) -> DesignBasis:
    return DesignBasis.model_validate(
        {
            "schema_version": 1,
            "id": id_,
            "version": "1.0.0",
            "level": level,
            "description": "test",
            "status": "assumed",
            "source": "test",
            "values": values,
        }
    )


def k_table(rows: list[list[Any]], **extra: Any) -> dict[str, Any]:
    return {"description": "K", "columns": COLUMNS, "value": rows, **extra}


def record(**extra: Any) -> EkmRecord:
    return EkmRecord.model_validate(
        {
            "schema_version": 2,
            "uuid": "6f1c2a0e-3b4d-4e5f-8a9b-0c1d2e3f4a5b",
            "id": "r",
            "domain": "esp",
            "data_classification": "public",
            "parameters": {},
            **extra,
        }
    )


def test_lookup_takes_the_first_row_whose_keys_match() -> None:
    values = {"t": TABLE}
    assert evaluate("lookup(t, 'S235JR EN 10025-2', 2, 2)", values) == 0.40
    assert evaluate("lookup(t, 'S235JR', 3, 9)", values) == 0.40  # the closed ranges meet at 3: the first row wins
    assert evaluate("lookup(t, 'S355J2', 5, 5)", values) == 0.33  # the fallback row
    with pytest.raises(ExpressionError, match="no table row matches"):
        evaluate("lookup(t, 'S235JR', 12, 5)", {"t": TABLE[:2]})
    with pytest.raises(ExpressionError, match="2 keys"):
        evaluate("lookup(t, 'S235JR', 2)", values)


def test_a_higher_level_replaces_a_value_and_the_record_gets_only_what_it_uses() -> None:
    bases = {
        "p.defaults": basis(
            "p.defaults",
            "platform",
            {"bend_k_factors": k_table([["*", "*", "*", 0.33]]), "unused_value": {"description": "u", "value": 1}},
        ),
        "c.standards": basis("c.standards", "company", {"bend_k_factors": k_table(TABLE, status="specified")}),
    }
    uses = record(
        elements=[
            {"id": "e", "capability": "c", "assembly": "A", "args": {"k": "=lookup(bend_k_factors, 'S235', 2, 2)"}}
        ]
    )
    applied = apply(uses, bases, {})
    table = applied.parameters["bend_k_factors"]
    assert (table.value, table.status) == (TABLE, Status.SPECIFIED)
    assert table.source == "design basis c.standards@1.0.0 (company): test"
    assert "unused_value" not in applied.parameters
    assert applied.design_basis == ["p.defaults@1.0.0", "c.standards@1.0.0"]
    assert apply(applied, bases, {}) == applied
    # A value the record gives itself wins over every level.
    own = Parameter(value=[["*", "*", "*", 0.5]], status=Status.ASSUMED, source="record")
    mine = apply(uses.model_copy(update={"parameters": {"bend_k_factors": own}}), bases, {})
    assert mine.parameters["bend_k_factors"] == own


def test_conflicts_between_files_are_refused() -> None:
    a = basis("c.one", "company", {"x": {"description": "x", "value": 1, "unit": "mm"}})
    b = basis("c.two", "company", {"x": {"description": "x", "value": 2, "unit": "mm"}})
    with pytest.raises(ValueError, match="given by both"):
        resolve([a, b])
    platform = basis("p.defaults", "platform", {"bend_k_factors": k_table([["*", "*", "*", 0.33]])})
    narrower = basis(
        "c.one",
        "company",
        {"bend_k_factors": {"description": "K", "value": [["*", 0.4]], "columns": ["material", "k_factor"]}},
    )
    with pytest.raises(ValueError, match="changes bend_k_factors"):
        resolve([platform, narrower])
    with pytest.raises(ValueError, match="rows of 4"):
        basis("p.bad", "platform", {"t": k_table([["*", 0.4]])})


def test_a_project_file_applies_only_to_a_record_that_names_it() -> None:
    project = basis("p0000.customer", "project", {"x": {"description": "x", "value": 1}})
    company = basis("c.standards", "company", {"x": {"description": "x", "value": 2}})
    bases = {b.id: b for b in (project, company)}
    assert in_effect(bases) == [company]
    assert in_effect(bases, ["p0000.customer"]) == [company, project]
    with pytest.raises(ValueError, match="not a project file"):
        in_effect(bases, ["c.standards"])
