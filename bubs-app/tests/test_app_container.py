"""2.0.0b3: the Docker image and compose file, and `open`."""
import argparse
import os
import shutil
import tempfile
import unittest
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import cli


def read(name):
    with open(os.path.join(app_helpers.APP, name), encoding="utf-8") as f:
        return f.read()


class ContainerFilesTest(unittest.TestCase):
    def test_dockerfile_runs_as_a_user_keeps_data_in_a_volume_and_checks_health(self):
        d = read("Dockerfile")
        self.assertIn("USER bubs", d)
        self.assertIn('VOLUME ["/data"]', d)
        self.assertIn("BUBS_HOME=/data", d)
        self.assertIn("HEALTHCHECK", d)
        self.assertIn("bubs_core/skill/SKILL.md", d)          # refuses a build without the skill files
        self.assertIn("-p 127.0.0.1:8765:8765", d)            # the documented port stays on this computer

    def test_compose_publishes_on_localhost_only_and_points_at_ollama(self):
        c = read("compose.yaml")
        self.assertIn('"127.0.0.1:8765:8765"', c)
        self.assertIn("BUBS_OLLAMA_BASE_URL: http://ollama:11434", c)
        self.assertNotIn("_API_KEY:", c.split("services:")[1].split("ollama:")[0].replace("# ", ""))


class ContainerServeTest(unittest.TestCase):
    def test_only_the_container_listens_beyond_localhost(self):
        try:
            import uvicorn  # noqa: F401
            from bubs_app import server
        except ImportError:
            self.skipTest("needs the web extra")
        seen = {}
        with mock.patch("uvicorn.run", lambda app, host, port, log_level: seen.update(host=host)), \
                mock.patch.object(server, "create_app", lambda token=None, person=None: object()), \
                mock.patch("bubs_core.service.load_env_file", return_value=[]), \
                mock.patch("bubs_core.service.api_token", return_value="t" * 32), \
                mock.patch("bubs_core.service.person_key", return_value="p" * 32):
            with mock.patch.dict(os.environ, {"BUBS_CONTAINER": "1"}):
                server.serve(service=True)
            self.assertEqual(seen["host"], "0.0.0.0")
            with mock.patch.dict(os.environ, {"BUBS_CONTAINER": ""}):
                server.serve(service=True)
            self.assertEqual(seen["host"], "127.0.0.1")


class OpenTest(unittest.TestCase):
    def test_opens_a_running_app_without_starting_another(self):
        opened, out = [], []
        with mock.patch.object(cli, "running", return_value=True), mock.patch("subprocess.Popen") as popen, \
                mock.patch.object(cli, "_web_code_fragment", return_value="#code=abc"):
            code = cli._open(argparse.Namespace(port=8765), out.append, opener=opened.append)
        self.assertEqual(code, 0)
        self.assertEqual(opened, ["http://127.0.0.1:8765/#code=abc"])
        self.assertNotIn("abc", " ".join(out))            # the code is opened, never printed
        popen.assert_not_called()

    def test_says_so_when_it_does_not_come_up(self):
        out, home = [], tempfile.mkdtemp(prefix="bubs-open-")
        self.addCleanup(shutil.rmtree, home, True)
        with mock.patch.object(cli, "running", return_value=False), mock.patch("subprocess.Popen"), \
                mock.patch.dict("sys.modules", {"fastapi": mock.Mock(), "uvicorn": mock.Mock()}), \
                mock.patch.dict(os.environ, {"BUBS_HOME": home}):
            code = cli._open(argparse.Namespace(port=8765), out.append, opener=lambda u: None, wait=0.1)
        self.assertEqual(code, 1)
        self.assertIn("isn't answering", out[-1])


if __name__ == "__main__":
    unittest.main()
