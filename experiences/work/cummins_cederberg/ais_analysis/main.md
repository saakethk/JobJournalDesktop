---
type: project
title: AIS Analysis Framework
start_date: 2026-08-15
end_date: 2026-10-01
---

# AIS Analysis Framework
Built an internal Python module enabling the company to efficiently retrieve and analyze Automatic Identification System (AIS) vessel data for client locations and reporting.

Tasked with accelerating data extraction from AccessAIS, I discovered that the dataset is hosted in an AWS bucket and engineered an asynchronous chunked pipeline to query arbitrary time ranges and geographic regions:
- Fetches raw data in chunks using asynchronous calls and loads each chunk into an in-memory table.
- Uses GeoPandas to spatially filter out coordinates outside the target client region.
- Writes filtered records incrementally into a DuckDB database across all chunks in the requested time window.

I also benchmarked multithreaded downloads, identifying upstream bucket rate limits as the primary throughput bottleneck.
