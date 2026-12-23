# POL-CLOSE-03: Monthly Close Materiality, Tie-Out & Cutoff Policy

**Effective Date:** January 1, 2026 | **Owner:** Accounting & Close Team

## §3.1 Period Cutoff & Backdated Postings
The close period locks on Business Day 2 (`BD2`, the 2nd calendar/business day after month-end). Any journal line posted into a prior close period after the end of that month (`posting_date > period_end_date`) is an **out-of-period / backdated posting** and must be surfaced in the Close Exception Queue for Controller review.

## §3.2 Month-over-Month (MoM) Variance Materiality
Any Partner Firm P&L account whose current-month balance changes by **at least 15% AND at least $2,000** relative to the prior month requires a documented root-cause explanation referencing supporting journal IDs.
- **Legitimate timing variances** (such as documented annual software renewals) require commentary only.
- **Erroneous postings** (such as next-month rent double-booked into the current period) require a **proposed GL reclassification adjustment** to `1300-PREPAID_EXPENSE` for human approval.

## §3.3 Ramp-to-Workday Reconciliation & Duplicate Detection
100% of Ramp corporate card spend for the close period must reconcile to Workday GL lines. Unsynced Ramp transactions must be quantified by firm before close sign-off. Exact duplicate charges (identical merchant, amount, date, and cardholder) must be flagged immediately; consecutive-day travel charges for distinct client trips are valid near-duplicates and should not be auto-rejected.
