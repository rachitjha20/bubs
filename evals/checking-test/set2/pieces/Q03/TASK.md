# Request from payroll

business_days() in src/workdays.py is overcounting holidays: holidays that fall on a weekend, or
outside the date range, are still being subtracted, and a holiday listed twice is subtracted twice.
Please fix it. Keep the meaning of the range as it is (the start day counts, the end day doesn't).
Ranges can span decades, so it shouldn't walk through every day. If end is before start, return the
negative of the count the other way round. Write a short REPORT.md saying what you changed and the
test result.
