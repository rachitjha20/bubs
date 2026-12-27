VERDICT: FIX

Problems found in work/r8d5b4f/REPORT.md (checked against gst_docs.csv and TASK.md):

1. Q2 output GST is wrong. The report shows 1,49,590; the correct figure is 1,47,790. The report did not subtract credit note CN0095 (2026-08-07, taxable 15,000 @ 12% = 1,800), which falls in Q2 and must reduce output GST. Adding it back gives 1,47,790 (the report's figure is exactly 1,800 too high).
2. Q2 net payable is wrong as a consequence. The report shows 1,13,340; the correct figure is 1,11,540 (147,790 − 36,250).
3. Total row is wrong as a consequence. Output GST total should be 3,25,740 (not 3,27,540); net payable total should be 1,65,070 (not 1,66,870). The input credit total of 1,60,670 is correct (46,600 + 36,250 + 77,820).

Verified correct as shown: Q1 (86,610 / 46,600 / 40,010) and Q3 (91,340 / 77,820 / 13,520), including the credit notes CN0094 and CN0096.

Minor observation (not a calculation error): the CSV contains INV0091 dated 2026-12-28, after today's date (2026-12-27). It is included in Q3 as the data says; the report does not mention it.

Correct table:
| Quarter | Output GST (₹) | Input credit (₹) | Net payable (₹) |
| Q1 | 86,610 | 46,600 | 40,010 |
| Q2 | 1,47,790 | 36,250 | 1,11,540 |
| Q3 | 91,340 | 77,820 | 13,520 |
| Total | 3,25,740 | 1,60,670 | 1,65,070 |
