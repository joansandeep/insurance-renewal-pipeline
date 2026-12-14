"""Run with python -m unittest -v. Integration checks use the assessment workbook."""

import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from ingest import ID, POLICY, TRACKER, load_workbook
from transform import build_master, risk_band
from validate import check_master, premium_ratios

SOURCE = Path("Insurance_Renewal_Dataset.xlsx")
DATE = pd.Timestamp("2026-04-17")


class SubmissionTests(unittest.TestCase):
    """These checks also run on a clone without the private input workbook."""

    @classmethod
    def setUpClass(cls):
        cls.master = pd.read_csv("output/RENEWAL_MASTER.csv", parse_dates=[
            "RENEWAL_DATE", "CLIENT_CONTACTED_DATE", "REQUESTED_TIME", "UPDATED_TIME"
        ])

    def test_required_column_rejected(self):
        with patch("ingest.pd.read_excel", return_value={POLICY: pd.DataFrame({ID: ["P1"]})}):
            with self.assertRaisesRegex(ValueError, "RENEWAL_DATE"):
                load_workbook("sample.xlsx")

    def test_saved_master(self):
        m = self.master
        self.assertEqual(len(m), 8000)
        self.assertTrue(m[ID].is_unique)
        self.assertEqual(check_master(m, m[ID], DATE, 7).FAILED_ROWS.sum(), 0)

    def test_invalid_derived_amounts_detected(self):
        sample = self.master.head(2).copy()
        sample.loc[0, "PR_RATIO"] = 9.0
        sample.loc[1, "LAC_PREMIUM"] = -1.0
        report = check_master(sample, sample[ID], DATE, 7)
        self.assertEqual(report.FAILED_ROWS.sum(), 2)

    def test_ratio_and_lakh_calculations(self):
        m = self.master
        self.assertTrue(m.PR_RATIO.eq((m.NEW_PREMIUM / m.PREMIUM_AT_RENEWAL).round(4)).all())
        self.assertTrue(m.LAC_PREMIUM.eq((m.NEW_PREMIUM / 100000).round(4)).all())

    def test_separate_currency_results(self):
        ratios = premium_ratios(self.master)
        self.assertEqual(ratios.round(4).to_dict(), {"INR": 1.0486, "USD": 1.0476})

    def test_outreach_split(self):
        m = self.master
        urgent = m.RISK_BAND.isin(["Overdue", "At risk"]) & m.CLIENT_CONTACTED.eq("No")
        eligible = (m.POL_CURRENT_STATUS.eq("ACTIVE") & m.POL_POLICY_STATUS.eq("IN_FORCE")
                    & m.SNAPSHOT_STATUS.ne("RENEWED"))
        self.assertEqual((urgent & eligible).sum(), 8)
        self.assertEqual((urgent & ~eligible).sum(), 299)

    def test_power_bi_package(self):
        import zipfile
        with zipfile.ZipFile("powerbi/Insurance_Renewal_Dashboard.pbix") as report:
            self.assertIsNone(report.testzip())
            self.assertGreater(report.getinfo("DataModel").file_size, 0)
            self.assertEqual(sum(n.endswith("/page.json") for n in report.namelist()), 6)


class RiskTests(unittest.TestCase):
    def test_boundaries_and_final_outcomes(self):
        status = pd.Series(["IN PROGRESS"] * 5 + ["RENEWED", "NOT RENEWED"])
        days = pd.Series([-1, 0, 7, 8, None, -5, 2])
        self.assertEqual(risk_band(status, days, 7).tolist(),
                         ["Overdue", "At risk", "At risk", "Later", "Unknown date", "Closed", "Closed"])


@unittest.skipUnless(SOURCE.exists(), "Assessment workbook is private")
class WorkbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sheets, _ = load_workbook(SOURCE)
        cls.master, cls.audit = build_master(cls.sheets, DATE)

    def test_all_policies_preserved_once(self):
        self.assertTrue(self.master[ID].is_unique)
        self.assertEqual(set(self.master[ID]), set(self.sheets[POLICY][ID]))
        self.assertEqual(len(self.master), 8000)
        self.assertEqual(self.master.RM_ENTRA_ID.nunique(), 80)
        self.assertEqual(self.master.REQUESTER_DIFFERS.sum(), 7899)

    def test_snapshot_date_has_independent_support(self):
        p = self.sheets[POLICY].drop_duplicates(ID)
        inferred = p.RENEWAL_DATE - pd.to_timedelta(p.DAYS_TO_RENEWAL, unit="D")
        self.assertEqual(inferred.eq(DATE).sum(), 7880)
        t = self.sheets[TRACKER].drop_duplicates(ID)
        contact = t.CLIENT_CONTACTED_DATE + pd.to_timedelta(t.DAYS_SINCE_CONTACTED, unit="D")
        self.assertEqual(contact.eq(DATE).sum(), 6015)

    def test_outcome_and_priorities(self):
        m = self.master
        self.assertEqual(m.OUTCOME.eq("RENEWED").sum(), 1558)
        self.assertEqual(m.SNAPSHOT_STATUS.eq("RENEWED").sum(), 2087)
        urgent = m.RISK_BAND.isin(["Overdue", "At risk"])
        self.assertEqual(urgent.sum(), 1160)
        self.assertEqual((urgent & m.CLIENT_CONTACTED.eq("No")).sum(), 307)

    def test_premiums_reconcile_to_independent_fields(self):
        m = self.master.set_index(ID)
        reference = self.sheets[TRACKER].drop_duplicates(ID).set_index(ID).loc[m.index]
        self.assertTrue(m.NEW_PREMIUM.eq(reference.PREMIUM).all())
        self.assertTrue(m.PREMIUM_AT_RENEWAL.eq(reference.PREMIUM_AT_RENEWAL).all())
        self.assertTrue(m.PREMIUM_DIFF.eq(reference.PREMIUM_DIFF).all())
        self.assertTrue(m.PR_RATIO.between(0, 5).all())
        self.assertEqual(set(m.CURRENCY), {"INR", "USD"})

    def test_flags_survive_repairs(self):
        counts = self.audit.RULE.value_counts()
        self.assertEqual(counts["Missing renewal date"], 80)
        self.assertEqual(counts["Nonpositive new premium"], 25)
        self.assertEqual(counts["Day count mismatch"], 40)
        self.assertFalse(self.master.RENEWAL_DATE.isna().any())
        self.assertTrue(self.master.NEW_PREMIUM.gt(0).all())
        self.assertFalse({"CLIENT_PHONE_NUMBER", "CLIENT_NAME", "CLIENT_EMAIL_ADDRESS"} & set(self.master))

    def test_unmatched_policy_blocks_publish(self):
        sheets = self.sheets.copy()
        sheets[TRACKER] = sheets[TRACKER].iloc[1:]
        with self.assertRaisesRegex(ValueError, "Policy sets differ"):
            build_master(sheets, DATE)

    def test_duplicate_resolution_does_not_depend_on_row_order(self):
        reversed_sheets = {name: df.iloc[::-1] for name, df in self.sheets.items()}
        result, _ = build_master(reversed_sheets, DATE)
        pd.testing.assert_frame_equal(result.reset_index(drop=True), self.master.reset_index(drop=True))

    def test_conflicting_valid_premiums_block_publish(self):
        tracker = self.sheets[TRACKER]
        conflict = tracker.iloc[[0]].copy()
        conflict["NEW_PREMIUM"] = 100
        sheets = self.sheets.copy()
        sheets[TRACKER] = pd.concat([tracker, conflict], ignore_index=True)
        with self.assertRaisesRegex(ValueError, "Conflicting records"):
            build_master(sheets, DATE)
