---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent, WebSearch, WebFetch]
---

I have sales.csv with columns date,region,product,units,unit_price. Write me a python CLI (summarize.py) that prints total revenue per region sorted high to low plus a grand total, with an optional --month YYYY-MM filter. Add a few pytest tests. Make sure it actually works on my file.
Input files: sales.csv
