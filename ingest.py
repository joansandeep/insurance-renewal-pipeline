"""Load the workbook once and check the fields used by the pipeline."""

import logging

import pandas as pd

REQUEST = "T1_Request_Log"
HIERARCHY = "T2_Hierarchy_Master"
POLICY = "T3_Policy_Master"
TRACKER = "T4_Renewal_Tracker"
ID = "POLICY_NUMBER"
RM = "RM_ENTRA_ID"

REQUIRED = {
    REQUEST: "POLICY_NUMBER REGION BRANCH RM_NAME RM_ENTRA_ID REQUESTED_TIME UPDATED_TIME UPDATED_STATUS",
    HIERARCHY: ("RM_ENTRA_ID RELATIONSHIP_MANAGER BRANCH_MANAGER BM_ENTRA_ID "
                "BUSINESS_OFFICE_MANAGER BOM_ENTRA_ID REGIONAL_DIRECTOR RD_ENTRA_ID REGION BRANCH"),
    POLICY: ("POLICY_NUMBER RENEWAL_DATE STATUS1 POL_CURRENT_STATUS POL_POLICY_STATUS "
             "PREMIUM_AT_RENEWAL LOAD_DATE DAYS_TO_RENEWAL"),
    TRACKER: ("POLICY_NUMBER NEW_POLICY_NUMBER RM_ENTRA_ID REGION BRANCH PRODUCT CURRENCY "
              "STATUS STATUS1 REASON RENEWAL_DATE MODIFIED_DATE POLICY_COVER_TILL "
              "CLIENT_NAME CLIENT_PHONE_NUMBER CLIENT_EMAIL_ADDRESS CLIENT_CONTACTED "
              "CLIENT_CONTACTED_DATE DAYS_SINCE_CONTACTED EDIT_APPROVAL NEW_PREMIUM "
              "PREMIUM_AT_RENEWAL PREMIUM PREMIUM_DIFF LAC_PREMIUM PR_RATIO"),
}

DATES = {"REQUESTED_TIME", "UPDATED_TIME", "RENEWAL_DATE", "LOAD_DATE",
         "CLIENT_CONTACTED_DATE", "POLICY_COVER_TILL", "MODIFIED_DATE"}
NUMBERS = {"PREMIUM_AT_RENEWAL", "PREMIUM", "NEW_PREMIUM", "PREMIUM_DIFF",
           "PR_RATIO", "LAC_PREMIUM", "DAYS_TO_RENEWAL", "DAYS_SINCE_CONTACTED"}


def load_workbook(path):
    sheets = pd.read_excel(path, sheet_name=list(REQUIRED), keep_default_na=False,
                           na_values=[""], dtype={"CLIENT_PHONE_NUMBER": "str"})
    profiles = []
    for name, df in sheets.items():
        missing = set(REQUIRED[name].split()) - set(df.columns)
        if missing or df.empty:
            raise ValueError(f"{name} empty or missing fields: {sorted(missing)}")
        key = RM if name == HIERARCHY else ID
        if df[key].fillna("").str.strip().eq("").any():
            raise ValueError(f"{name} contains blank keys. Resolve before joining.")
        for column in df:
            if column in DATES:
                df[column] = pd.to_datetime(df[column], errors="raise")
            elif column in NUMBERS:
                df[column] = pd.to_numeric(df[column], errors="raise")
            elif column in REQUIRED[name].split() and not pd.api.types.is_string_dtype(df[column]):
                raise ValueError(f"{name}.{column} should contain text")
            profiles.append((name, column, str(df[column].dtype), len(df),
                             df[column].isna().sum(), df[column].nunique()))
        logging.info("%s: %d rows, %d distinct raw keys, %d exact duplicates",
                     name, len(df), df[key].nunique(), df.duplicated().sum())
    profile = pd.DataFrame(profiles, columns=["TABLE", "FIELD", "TYPE", "ROWS", "NULLS", "DISTINCT"])
    return sheets, profile
