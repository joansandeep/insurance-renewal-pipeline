"""Recheck the actual output, independently of the source issue labels."""

import pandas as pd

from ingest import ID


def check_master(master, source_ids, as_of, window):
    """Return failed-row counts. Check both ID sets to detect substitutions."""
    missing = set(source_ids) - set(master[ID])
    if missing or not master[ID].isin(source_ids).all() or not master[ID].is_unique:
        raise ValueError("Expected each source policy exactly once")

    base = master.PREMIUM_AT_RENEWAL
    new = master.NEW_PREMIUM
    expected_ratio = (new / base.where(base.gt(0))).round(4)
    days = (master.RENEWAL_DATE - as_of).dt.days
    pending = ~master.OUTCOME.isin(["RENEWED", "NOT RENEWED"])
    checks = {
        "Missing policy ID": master[ID].isna(),
        "Missing manager or geography": master[["RM_ENTRA_ID", "REGION", "BRANCH"]].isna().any(axis=1),
        "Requester name missing": master.REQUESTER_NAME.isna(),
        "Missing renewal date": master.RENEWAL_DATE.isna(),
        "Incorrect days to renewal": master.DAYS_TO_RENEWAL.ne(days),
        "Incorrect overdue classification": master.RISK_BAND.eq("Overdue").ne(pending & days.lt(0)),
        "Incorrect at-risk classification": master.RISK_BAND.eq("At risk").ne(pending & days.between(0, window)),
        "Unexpected currency": ~master.CURRENCY.isin(["INR", "USD"]),
        "Invalid base premium": base.isna() | base.le(0),
        "Invalid new premium": new.isna() | new.le(0),
        "Invalid or incorrect ratio": ~master.PR_RATIO.between(0, 5) | master.PR_RATIO.ne(expected_ratio),
        "Incorrect lakh premium": master.LAC_PREMIUM.ne((new / 100000).round(4)),
        "Incorrect premium difference": master.PREMIUM_DIFF.ne((new - base).round(2)),
        "Reversed request timestamps": master.UPDATED_TIME.lt(master.REQUESTED_TIME),
        "Contact flag disagrees with date": master.CLIENT_CONTACTED.eq("Yes").ne(master.CLIENT_CONTACTED_DATE.notna()),
    }
    return pd.DataFrame([
        {"CHECK": name, "ROWS_CHECKED": len(master), "FAILED_ROWS": int(mask.fillna(True).sum())}
        for name, mask in checks.items()
    ])


def premium_ratios(master):
    """Use matched renewed policies. Keep a separate result for each currency."""
    pairs = master.loc[master.OUTCOME.eq("RENEWED") & master.PR_RATIO.between(0, 5)]
    totals = pairs.groupby("CURRENCY")[["NEW_PREMIUM", "PREMIUM_AT_RENEWAL"]].sum()
    return totals.NEW_PREMIUM / totals.PREMIUM_AT_RENEWAL.where(totals.PREMIUM_AT_RENEWAL.gt(0))
