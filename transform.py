"""Build a single-policy snapshot. Keep request activity separate from ownership."""

import logging

import pandas as pd

from ingest import HIERARCHY, ID, POLICY, REQUEST, RM, TRACKER
from quality import audit_rows, audit_sources

OPEN = ["PENDING CLIENT", "IN PROGRESS", "ESCALATED"]


def unique_lookup(frame, key):
    lookup = frame.set_index(key)
    if not lookup.index.is_unique:
        raise ValueError(f"Conflicting records remain for {key}")
    return lookup


def risk_band(status, days, window):
    band = pd.Series("Closed", index=status.index)
    active = status.isin(OPEN)
    band.loc[active] = "Later"
    band.loc[active & days.isna()] = "Unknown date"
    band.loc[active & days.lt(0)] = "Overdue"
    band.loc[active & days.between(0, window)] = "At risk"
    return band


def clean_hierarchy(h, tracker):
    h = h.drop_duplicates().copy()
    h[RM] = h[RM].str.replace("^RMRM", "RM", regex=True)
    h["REGION"] = h.REGION.str.title()
    # A manager must map to just one branch and region before we can fill gaps.
    geo = unique_lookup(tracker[[RM, "REGION", "BRANCH"]].drop_duplicates(), RM)
    for field in ["REGION", "BRANCH"]:
        known = h[RM].map(geo[field])
        if (h[field].notna() & known.notna() & h[field].ne(known)).any():
            raise ValueError(f"Conflicting hierarchy and tracker {field}")
        h[field] = h[field].fillna(known)
    return unique_lookup(h.drop_duplicates(), RM)


def clean_requests(r, hierarchy):
    # The only conflicting request in this extract has the same timestamp and an UNKNOWN copy.
    r = r.assign(known=r.UPDATED_STATUS.notna() & r.UPDATED_STATUS.ne("UNKNOWN"))
    r = r.sort_values(["UPDATED_TIME", "known"], ascending=False, na_position="last")
    r = r.drop_duplicates(ID).copy()
    issues = audit_rows(REQUEST, r, {
        "Requester region mismatch": r.REGION.ne(r[RM].map(hierarchy.REGION)),
        "Requester branch mismatch": r.BRANCH.ne(r[RM].map(hierarchy.BRANCH)),
    })
    r["REQUESTER_NAME"] = r[RM].map(hierarchy.RELATIONSHIP_MANAGER).fillna(r.RM_NAME)
    r["UPDATED_STATUS"] = r.UPDATED_STATUS.fillna("UNKNOWN")
    r["UPDATED_TIME"] = r.UPDATED_TIME.mask(r.UPDATED_TIME.lt(r.REQUESTED_TIME))
    fields = [ID, RM, "REQUESTER_NAME", "REQUESTED_TIME", "UPDATED_TIME", "UPDATED_STATUS"]
    return r[fields].rename(columns={RM: "REQUESTER_ID"}), issues


def clean_tracker(t):
    t = t.copy()
    t["CURRENCY"] = t.CURRENCY.str.upper().replace({"RS": "INR"})
    # A sign error is recoverable only if PREMIUM and the recorded difference agree.
    supported = (t.PREMIUM_AT_RENEWAL + t.PREMIUM_DIFF).round(2).eq(t.PREMIUM)
    recover = t.NEW_PREMIUM.lt(0) & t.NEW_PREMIUM.abs().eq(t.PREMIUM) & supported
    t.loc[recover, "NEW_PREMIUM"] = t.loc[recover, "PREMIUM"]
    t["NEW_PREMIUM"] = t.NEW_PREMIUM.where(t.NEW_PREMIUM.gt(0))
    t["EDIT_APPROVAL"] = t.EDIT_APPROVAL.fillna("Unknown")
    # Exclude personal contact details. Only the presence of a replacement ID is needed.
    t["HAS_NEW_POLICY"] = t.NEW_POLICY_NUMBER.notna()
    fields = [ID, RM, "PRODUCT", "CURRENCY", "STATUS", "REASON", "RENEWAL_DATE",
              "PREMIUM_AT_RENEWAL", "NEW_PREMIUM", "HAS_NEW_POLICY", "CLIENT_CONTACTED",
              "CLIENT_CONTACTED_DATE", "EDIT_APPROVAL", "POLICY_COVER_TILL", "MODIFIED_DATE"]
    return t[fields].drop_duplicates().rename(columns={
        "STATUS": "OUTCOME", "RENEWAL_DATE": "TRACKER_DATE", "PREMIUM_AT_RENEWAL": "TRACKER_BASE",
    })


def clean_policy(p, tracker):
    p = p.copy()
    p["STATUS1"] = p.STATUS1.str.upper().str.replace(" ", "")
    p["PREMIUM_AT_RENEWAL"] = p.PREMIUM_AT_RENEWAL.where(p.PREMIUM_AT_RENEWAL.gt(0))
    # Fill gaps before deduplication so conflicting valid amounts cannot silently win.
    reference = unique_lookup(tracker, ID)
    p["PREMIUM_AT_RENEWAL"] = p.PREMIUM_AT_RENEWAL.fillna(p[ID].map(reference.TRACKER_BASE))
    p["RENEWAL_DATE"] = p.RENEWAL_DATE.fillna(p[ID].map(reference.TRACKER_DATE))
    return p.drop_duplicates().rename(columns={"STATUS1": "SNAPSHOT_STATUS"})


def build_master(sheets, as_of, window=7):
    audit = audit_sources(sheets, as_of)
    hierarchy = clean_hierarchy(sheets[HIERARCHY], sheets[TRACKER])
    requests, request_issues = clean_requests(sheets[REQUEST], hierarchy)
    tracker = clean_tracker(sheets[TRACKER])
    policies = clean_policy(sheets[POLICY], tracker)
    logging.info("After deduplication: %d policies, %d requests, %d outcomes, %d RMs",
                 len(policies), len(requests), len(tracker), len(hierarchy))

    # The three policy sets match in this workbook. Stop if a new file breaks that contract.
    if not set(policies[ID]) == set(tracker[ID]) == set(requests[ID]):
        raise ValueError("Policy sets differ. Reconcile unmatched keys before publishing.")
    m = policies.merge(tracker, on=ID, validate="one_to_one")
    m = m.merge(requests, on=ID, validate="one_to_one")
    m = m.join(hierarchy, on=RM, validate="many_to_one")
    if m.RELATIONSHIP_MANAGER.isna().any() or not m.REQUESTER_ID.isin(hierarchy.index).all():
        raise ValueError("Missing manager in the hierarchy")
    if not m.OUTCOME.isin(OPEN + ["RENEWED", "NOT RENEWED"]).all():
        raise ValueError("Unrecognised renewal outcome")
    if not m.CURRENCY.isin(["INR", "USD"]).all():
        raise ValueError("Review unrecognised currency before aggregation")

    days = (m.RENEWAL_DATE - as_of).dt.days
    # The combined table has no Excel row number. Identify these issues by policy.
    checks = audit_rows("Reconciliation", m, {
        "Day count mismatch": m.DAYS_TO_RENEWAL.ne(days),
        "Renewal status disagreement": m.SNAPSHOT_STATUS.eq("RENEWED").ne(m.OUTCOME.eq("RENEWED")),
        "Renewal date disagreement": m.RENEWAL_DATE.ne(m.TRACKER_DATE),
        "Base premium disagreement": m.PREMIUM_AT_RENEWAL.ne(m.TRACKER_BASE),
    })
    checks["EXCEL_ROW"] = pd.NA
    audit = pd.concat([audit, request_issues, checks], ignore_index=True)
    policy_issues = audit.loc[audit.TABLE.ne(HIERARCHY)].groupby("KEY").size()

    m["AS_OF_DATE"] = as_of
    m["DAYS_TO_RENEWAL"] = days
    m["RISK_BAND"] = risk_band(m.OUTCOME, days, window)
    m["PREMIUM_AT_RENEWAL"] = m.PREMIUM_AT_RENEWAL.where(m.PREMIUM_AT_RENEWAL.gt(0))
    ratio = m.NEW_PREMIUM / m.PREMIUM_AT_RENEWAL
    m["PR_RATIO"] = ratio.where(ratio.between(0, 5)).round(4)
    m["LAC_PREMIUM"] = (m.NEW_PREMIUM / 100000).round(4)
    m["PREMIUM_DIFF"] = (m.NEW_PREMIUM - m.PREMIUM_AT_RENEWAL).round(2)
    m["DAYS_SINCE_CONTACTED"] = (as_of - m.CLIENT_CONTACTED_DATE).dt.days
    m["ISSUE_COUNT"] = m[ID].map(policy_issues).fillna(0).astype(int)
    m["REQUESTER_DIFFERS"] = m.REQUESTER_ID.ne(m[RM])
    return m.drop(columns=["TRACKER_DATE", "TRACKER_BASE"]).sort_values(ID), audit
