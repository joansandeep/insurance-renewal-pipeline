"""Run from the project directory with python pipeline.py."""

import argparse
import logging
from pathlib import Path

import pandas as pd

from ingest import ID, POLICY, load_workbook
from transform import build_master
from validate import check_master, premium_ratios


def run(source, output, as_of, window):
    if window < 0:
        raise ValueError("Risk window must be nonnegative")
    sheets, profile = load_workbook(source)
    master, audit = build_master(sheets, as_of, window)
    validation = check_master(master, sheets[POLICY][ID], as_of, window)
    failures = validation.loc[validation.FAILED_ROWS.gt(0), "CHECK"]
    if not failures.empty:
        raise ValueError("Master checks failed: " + ", ".join(failures))
    for currency, ratio in premium_ratios(master).items():
        logging.info("%s renewed premium ratio %.4f, growth %.2f%%", currency, ratio, 100 * (ratio - 1))

    summary = audit.groupby(["TABLE", "RULE"]).agg(
        OCCURRENCES=("KEY", "size"), DISTINCT_KEYS=("KEY", "nunique")
    ).reset_index()
    output.mkdir(parents=True, exist_ok=True)
    for name, frame in {"RENEWAL_MASTER": master, "DATA_QUALITY": summary,
                        "SOURCE_PROFILE": profile, "VALIDATION": validation, "ISSUE_LOG": audit}.items():
        frame.to_csv(output / f"{name}.csv", index=False, encoding="utf-8-sig")
        logging.info("%s: %d rows", name, len(frame))
    return master


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("Insurance_Renewal_Dataset.xlsx"))
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--as-of", type=pd.Timestamp, default="2026-04-17")
    parser.add_argument("--window", type=int, default=7, help="Days ahead, including the last day")
    args = parser.parse_args()
    run(args.source, args.output, args.as_of, args.window)
