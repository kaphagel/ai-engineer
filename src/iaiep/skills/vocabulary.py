"""Platform vocabulary of tool and permission identifiers, ``<resource>.<action>`` (spec §6.8.3, §16).

Skill manifests may use only these identifiers. Server-side authorization (Phase 2) uses the same list. Domain
tools are listed here until domain packages can register their own (Phase 4).
"""

VOCABULARY = frozenset(
    {
        # Platform
        "project.read",
        "document.read",
        "source.cite",
        "artifact.read",
        "artifact.create_draft",
        "artifact.release",
        "approval.grant",
        "rule.approve",
        "calculation.run",
        # ESP domain package
        "esp.hopper.validate_input_set",
        "esp.hopper.resolve_rules",
        "esp.hopper.calculate",
        "esp.hopper.build_design_model",
        "esp.hopper.key_values",
        "esp.hopper.build_operation_plan",
    }
)
