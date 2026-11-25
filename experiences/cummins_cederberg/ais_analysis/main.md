---
type: project
title: AIS Analysis Framework
start_date: 2026-08-15
end_date: 2026-10-01
---

# AIS Analysis Framework
This is an internal Python module I developed to let the company run data analysis on AIS data for relevant client locations and their reports.

The company tasked me with finding a way to make pulling and analyzing large volumes of data from AccessAIS more efficient.

I started by working out how to retrieve the data programmatically. I learned that AccessAIS stores its data in an AWS bucket, so I wrote a script that uses asynchronous calls to efficiently gather data for any time period and any specific location. The script pulls the data in chunks, ingests each chunk into an in-memory table, and uses geopandas to filter out points outside the relevant region. It then writes the remaining points for that chunk into a DuckDB database and repeats the process for every other chunk in the time period. I also experimented with multithreading to speed up downloads, but found that the bucket's rate limits were the primary bottleneck.
