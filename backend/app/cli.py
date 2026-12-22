"""Command line entry point: python -m app.cli <command>"""

import argparse
import json
from pathlib import Path

from app.db import ROOT, make_engine
from app.loader import load_bundle
from app.sources.oulad import OuladSource
from app.sources.simulated import SimulatedSource
from app.train import summary, train_all


def import_oulad(folder: Path) -> None:
    bundle = OuladSource(folder).load()
    rows = load_bundle(make_engine(), OuladSource.name, bundle)
    report = {"source": "OULAD (real data)", "rows_loaded": rows, "quality_notes": bundle.quality}
    text = json.dumps(report, indent=2)
    (ROOT / "reports" / "oulad_import.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


def import_simulated() -> None:
    rows = load_bundle(make_engine(), SimulatedSource.name, SimulatedSource().load())
    print("Simulated demo class loaded:", rows)


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    oulad = commands.add_parser("import-oulad", help="import the OULAD CSV files")
    oulad.add_argument("--folder", type=Path, default=ROOT / "data" / "raw" / "oulad")
    commands.add_parser("import-simulated", help="create the simulated demo class")
    commands.add_parser("train", help="train and evaluate the risk models on OULAD")
    args = parser.parse_args()
    if args.command == "import-oulad":
        import_oulad(args.folder)
    elif args.command == "import-simulated":
        import_simulated()
    elif args.command == "train":
        report_path = ROOT / "reports" / "model_metrics.json"
        report = train_all(make_engine(), ROOT / "data" / "models.joblib", report_path)
        print(summary(report))


if __name__ == "__main__":
    main()
