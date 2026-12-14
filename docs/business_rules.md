# Business rules and interpretation
## Source reconciliation


**One row per policy.** The raw three-way policy join gives 8,122 rows. All three policy key sets contain the same 8,000 policies. Resolve repeated rows first and require one-to-one joins. Reject mismatched policy sets and unresolved duplicate tracker or policy keys before writing files. Request history is represented by the latest update, preferring a known status on a tie. Time reversals are flagged and the unusable update time is cleared. If genuine event histories arrive, retain a separate request fact for process analysis.

**Responsibility.** T1 describes who requested work. T4 describes the RM attached to the outcome. Only 101 policies show the same RM in both roles. Joining on both identifiers would discard 7,899 policies. Attribute performance to the tracker RM as a business assumption and preserve the requester separately. Correct four doubled RM prefixes, standardise region case and use the unique tracker geography per RM to fill missing hierarchy values. The extract resolves to 80 distinct managers. Report the 18 request-region mismatches separately.

**Reporting date.** After filling 80 missing T3 dates from T4, renewal date minus supplied days gives 17 April 2026 for 7,960 policies. Contact date plus recorded contact age independently gives that date for all 6,015 contacted policies. The dominant load date is 15 April. Use 17 April for urgency and flag 40 day-count differences. Preserve load dates and request timestamps that fall after the reporting day for audit. Outcomes are observed in the extract, so this is an operational snapshot with a derived reference date.

**Renewal outcome.** Use T4 STATUS. All 1,528 distinct replacement numbers belong to renewed policies and all 1,651 loss reasons belong to non-renewals. Flag 30 renewals without replacement numbers. Keep the separate T3 STATUS1 label. It marks 2,087 policies renewed, but only 421 overlap with the 1,558 tracker renewals. The two sources disagree on 2,803 policies. Confirm the business meaning with the process owner before using these results for incentives.

**Premium.** Fill missing or nonpositive T3 base amounts from the corresponding tracker record. Correct negative new premiums only when the positive premium and base plus premium difference both confirm the amount. Recompute PR_RATIO as new divided by base, with valid range 0 to 5. Divide new premium by 100,000 for LAC_PREMIUM. Normalise Rs to INR and usd to USD. Measure realised growth on renewed policies with valid pairs using total new divided by total base minus one. A simple average of ratios gives tiny policies the same weight as large policies.

**Quality.** Missing comments are optional. Missing contact dates are expected when CLIENT_CONTACTED is No. Missing names, malformed contact details and approval gaps are recorded without inventing values. Client names, emails, phone numbers and free text are excluded from the reporting file. ISSUE_COUNT counts source and reconciliation rule hits per policy, including repaired issues. It excludes hierarchy-level hits. A single policy can trigger several rules.


## Report pages


- **Overview** shows 8,000 policies and 1,558 renewals. The portfolio rate is 19.48%. Among the 3,209 policies with a final decision, the rate is 48.55%. Clear selections in the outcome chart before quoting these rates. Selecting a status narrows the denominator.
- **Regions** compares each branch with the portfolio under the same product and renewal month selections. A negative gap in percentage points is shaded orange. West has the largest uncontacted urgent queue, while North has the largest uncontacted share of urgent cases.
- **Managers** ranks the tracker RM by renewals divided by final decisions. Managers without a decision are unranked. Ties use the manager label in ascending order. With fewer than 20 ranked managers the two groups split the selection without overlap, with the extra manager in the upper half. Use the decision counts to assess sample size. Orange coverage cells are below the portfolio contact rate, 75.19% without filters.
- **Outreach** starts from the 307 urgent cases with no recorded client contact. The working rule requires ACTIVE in POL_CURRENT_STATUS, IN_FORCE in POL_POLICY_STATUS and no RENEWED snapshot label. There are eight candidates and 299 cases for review. Review reasons report the first failed check. All candidates still require eligibility confirmation. The data cannot establish consent, contactability or actual lapse probability.
- **Premiums** compares the same renewed policies on both sides of the calculation. Weighted growth equals total new premium divided by total base premium minus one. There are 963 increases, 595 decreases and no unchanged premiums. The two currencies are never added together. An INR crore is ten million rupees. USD amounts use millions.
- **Quality** compares source labels with tracker outcomes. The snapshot counts 1,666 renewals that the tracker does not, and misses 1,137 that the tracker records. The net difference of 529 would lift the overall rate by 6.61 percentage points. This is why the report uses the tracker as the outcome source and makes disagreements visible.

## Scope and assumptions

Urgent exposure is the base premium on 913 overdue and 247 upcoming open policies due in zero to seven days. It includes cases requiring eligibility review and previously contacted clients. The totals of ₹23.34 Cr and $60.55M are potential exposure. They are not predicted losses or expected recoveries.

The disconnected source audit counts rule occurrences across the entire extract. Each raw row may have multiple issues. Of 4,102 hits, 627 are classified as corrected in the reporting data, leaving 3,475 for review. This calculation assigns disposition by the rule and the cleaning performed for this extract. It is not a second audit of the source system. The 3,580 distinct flagged policies include corrected issues and exclude hierarchy-only hits.

Corrected rules cover duplicate consolidation, manager ID and hierarchy repairs, missing requester names, format standardisation, filled renewal dates, verified premium repairs, recalculated ratios and day counts. Unverified dates, missing or malformed personal details, unknown workflow data and status conflicts remain for review. Severity is an analytical assumption. High severity covers status conflicts, missing replacement numbers, invalid amounts, premium ratios and critical renewal date issues. Low severity covers casing, currency labels and selected descriptive gaps. Other checks are medium. See the Audit partition in the model for the exact rule lists.


## Premium ratio

The policy-level field `PR_RATIO` is the new premium divided by the renewal base. The report uses the weighted portfolio growth rate for valid, renewed pairs. Use the following optional DAX query in Desktop to display the equivalent ratios alongside growth without modifying the report.

```dax
EVALUATE
    SUMMARIZECOLUMNS(
        Renewals[CURRENCY],
        "Renewed premium ratio", DIVIDE([Renewed premium], [Renewed base]),
        "Growth", [Premium growth]
    )
```

The expected ratios are 1.0486 for INR and 1.0476 for USD. The corresponding growth rates are 4.86% and 4.76%.

## Validation limits

[Post-cleaning checks](../output/VALIDATION.csv) count failures in the exported policy fields. A cleared invalid timestamp can pass the ordering check while the original source issue stays open. The checks cannot validate omitted contact details, resolve contradictory source statuses or establish outreach authorisation. Missing client details and contact information are never fabricated.
