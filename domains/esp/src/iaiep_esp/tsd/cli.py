"""Read a TSD into a design basis and report what could not be read.

    iaiep-tsd TSD.xlsx [--out design_basis.json]

Prints the decoded ESP code and every finding. Exit code: 0 no errors, 1 the TSD has errors (values not read or
inconsistent), 2 the file cannot be read or is not a supported template.
"""

import argparse
import sys
import zipfile
from pathlib import Path

from iaiep_esp.tsd.importer import TsdDesignBasis, UnsupportedTemplateError, read_tsd


def summary(basis: TsdDesignBasis) -> str:
    lines = [f"{basis.file_name}: TSD template v{basis.template_version.value}"]
    esp = basis.esp
    if esp is not None:
        lines.append(
            f"ESP code {esp.code!r}: chambers {esp.chambers or 'not written'}, type {esp.esp_type}, "
            f"{len(esp.fields)} fields, field height {esp.field_height_mm} mm, "
            f"hopper {esp.hopper_type} ({esp.hopper_type_name or 'unknown'}), {esp.u_code}"
        )
        for f in esp.fields:
            lines.append(
                f"  field {f.number}: length {f.length_mm} mm, width {f.width_mm} mm, "
                f"duct spacing {f.duct_spacing_mm} mm, {f.discharge.code}, {f.collecting.code}"
            )
    for finding in basis.findings:
        lines.append(f"{finding.severity.upper()}: {finding.message} [{', '.join(finding.sources)}]")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-tsd", description=__doc__.split("\n\n")[0])
    parser.add_argument("tsd", type=Path, help="TSD workbook (.xlsx), template v2.0")
    parser.add_argument("--out", type=Path, help="write the design basis as JSON")
    args = parser.parse_args(argv)
    try:
        basis = read_tsd(args.tsd)
    except (OSError, zipfile.BadZipFile, UnsupportedTemplateError) as e:
        print(f"cannot read {args.tsd}: {e}", file=sys.stderr)
        return 2
    print(summary(basis))
    if args.out:
        args.out.write_text(basis.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return 1 if basis.errors else 0


if __name__ == "__main__":
    sys.exit(main())
