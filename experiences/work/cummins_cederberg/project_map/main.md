---
type: project
title: Company Project Map
start_date: 2026-06-01
end_date: 2026-11-15
---

# Company Project Map
Developed an internal web application indexing 13+ years of company project records, allowing employees to search, filter, and explore historical projects geographically.

### Prototyping & Data Pipeline
- **Frontend Prototype (Month 1):** Built an interactive map prototype using mapping APIs and Kepler.gl to give staff an intuitive, familiar interface.
- **Schema Standardization & Extraction:** Because project record formats had evolved over more than a decade, I designed a unified schema and evaluated regex, traditional ML, and local LLMs for extraction. I selected local LLMs and engineered a fault-tolerant pipeline capable of parsing 13,000+ project documents under resource constraints, featuring:
  - Checkpointing and progress persistence across failures
  - Reasoning traces and observability for inferred locations
  - Efficient batching against Google Cloud's Geocoding API and Mapbox's API
- **Validation & Feedback Loop:** Spent over a month validating extracted records and built an in-app error-reporting workflow for continuous data improvement.

### Integration & Deployment
- Connected the validated dataset to the frontend and iterated with my project manager in an agile workflow for roughly one month.
- Partnered with the IT department to deploy the application internally, gaining hands-on experience with secure networks, VPNs, and inbound/outbound traffic monitoring.
- Officially launched the app in the first week of November and presented it to 100+ employees at the company's weekly coordination meeting.