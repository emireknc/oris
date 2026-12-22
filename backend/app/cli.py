"""Command line entry point: python -m app.cli <command>"""

import argparse
import json
from pathlib import Path

from app.db import ROOT, make_engine
from app.loader import load_bundle
from app.sources.oulad import OuladSource


def import_oulad(folder: Path) -> None:
    bundle = OuladSource(folder).load()
    rows = load_bundle(make_engine(), OuladSource.name, bundle)
    report = {"source": "OULAD (real data)", "rows_loaded": rows, "quality_notes": bundle.quality}
    text = json.dumps(report, indent=2)
    (ROOT / "reports" / "oulad_import.json").write_text(text + "\n", encoding="utf-8")
    print(text)


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    oulad = commands.add_parser("import-oulad", help="import the OULAD CSV files")
    oulad.add_argument("--folder", type=Path, default=ROOT / "data" / "raw" / "oulad")
    args = parser.parse_args()
    if args.command == "import-oulad":
        import_oulad(args.folder)


if __name__ == "__main__":
    main()
