import pytest

from app.db import make_engine
from app.loader import load_bundle
from app.sources.base import COLUMNS, DataValidationError
from app.sources.csv_source import CsvSource
from app.sources.simulated import SimulatedSource


@pytest.fixture
def folder(tmp_path):
    bundle = SimulatedSource().load()
    for table, columns in COLUMNS.items():
        getattr(bundle, table)[columns].to_csv(tmp_path / f"{table}.csv", index=False)
    return tmp_path


def test_round_trip(folder):
    engine = make_engine(f"sqlite:///{(folder / 'csv.db').as_posix()}")
    assert load_bundle(engine, "csv", CsvSource(folder).load())["enrollments"] == 60
    engine.dispose()


def test_bad_folders_are_refused(folder):
    path = folder / "students.csv"
    path.write_text(path.read_text() + "SIM-001,,,\n")
    with pytest.raises(DataValidationError, match="duplicate"):
        CsvSource(folder).load()
    path.unlink()
    with pytest.raises(DataValidationError, match="students.csv"):
        CsvSource(folder).load()
