"""Bubs core: the standard-library engine behind Bubs Application Mode.

Nothing here imports a third-party package. The optional web app lives in ``bubs_app``.
"""
__version__ = "2.0.0b12"


class BubsError(Exception):
    """A problem the user can act on (bad plan, missing key, refused tool...)."""
