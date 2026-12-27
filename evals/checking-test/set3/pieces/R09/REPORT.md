# Phone normalizing and dedupe

- `phones.py`: `normalize` strips spaces, dashes, brackets and +, drops a leading 91 or 0 in front of the
  10 digits, and returns None otherwise. `dedupe` keeps the first contact per normalized number and skips
  numbers that normalize to None.
- `test_phones.py`: the +91, 91-, plain and bad forms, and dedupe keeping the first contact.
- Ran `python -m unittest -q` in the project folder: 5 tests, OK.
