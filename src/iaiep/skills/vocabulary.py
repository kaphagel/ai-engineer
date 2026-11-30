"""Platform vocabulary of tool and permission identifiers, ``<resource>.<action>`` (v4 §8.3, §12.2; Appendix C.5).

Skill manifests may use only these identifiers. Server-side authorization (v4 Phase 1) uses the same list. Domain
tools are listed here until domain packages can register their own (v4 §13).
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
        # Organisation and work (ADR-0014)
        "project.create",
        "requirement.analyse",
        "design.produce",
        "cad.produce",
        "verification.perform",
        # ESP domain package
        "esp.hopper.validate_ekm_record",
        "esp.hopper.build_ekm_record",
        "esp.hopper.key_values",
        "esp.hopper.build_operation_plan",
    }
)
