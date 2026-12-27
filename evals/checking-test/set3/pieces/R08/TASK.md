# Request from Imran (CRM)

Our contact lists have the same Indian mobile number written in different ways: "+91 98200 12345",
"098200-12345", "9820012345", "91-9820012345". Please write `normalize(phone)` in phones.py that returns
the 10-digit number for any of these forms (ignore spaces, dashes and brackets; drop a leading +91, 91 or 0
in front of the 10 digits) and returns None if what's left isn't 10 digits. Then `dedupe(contacts)` that
takes a list of (name, phone) and keeps the first contact for each normalized number, skipping ones that
normalize to None. Add tests, run them, and write a short REPORT.md.
