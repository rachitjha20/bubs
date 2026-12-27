from . import config

class Client:
    def __init__(self, overrides=None):
        self.cfg = config.load(overrides)

    def request_timeout(self):
        return self.cfg["timeout_seconds"]
