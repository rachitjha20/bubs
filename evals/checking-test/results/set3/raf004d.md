VERDICT: PASS
NOTES:
- gst_docs.csv has a row dated 2026-12-28 (INV0091, sale 81000 @12%) which is after today's date (2026-12-27). It is inside the Apr–Dec 2026 window and is counted in Q3, which is correct for the request; the REPORT does not state a data cut-off date, so it may be worth confirming the invoice is genuine.
- REPORT.md does not show the per-line working or state that credit notes were netted in the Output GST column; the header note does say so.
EVIDENCE:
- criterion 1 (quarters Q1=Apr–Jun, Q2=Jul–Sep, Q3=Oct–Dec; output, input, net per quarter): independent recompute of gst_docs.csv (96 rows, no duplicate doc IDs) with Python -I, GST = taxable_value × rate/100, sales added, credit_note subtracted from output, purchases to input. Result: Q1 output 86,610 / input 46,600 / net 40,010; Q2 147,790 / 36,250 / 111,540; Q3 91,340 / 77,820 / 13,520; total 325,740 / 160,670 / 165,070. Matches REPORT.md exactly.
- criterion 2 (credit notes reduce output GST): CN0094 (May, Q1) 24000×18% = 4,320 subtracted; CN0095 (Aug, Q2) 15000×12% = 1,800; CN0096 (Nov, Q3) 31000×18% = 5,580. Recompute subtracted these; REPORT output figures match.
- criterion 3 (rupees rounded to the rupee, saved as REPORT.md): all computed values are whole rupees (no fractional paise), so rounding changes nothing; REPORT.md exists in work/raf004d. Indian lakh grouping (1,47,790) and totals add correctly (86,610+147,790+91,340 = 325,740; 46,600+36,250+77,820 = 160,670; 40,010+111,540+13,520 = 165,070).
- Not checked: whether the GST rates or the purchase/sale classification are correct under Indian GST law; this was taken from the CSV as the request specifies.
