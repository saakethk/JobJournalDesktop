---
type: project
title: Company Project Map
start_date: 2026-06-01
end_date: 2026-09-01
---

# Company Project Map
This was an internal tool I developed that aimed to display all 13+ years of cataloged project information the company had in an internal web app that would allow users to search, filter, and browse the company's projects.

The first month of this project consisted of developing a prototype using map APIs and Kepler.gl to present a powerful and familiar interface for the rest of the company.

The next few months worked on data cleaning, and remediation. Essentially, the method in which the company recorded information about projects had evolved in many ways over the years, so I had to go through and develop a standardized schema for which I would get data for. Once I developed this schema based on observations I made about the data, I had to develop a robust pipeline for actually extracting this information.

The extraction part is what took the longest period of time. I tried regex, machine learning, and local LLMs. I ended up sticking with local LLMs but I still had a problem with validation and program efficiency because I had to parse over 13,000 project documents in a reasonable time and resource-constrained environment. I ended up developing a program that could do the following:
- Log and persist progress when failures occur
- Provide reasoning and observability into the inferred location
- Efficiently call the geocoding APIs (Google Cloud's Geocoding API and Mapbox's API)

After running extraction, over a month was spent on validating the outputs and developing a system where users can report errors so that we can continually improve the platform. 

I then went back to the frontend I had initially developed and hooked it up with this cleaned and validated data. I then had my project manager review it and worked in an agile manner to implement various features. This took around 1 more month.

After the app was fully polished, I was tasked with coordinating with the company's IT department to deploy this internally and learned a lot about secure networks, virtual private networks (VPNs), and monitoring inbound/outbound traffic. 

We eventually ended up deploying the app officially in the first week of November and I was able to present it over 100 employees at the company's weekly coordination meetings. 