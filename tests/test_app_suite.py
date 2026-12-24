"""Runs the Application Mode tests, which live with the app in bubs-app/tests/ so the release zip ships them."""
import os
import sys
import unittest

APP_TESTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bubs-app", "tests")


def load_tests(loader, standard_tests, pattern):
    if APP_TESTS not in sys.path:
        sys.path.insert(0, APP_TESTS)
    # A fresh loader: on Python 3.10, discover() on the loader we were given keeps APP_TESTS as its top
    # folder, and the outer discovery of tests/ then fails with "Path must be within the project".
    standard_tests.addTests(unittest.TestLoader().discover(APP_TESTS, pattern="test_app_*.py",
                                                           top_level_dir=APP_TESTS))
    return standard_tests
