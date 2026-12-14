"""Record a failed rule before changing a value. Keep Excel row numbers for review."""

import pandas as pd

from ingest import HIERARCHY, ID, POLICY, REQUEST, RM, TRACKER


def audit_rows(table, frame, checks):
    key = RM if table == HIERARCHY else ID
    failures = []
    for rule, mask in checks.items():
        rows = frame.loc[mask.fillna(False), key]
        failures.append(pd.DataFrame({"TABLE": table, "EXCEL_ROW": rows.index + 2,
                                      "KEY": rows, "RULE": rule}))
    return pd.concat(failures, ignore_index=True)


def invalid_phone(t):
    return ~t.CLIENT_PHONE_NUMBER.str.fullmatch(r"91[6-9]\d{9}", na=False)


def audit_sources(sheets, as_of):
    r, h, p, t = (sheets[name] for name in (REQUEST, HIERARCHY, POLICY, TRACKER))
    problems = []
    for name, frame in sheets.items():
        key = RM if name == HIERARCHY else ID
        problems.append(audit_rows(name, frame, {
            "Exact duplicate": frame.duplicated(),
            "Repeated key with different values": frame.duplicated(key) & ~frame.duplicated(),
        }))

    problems.append(audit_rows(HIERARCHY, h, {
        "Repeated RM prefix": h[RM].str.startswith("RMRM"),
        "ID collision after prefix repair": ~h[RM].duplicated() & h[RM].str.replace(
            "^RMRM", "RM", regex=True).duplicated(),
        "Region case": h.REGION.ne(h.REGION.str.title()) & h.REGION.notna(),
        "Missing region": h.REGION.isna(),
        "Missing branch": h.BRANCH.isna(),
    }))
    problems.append(audit_rows(POLICY, p, {
        "Missing renewal date": p.RENEWAL_DATE.isna(),
        "Missing base premium": p.PREMIUM_AT_RENEWAL.isna(),
        "Nonpositive base premium": p.PREMIUM_AT_RENEWAL.le(0),
        "Load after reporting date": p.LOAD_DATE.gt(as_of),
        "Status formatting": p.STATUS1.ne(p.STATUS1.str.upper().str.replace(" ", "")),
    }))
    problems.append(audit_rows(REQUEST, r, {
        "Missing requester name": r.RM_NAME.isna(),
        "Missing request status": r.UPDATED_STATUS.isna(),
        "Unknown request status": r.UPDATED_STATUS.eq("UNKNOWN"),
        "Update before request": r.UPDATED_TIME.lt(r.REQUESTED_TIME),
        "Update after reporting day": r.UPDATED_TIME.dt.normalize().gt(as_of),
    }))
    problems.append(audit_rows(TRACKER, t, {
        "Missing client name": t.CLIENT_NAME.isna(),
        "Missing email": t.CLIENT_EMAIL_ADDRESS.isna(),
        "Invalid email": t.CLIENT_EMAIL_ADDRESS.notna() & ~t.CLIENT_EMAIL_ADDRESS.str.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+", na=False),
        "Invalid phone format": invalid_phone(t),
        "Missing approval": t.EDIT_APPROVAL.isna(),
        "Missing replacement policy": t.STATUS.eq("RENEWED") & t.NEW_POLICY_NUMBER.isna(),
        "Missing loss reason": t.STATUS.eq("NOT RENEWED") & t.REASON.isna(),
        "Currency formatting": ~t.CURRENCY.isin(["INR", "USD"]),
        "Nonpositive new premium": t.NEW_PREMIUM.le(0),
        "Ratio outside 0 to 5": ~t.PR_RATIO.between(0, 5),
        "Ratio differs from premium amounts": (t.PR_RATIO - t.PREMIUM / t.PREMIUM_AT_RENEWAL).abs().gt(0.00005),
        "Lakh premium mismatch": (t.LAC_PREMIUM - t.PREMIUM / 100000).abs().gt(0.00005),
        "Coverage ends before renewal": t.POLICY_COVER_TILL.lt(t.RENEWAL_DATE),
        "Contact date conflicts with flag": t.CLIENT_CONTACTED.eq("Yes").ne(t.CLIENT_CONTACTED_DATE.notna()),
        "Contact after reporting day": t.CLIENT_CONTACTED_DATE.gt(as_of),
    }))
    return pd.concat(problems, ignore_index=True)
