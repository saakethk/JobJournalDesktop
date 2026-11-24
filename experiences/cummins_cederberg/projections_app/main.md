---
type: project
title: Projections Tracker
start_date: 2026-06-01
end_date: 2026-08-15
---

# Projections Tracker
This was an internal tool I helped develop which supplemented the company's Excel-based projections. It pulled data from multiple Excel sheets covering each project manager's projected usage and their project's allocated budget, then determined whether the PM had used their budget sufficiently, underutilized it, or overutilized it.

I coded this in Python initially utilizing Jupyter Notebooks to create the processing pipeline that was able to aggregate the data from the various sources. Additionally, because of the sensitive nature of this project, I verified all the numbers by building out a validation set where I manually calculated the numbers.

I then converted this validated pipeline to an app that I could distribute across the company. I decided to use [Briefcase](https://briefcase.beeware.org/en/stable/) for this and published numerous versions where I learned about:
- Deployment and distribution for an internal app to around 100 employees
- Patching an app to fix discovered errors in production
- Writing out effective testing suite for Python app codebase
- Familiarized myself with Briefcase framework for Python apps