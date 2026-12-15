"""Excel report and CLI tests on the hand-made orders (MySQL test database)."""
import pytest
from openpyxl import load_workbook

from fulfilment import insights
from fulfilment.__main__ import main
from fulfilment.db import create_schema
from fulfilment.etl.pipeline import load_tables
from fulfilment.etl.transform import build_star
from fulfilment.report import SHEETS, build_report
from tests.conftest import make_raw_frames


@pytest.fixture(scope="module")
def engine(test_engine):
    create_schema(test_engine)
    tables, _ = build_star(make_raw_frames())
    with test_engine.begin() as conn:
        load_tables(conn, tables)
    return test_engine


def test_report_workbook(engine, tmp_path):
    path = build_report(engine, "2018-01-01", "2018-01-31", "2018-02-01", tmp_path)
    assert path.name == "fulfilment_report_2018-01-31.xlsx"
    wb = load_workbook(path)
    assert wb.sheetnames == ["Summary"] + [s[0] for s in SHEETS] + ["Exceptions", "Data quality"]
    summary = {r[0]: r[1] for r in wb["Summary"].iter_rows(min_row=6, max_row=16, max_col=2, values_only=True)}
    assert summary["Orders"] == 5
    assert summary["Delivered on time"] == 50.0
    assert summary["Open orders at risk (see Exceptions)"] == 1
    assert len(wb["Monthly trend"]._charts) == 2
    exceptions = wb["Exceptions"]
    assert exceptions["A5"].value == "E"                       # the one at-risk order
    assert wb["Monthly trend"].freeze_panes == "A5"


def test_findings_are_plain_in_excel():
    assert insights.plain("**Bold** and **more** text") == "Bold and more text"


def test_cli_query_and_report(engine, tmp_path, capsys):
    assert main(["--test-db", "query", "kpi_summary", "--start", "2018-01-01", "--end", "2018-01-31"]) == 0
    assert "on_time_pct" in capsys.readouterr().out
    assert main(["--test-db", "report", "--start", "2018-01-01", "--end", "2018-01-31",
                 "--out", str(tmp_path)]) == 0
    assert (tmp_path / "fulfilment_report_2018-01-31.xlsx").exists()


def test_cli_rejects_unknown_query():
    with pytest.raises(SystemExit):
        main(["query", "nope"])
