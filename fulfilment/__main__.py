"""Command line entry point:  python -m fulfilment <command>

    etl         load the Olist CSVs into MySQL (with data-quality checks)
    report      write the Excel operations report
    query       print one analysis in the terminal
    dashboard   start the Streamlit dashboard
"""
from __future__ import annotations

import argparse
import subprocess
import sys

from .config import OUTPUT_DIR, PROJECT_ROOT, RAW_DIR


def main(argv: list[str] | None = None) -> int:
    from . import analytics

    parser = argparse.ArgumentParser(prog="fulfilment",
                                     description="Olist fulfilment & shipment delay analytics")
    parser.add_argument("--test-db", action="store_true", help="use the test database")
    parser.add_argument("--env-file", metavar="PATH",
                        help="read database settings from this file instead of .env (e.g. .env.cloud)")
    sub = parser.add_subparsers(dest="command", required=True)

    etl = sub.add_parser("etl", help="load the Olist CSVs into MySQL")
    etl.add_argument("--raw-dir", default=str(RAW_DIR))

    period = argparse.ArgumentParser(add_help=False)
    period.add_argument("--start", default=str(analytics.DEFAULT_START), help="first purchase date (YYYY-MM-DD)")
    period.add_argument("--end", default=str(analytics.DEFAULT_END), help="last purchase date (YYYY-MM-DD)")

    rep = sub.add_parser("report", parents=[period], help="write the Excel operations report")
    rep.add_argument("--as-of", help="date for the exception list (default: --end)")
    rep.add_argument("--out", default=str(OUTPUT_DIR))

    q = sub.add_parser("query", parents=[period], help="print one analysis")
    q.add_argument("name", choices=list(analytics.QUERY_DEFAULTS))
    q.add_argument("--limit", type=int, default=25)

    dash = sub.add_parser("dashboard", help="start the Streamlit dashboard")
    dash.add_argument("--port", type=int, default=8501)
    args = parser.parse_args(argv)
    if args.env_file:
        from .config import load_env_file
        load_env_file(args.env_file)  # also inherited by the dashboard process below

    if args.command == "dashboard":
        return subprocess.call([sys.executable, "-m", "streamlit", "run",
                                str(PROJECT_ROOT / "dashboard" / "app.py"),
                                "--server.port", str(args.port), "--browser.gatherUsageStats", "false"])

    from .db import get_engine
    engine = get_engine(test=args.test_db)

    if args.command == "etl":
        from .etl.pipeline import run, setup_logging
        setup_logging()
        result = run(engine, args.raw_dir)
        print(f"\nRun {result.run_id}: {sum(result.rows_loaded.values()):,} rows loaded "
              f"in {result.seconds:.1f}s, {len(result.issues)} data-quality checks flagged rows.")
    elif args.command == "report":
        from .report import build_report
        path = build_report(engine, args.start, args.end, args.as_of, args.out)
        print(f"Report written: {path}")
    elif args.command == "query":
        import pandas as pd
        df = analytics.run(engine, args.name, args.start, args.end)
        with pd.option_context("display.width", 200, "display.max_columns", 20):
            print(df.head(args.limit).to_string(index=False))
            if len(df) > args.limit:
                print(f"... {len(df) - args.limit} more rows (use --limit)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
