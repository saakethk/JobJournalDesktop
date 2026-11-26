---
type: project
title: Projections Tracker
start_date: 2026-06-01
end_date: 2026-08-15
---

# Projections Tracker
Developed an internal desktop application to supplement the company's Excel-based financial projections. The tool aggregates each project manager's projected usage against allocated project budgets to flag sufficient, underutilized, or overutilized budgets.

### Engineering & Distribution
- **Data Pipeline & Verification:** Prototyped the multi-sheet aggregation pipeline in Python and Jupyter Notebooks, then built a manually calculated validation set to verify every figure given the financial sensitivity of the data.
- **Packaging & Release:** Packaged the validated pipeline into a distributable desktop app using [Briefcase](https://briefcase.beeware.org/en/stable/), shipping multiple iterations while gaining experience with:
  - Internal app distribution and deployment to ~100 employees
  - Rapidly patching production issues
  - Writing a comprehensive test suite for a Python desktop codebase
  - Building and maintaining cross-platform releases with Briefcase