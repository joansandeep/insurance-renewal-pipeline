# Insurance renewal pipeline

**8,000 policies · 80 relationship managers · 20 branches · 17 April 2026**

Of 1,160 urgent open policies, 307 have no recorded contact. Eight meet the provisional outreach criteria. The remaining 299 need an eligibility review because of lifecycle status or conflicting renewal information.

[Power BI dashboard](powerbi/Insurance_Renewal_Dashboard.pbix) · [Cleaned master](output/RENEWAL_MASTER.csv) · [Quality report](output/DATA_QUALITY.csv) · [Business rules](docs/business_rules.md)

![Portfolio overview with renewal rates, deadlines, exposure and regional performance](docs/previews/page-1.png)

## Key findings

| Question | Result | Interpretation |
| --- | --- | --- |
| How much of the portfolio renewed? | 1,558 of 8,000 (19.48%) | Includes policies with open decisions in the denominator. |
| How often did a closed decision result in renewal? | 1,558 of 3,209 (48.55%) | Excludes 4,791 open cases. |
| Which policies need attention? | 913 overdue and 247 due within seven days | These open cases have ₹23.34 crore and US$60.55 million in base premium exposure. |
| Where is follow-up most needed? | West has 66 uncontacted urgent cases. North has the highest share at 29.21%. | Use volume for staffing and share for coverage comparisons. |
| What changed in premiums? | INR grew 4.86% and USD grew 4.76% | Compare matched renewed policies in each currency. |
| How reliable are the labels? | 2,803 policies disagree on renewal status | Using the snapshot would raise the reported rate by 6.61 percentage points. |

## Dashboard and navigation

Download the PBIX and open it in Power BI Desktop. The data is embedded. Click a page name below for its static preview. Use the live report for slicers, sorting and cross-filtering.

| Page | Decision |
| --- | --- |
| [Overview](docs/previews/page-1.png) | Compare progress with deadlines and premium exposure. |
| [Regions](docs/previews/page-2.png) | Identify branches below the portfolio renewal rate. |
| [Managers](docs/previews/page-3.png) | Compare conversion, decision counts and contact coverage. |
| [Outreach](docs/previews/page-4.png) | Separate potential calls from cases needing review. |
| [Premiums](docs/previews/page-5.png) | Examine growth by product, region and currency. |
| [Quality](docs/previews/page-6.png) | Review source exceptions and quantify conflicting outcomes. |

## Architecture

```mermaid
flowchart LR
    W["Four Excel sheets"] --> I["Pandas ingestion and profiling"]
    I --> T["Flag issues, clean and join"]
    T --> V["Validate one row per policy"]
    V --> M["RENEWAL_MASTER.csv"]
    T --> Q["DATA_QUALITY.csv"]
    M --> B["Power BI Desktop"]
    Q --> B
    M --> A["Private Azure Blob Storage"]
    Q --> A
```

Python runs locally. [Azure Blob Storage](docs/azure.md) holds verified copies of the curated outputs. Desktop reads the local CSVs and requires no cloud connection to review the saved report.

## Power BI model

```mermaid
flowchart TB
    Managers["Managers"] -->|"1 to many · RM_ENTRA_ID"| R["Renewals · one row per policy"]
    Products["Products"] -->|"1 to many · PRODUCT"| R
    Calendar["Calendar"] -->|"1 to many · RENEWAL_DATE"| R
    Audit["Audit · independent source rule counts"]
```

Managers represent the tracker owner. The requester remains a separate attribute. Only 101 policies share the same RM in both roles. Joining on both policy and manager would lose 7,899 policies. The disconnected audit table prevents source-level rule counts from being incorrectly attributed to individual managers.

## Reproduce and verify

Use Python 3.11 or newer. The project was tested with Python 3.14.3. From the repository root, install the pinned dependencies and run the packaged checks.

```powershell
python -m pip install -r requirements.txt
python -m unittest -v
```

Eight checks run against the supplied outputs and synthetic inputs. Another eight integration tests run when the original assessment workbook is present. The workbook is excluded for confidentiality. For a full run, place the authorised input in the project root as `Insurance_Renewal_Dataset.xlsx`. If it has the original `_DIRTY` suffix, rename your local copy or pass its path using `--source`.

```powershell
python pipeline.py --source Insurance_Renewal_Dataset.xlsx --as-of 2026-04-17 --window 7
python -m unittest -v
```

To refresh the report on another machine, open **Home > Transform data > Edit parameters**. Set **DataFolder** to the full local path of the output directory without a trailing backslash. Apply changes and refresh. The date and seven-day text in page headings and notes describe this extract. Update them if changing the reporting assumptions.

## Implementation and audit trail

| Component | Purpose |
| --- | --- |
| [Ingestion](ingest.py) and [source profile](output/SOURCE_PROFILE.csv) | Check schemas, types, counts, nulls and cardinality across 65 fields. |
| [Source checks](quality.py) and [quality summary](output/DATA_QUALITY.csv) | Flag problems before correction. The row-level issue log stays local. |
| [Transformations](transform.py) | Resolve duplicates, validate relationships and derive policy metrics. |
| [Validation](validate.py) and [results](output/VALIDATION.csv) | Independently check 15 conditions on the cleaned data. |
| [Pipeline](pipeline.py) and [tests](test_pipeline.py) | Run the workflow and verify the supplied snapshot. |
| [Azure setup](azure/setup.ps1) and [publication](azure/publish.ps1) | Create private storage and verify uploaded files by SHA-256. |

**Confidential assessment material.** The report, previews and cleaned data retain policy and manager identifiers. Limit access to authorised reviewers.
