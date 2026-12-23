"""Command line entry point: python -m app.cli <command>"""

import argparse
import json
from datetime import date
from pathlib import Path

from app.contact_sim import simulate
from app.db import ROOT, make_engine
from app.demo import demo_passwords, seed, write_demo_photo
from app.load_test import run as run_load_test
from app.loader import load_bundle
from app.retention import purge
from app.robustness import run as run_exams
from app.scanner_eval import evaluate
from app.scoring import score_source
from app.sources.csv_source import CsvSource
from app.sources.oulad import OuladSource
from app.train import summary, train_all

DATA, REPORTS = ROOT / "data", ROOT / "reports"
MODELS = DATA / "models.joblib"


def write_report(name: str, content: dict) -> str:
    text = json.dumps(content, indent=2)
    (REPORTS / name).write_text(text + "\n", encoding="utf-8", newline="\n")
    return text


def import_oulad(args) -> None:
    bundle = OuladSource(args.folder).load()
    rows = load_bundle(make_engine(), OuladSource.name, bundle)
    report = {"source": "OULAD (real data)", "rows_loaded": rows, "quality_notes": bundle.quality}
    print(write_report("oulad_import.json", report))


def import_csv(args) -> None:
    engine = make_engine()
    print("Loaded:", load_bundle(engine, CsvSource.name, CsvSource(args.folder).load()))
    with engine.begin() as con:
        print("Risk scores:", score_source(con, CsvSource.name, MODELS))


def train(_args) -> None:
    print(summary(train_all(make_engine(), MODELS, REPORTS / "model_metrics.json")))


def seed_demo(_args) -> None:
    engine, users, photo = make_engine(), DATA / "demo_users.json", DATA / "demo" / "yoklama-hafta-14.jpg"
    seed(engine, MODELS, demo_passwords(users))
    write_demo_photo(engine, photo)
    print(f"Simulated demo class ready.\nUsers and passwords: {users}\nGenerated sheet photo: {photo}")


def evaluate_scanner(_args) -> None:
    print(write_report("scanner_synthetic.json", evaluate()))


def load_test(_args) -> None:
    password = demo_passwords(DATA / "demo_users.json")["danisman"]
    print(write_report("load_test.json", run_load_test(DATA / "app.db", password)))


def simulate_contacts(_args) -> None:
    print(write_report("contact_simulation.json", simulate(MODELS)))


def test_robustness(_args) -> None:
    print(write_report("robustness.json", run_exams(make_engine())))


def purge_old(_args) -> None:
    with make_engine().begin() as con:
        print("Removed:", purge(con, date.today()))


COMMANDS = {
    "import-oulad": (import_oulad, "import the OULAD CSV files"),
    "train": (train, "train and evaluate the risk models on OULAD"),
    "seed-demo": (seed_demo, "reset the simulated class, demo users and generated sheet photo"),
    "import-csv": (import_csv, "import a course from CSV files and score it"),
    "evaluate-scanner": (evaluate_scanner, "test the scanner on generated sheets"),
    "load-test": (load_test, "measure response times on a temporary copy of the demo database"),
    "simulate-contacts": (simulate_contacts, "SIMULATED what-if: whom a lecturer reaches in time"),
    "test-robustness": (test_robustness, "test the model on 11 different divisions of OULAD"),
    "purge": (purge_old, "delete records older than the retention setting"),
}


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    parsers = {name: commands.add_parser(name, help=text) for name, (_, text) in COMMANDS.items()}
    parsers["import-oulad"].add_argument("--folder", type=Path, default=DATA / "raw" / "oulad")
    parsers["import-csv"].add_argument("folder", type=Path)
    args = parser.parse_args()
    COMMANDS[args.command][0](args)


if __name__ == "__main__":
    main()
