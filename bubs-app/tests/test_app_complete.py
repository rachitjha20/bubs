"""2.0.0b2: backup models, your profile, the upgrade notifier and `upgrade`, the background service and its
API token, and the live events the web app's animated team acts out."""
import hashlib
import io
import json
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, cli, profile, service, updates
from bubs_core import config as cfgmod
from bubs_core import upgrade as upg
from bubs_core.app import Bubs, doctor, doctor_text, make_provider
from bubs_core.events import EventBus
from bubs_core.memory import MemoryStore
from bubs_core.providers import ProviderError, Result, Usage, make
from bubs_core.providers.fallback import FallbackProvider
from bubs_core.providers.base import Request
from test_app_races import HAVE_WEB, Base, plan

if HAVE_WEB:
    from fastapi.testclient import TestClient

ONE = plan({"id": "a", "role": "researcher", "task": "find three facts"})


def failing(kind):
    def responder(req):
        raise ProviderError(f"main model: {kind}", kind)
    return responder


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-complete-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)


# ---------------------------------------------------------------- fallback models
class FallbackProviderTest(unittest.TestCase):
    def chain(self, main_kind, **kw):
        main = make("mock", responder=failing(main_kind))
        backup = make("mock", responder=lambda req: f"backup answered with {req.model}", model="backup-1")
        return FallbackProvider(main, [backup], **kw), main, backup

    def test_a_server_error_moves_to_the_backup_and_says_so(self):
        p, _, _ = self.chain("server")
        res = p.generate(Request([{"role": "user", "content": "hi"}], model="main-model"))
        self.assertEqual(res.text, "backup answered with backup-1")   # the backup's own model, not the main one's
        fb = res.provider_data["fallback"]
        self.assertEqual(fb["failed"][0]["kind"], "server")
        self.assertEqual(fb["answered_by"], "mock/backup-1")

    def test_a_refusal_moves_on_by_default_and_can_be_switched_off(self):
        p, _, _ = self.chain("refusal")
        self.assertTrue(p.generate(Request([{"role": "user", "content": "x"}])).text.startswith("backup"))
        p, _, _ = self.chain("refusal", on=("server", "timeout"))
        with self.assertRaises(ProviderError) as e:
            p.generate(Request([{"role": "user", "content": "x"}]))
        self.assertEqual(e.exception.kind, "refusal")

    def test_wrong_key_or_bad_request_never_moves_on(self):
        for kind in ("auth", "config", "bad_request"):
            p, _, backup = self.chain(kind, on=("auth", "config", "bad_request", "server"))
            with self.assertRaises(ProviderError):
                p.generate(Request([{"role": "user", "content": "x"}]))
            self.assertEqual(len(backup.calls), 0, kind)

    def test_every_model_failing_names_them_all(self):
        main = make("mock", responder=failing("server"))
        backup = make("mock", responder=failing("timeout"))
        with self.assertRaises(ProviderError) as e:
            FallbackProvider(main, [backup]).generate(Request([{"role": "user", "content": "x"}]))
        self.assertIn("every model failed", str(e.exception))
        self.assertEqual(e.exception.kind, "timeout")

    def test_a_failed_main_model_is_tried_last_while_it_cools_down(self):
        now = [100.0]
        calls = []
        main = make("mock", responder=lambda req: calls.append("main") or (_ for _ in ()).throw(ProviderError("down", "server")))
        backup = make("mock", responder=lambda req: calls.append("backup") or "ok", model="b")
        p = FallbackProvider(main, [backup], cooldown=60, clock=lambda: now[0])
        p.generate(Request([{"role": "user", "content": "1"}]))
        p.generate(Request([{"role": "user", "content": "2"}]))
        self.assertEqual(calls, ["main", "backup", "backup"])      # the second call went straight to the backup
        now[0] += 61
        p.generate(Request([{"role": "user", "content": "3"}]))
        self.assertEqual(calls[-2:], ["main", "backup"])          # after the cooldown the main one is tried again

    def test_streaming_moves_on_before_any_text(self):
        p, _, _ = self.chain("rate_limit")
        items = list(p.stream(Request([{"role": "user", "content": "x"}])))
        self.assertIsInstance(items[-1], Result)
        self.assertIn("fallback", items[-1].provider_data)
        self.assertEqual("".join(i for i in items if isinstance(i, str)), "backup answered with backup-1")

    def test_it_looks_like_the_main_provider(self):
        p, main, _ = self.chain("server")
        self.assertEqual((p.name, p.model, p.capabilities), (main.name, main.model, main.capabilities))
        self.assertEqual(p.plan_window(1000, 100), main.plan_window(1000, 100))
        self.assertNotIn("key=", repr(p).replace("key=none", ""))


class FallbackConfigTest(Home):
    def test_validate(self):
        ok = cfgmod.validate({"fallbacks": [{"provider": "ollama", "model": " llama4 "}], "fallback_on": ["server"]})
        self.assertEqual(ok["fallbacks"], [{"provider": "ollama", "model": "llama4"}])
        for bad in ({"fallbacks": [{"provider": "nope"}]}, {"fallbacks": "ollama"},
                    {"fallbacks": [{"provider": "ollama", "key": "x"}]}, {"fallbacks": [{"provider": "mock"}] * 4},
                    {"fallback_on": ["auth"]}):
            with self.assertRaises(BubsError, msg=bad):
                cfgmod.validate(bad)

    def test_make_provider_wraps_only_when_there_are_fallbacks(self):
        self.assertNotIsInstance(make_provider({"provider": "mock"}), FallbackProvider)
        p = make_provider({"provider": "mock", "fallbacks": [{"provider": "mock", "model": "m2"}]})
        self.assertIsInstance(p, FallbackProvider)
        self.assertEqual(p.fallbacks[0].model, "m2")

    def test_doctor_lists_fallbacks_and_a_missing_key(self):
        os.environ.pop("OPENAI_API_KEY", None)
        b = Bubs(cfg={**cfgmod.load(), "fallbacks": [{"provider": "openai", "model": "gpt-x"}]})
        try:
            with mock.patch("bubs_core.keys._keyring", return_value=None):
                text = doctor_text(doctor(b))
        finally:
            b.close()
        self.assertIn("Fallback: openai gpt-x (key: missing)", text)
        self.assertIn("can't step in", text)


class FallbackRunTest(Base):
    def test_a_run_finishes_on_the_backup_and_the_trace_and_events_say_so(self):
        backup = make("mock", responder=lambda req: "the backup's answer", model="backup-1")
        o = self.orch(failing("server"), task_retries=0)
        o.provider = FallbackProvider(self.provider, [backup])
        seen = []
        o.events.publish = (lambda orig: lambda run_id, kind, **d: seen.append((kind, d)) or orig(run_id, kind, **d))(o.events.publish)
        out = o.run(ONE)
        self.assertEqual(out["status"], "ok")
        trace = [json.loads(r["detail"]) for r in self.db.q("SELECT detail FROM trace WHERE event = 'fallback'")]
        self.assertEqual(trace[0]["answered_by"], "mock/backup-1")
        ev = [d for k, d in seen if k == "fallback"]
        self.assertEqual(ev[0]["failed"], ["mock (server)"])
        models = {r["model"] for r in self.db.q("SELECT model FROM usage")}
        self.assertIn("backup-1", models)                       # cost is counted for the model that answered

    def test_tool_calls_are_published_for_the_live_view(self):
        def responder(req):
            if any(m["role"] == "tool" for m in req.messages):
                return "done"
            return Result("", Usage(), tool_calls=[{"id": "1", "name": "touch", "arguments": {}}])
        o = self.orch(responder)
        seen = []
        o.events.publish = (lambda orig: lambda run_id, kind, **d: seen.append((kind, d)) or orig(run_id, kind, **d))(o.events.publish)
        o.run(ONE)
        self.assertIn(("tool", {"task": "a", "role": "researcher", "tool": "touch"}), seen)


# ---------------------------------------------------------------- profile
class ProfileTest(Base):
    def test_update_merge_clear(self):
        self.assertEqual(profile.get(self.store), {})
        profile.update(self.store, {"name": "Asha", "tone": "short and friendly"})
        self.assertEqual(profile.update(self.store, {"tone": "", "language": "Hindi"}), {"name": "Asha", "language": "Hindi"})
        profile.clear(self.store)
        self.assertEqual(profile.get(self.store), {})

    def test_refuses_unknown_fields_long_text_and_secrets(self):
        for bad in ({"shoe_size": "9"}, {"name": "x" * 401}, {"about": "my key is sk-ant-api03-" + "a" * 40}, {"name": 3}):
            with self.assertRaises(BubsError, msg=bad):
                profile.update(self.store, bad)

    def test_every_role_and_the_final_answer_get_it(self):
        profile.update(self.store, {"name": "Asha", "language": "Hindi"})
        o = self.orch(lambda req: "ok", synthesize=True)
        o.run(plan({"id": "a", "role": "researcher", "task": "x"}, {"id": "b", "role": "marketer", "task": "y"}))
        sent = [r.full_system() + r.messages[-1]["content"] for r in self.provider.calls]
        self.assertGreaterEqual(len(sent), 3)                # two roles and the Captain's final answer
        for s in sent:
            self.assertIn("language: Hindi", s)
            self.assertIn("name: Asha", s)

    def test_no_profile_no_section(self):
        o = self.orch(lambda req: "ok")
        o.run(ONE)
        self.assertNotIn("User profile", self.provider.calls[0].full_system())


# ---------------------------------------------------------------- updates
class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class UpdatesTest(Home):
    def setUp(self):
        super().setUp()
        self.env = mock.patch.dict(os.environ, {"BUBS_NO_UPDATE_CHECK": ""})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        super().tearDown()

    @staticmethod
    def releases(*versions, extra=()):
        """GitHub's releases list: one published release per version, each with its zip and checksum."""
        return [{"tag_name": f"v{v}", "draft": False, "prerelease": "b" in v,
                 "assets": [{"name": f"bubs-app-{v}.zip"}, {"name": f"bubs-app-{v}.zip.sha256"}]}
                for v in versions] + list(extra)

    def opener(self, version, log, releases=None):
        def open_(req, timeout=None):
            log.append(req.full_url)
            return FakeResponse(json.dumps(self.releases(version) if releases is None else releases).encode())
        return open_

    def test_version_order(self):
        order = ["2.0.0a9", "2.0.0a10", "2.0.0b1", "2.0.0b2", "2.0.0rc1", "2.0.0", "2.0.1", "2.1.0"]
        self.assertEqual(sorted(order, key=updates.parse), order)
        self.assertIsNone(updates.parse("2.0"))
        self.assertFalse(updates.newer("garbage", "2.0.0"))

    def test_checks_once_a_day_and_reports_a_newer_version(self):
        log, now = [], [1000.0]
        s = updates.status({}, opener=self.opener("99.0.0", log), clock=lambda: now[0])
        self.assertTrue(s["update_available"])
        self.assertEqual(s["download"], "https://github.com/rachitjha20/bubs/releases/download/v99.0.0/bubs-app-99.0.0.zip")
        self.assertIn("api.github.com/repos/rachitjha20/bubs/releases", log[0])
        self.assertNotIn("/main/", log[0])
        updates.status({}, opener=self.opener("99.0.0", log), clock=lambda: now[0] + 3600)
        self.assertEqual(len(log), 1)                         # an hour later: the saved answer
        updates.status({}, opener=self.opener("99.0.0", log), clock=lambda: now[0] + 90000)
        self.assertEqual(len(log), 2)                         # a day later: asks again
        self.assertIn("99.0.0", updates.notice({}, opener=self.opener("99.0.0", log)))

    def test_off_means_no_request(self):
        log = []
        updates.status({"update_check": False}, opener=self.opener("99.0.0", log))
        with mock.patch.dict(os.environ, {"BUBS_NO_UPDATE_CHECK": "1"}):
            updates.status({}, opener=self.opener("99.0.0", log))
        self.assertEqual(log, [])

    def test_offline_is_silent(self):
        def boom(req, timeout=None):
            raise OSError("offline")
        s = updates.status({}, opener=boom)
        self.assertFalse(s["update_available"])
        self.assertIsNone(updates.notice({}, opener=boom))

    def test_picks_the_newest_release_that_ships_the_app(self):
        rel = self.releases("2.0.0b5", "2.0.0b10", "2.0.0b9", extra=[
            {"tag_name": "v99.0.0", "draft": True, "assets": [{"name": "bubs-app-99.0.0.zip"}, {"name": "bubs-app-99.0.0.zip.sha256"}]},
            {"tag_name": "v50.0.0", "draft": False, "assets": [{"name": "bubs-app-50.0.0.zip"}]},          # no checksum
            {"tag_name": "desktop-1", "draft": False, "assets": [{"name": "Bubs_9.0.0_amd64.deb"}]},
            "junk", {"tag_name": 5}])
        self.assertEqual(updates.pick_release(rel), {"version": "2.0.0b10", "tag": "v2.0.0b10"})
        self.assertEqual(updates.pick_release(rel, "2.0.0b5"), {"version": "2.0.0b5", "tag": "v2.0.0b5"})
        self.assertIsNone(updates.pick_release(rel, "50.0.0"))
        self.assertIsNone(updates.pick_release({"message": "API rate limit exceeded"}))

    def test_an_old_cache_of_mains_version_is_not_offered(self):
        os.makedirs(os.environ["BUBS_HOME"], exist_ok=True)
        with open(os.path.join(os.environ["BUBS_HOME"], "update-check.json"), "w") as f:
            json.dump({"latest": "99.0.0", "checked_at": 10 ** 12}, f)       # written by 2.0.0b10 or older
        s = updates.status({}, opener=self.opener("1.0.0", []), clock=lambda: 10 ** 12)
        self.assertFalse(s["update_available"])

    def test_same_or_older_is_not_an_update(self):
        self.assertFalse(updates.status({}, opener=self.opener(updates.__version__, []))["update_available"])
        self.assertFalse(updates.status({}, force=True, opener=self.opener("1.0.0", []))["update_available"])


class UpgradeTest(Home):
    def make_zip(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("bubs-app/pyproject.toml", "[project]\nname='bubs-app'\n")
        return buf.getvalue()

    def opener(self, files):
        def open_(req, timeout=None):
            return FakeResponse(files[req.full_url.rsplit("/", 1)[1]])
        return open_

    def test_checks_the_download_then_installs_it_with_the_installer_extras(self):
        data = self.make_zip()
        files = {"bubs-app-9.9.9.zip": data, "bubs-app-9.9.9.zip.sha256":
                 f"{hashlib.sha256(data).hexdigest()}  bubs-app-9.9.9.zip\n".encode()}
        ran = []
        pip = lambda cmd, **kw: ran.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", "")  # noqa: E731
        with mock.patch.object(upg, "extras", return_value="web,keyring"):
            lines = upg.run("9.9.9", opener=self.opener(files), pip=pip, backup_db=False, tag="v9.9.9")
        self.assertTrue(ran[0][-1].endswith("bubs-app-9.9.9.zip[web,keyring]"))
        self.assertEqual(ran[0][1:5], ["-m", "pip", "install", "--upgrade"])
        self.assertIn("Installed Bubs app 9.9.9", lines[-1])

    def test_a_bad_checksum_installs_nothing(self):
        files = {"bubs-app-9.9.9.zip": self.make_zip(), "bubs-app-9.9.9.zip.sha256": b"0" * 64 + b"\n"}
        ran = []
        with self.assertRaises(BubsError) as e:
            upg.run("9.9.9", opener=self.opener(files), pip=lambda cmd, **kw: ran.append(cmd), backup_db=False,
                    tag="v9.9.9")
        self.assertIn("checksum", str(e.exception))
        self.assertEqual(ran, [])

    def test_backs_up_the_database_first(self):
        MemoryStore().db.close()                        # makes BUBS_HOME/bubs.db
        data = self.make_zip()
        files = {"bubs-app-9.9.9.zip": data, "bubs-app-9.9.9.zip.sha256": hashlib.sha256(data).hexdigest().encode()}
        lines = upg.run("9.9.9", opener=self.opener(files), tag="v9.9.9",
                        pip=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""))
        self.assertTrue(lines[0].startswith("Backed up the database to "))
        self.assertTrue(os.listdir(os.path.join(os.environ["BUBS_HOME"], "backups")))

    def test_downloads_come_from_the_release_and_unreleased_versions_install_nothing(self):
        data = self.make_zip()
        urls = []

        def open_(req, timeout=None):
            urls.append(req.full_url)
            if "api.github.com" in req.full_url:
                return FakeResponse(json.dumps(UpdatesTest.releases("9.9.9")).encode())
            name = req.full_url.rsplit("/", 1)[1]
            return FakeResponse(data if name.endswith(".zip") else hashlib.sha256(data).hexdigest().encode())
        upg.run("9.9.9", opener=open_, pip=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""),
                backup_db=False)
        self.assertEqual(urls[1], "https://github.com/rachitjha20/bubs/releases/download/v9.9.9/bubs-app-9.9.9.zip")
        self.assertFalse(any("/main/" in u for u in urls))
        ran = []
        with self.assertRaises(BubsError) as e:
            upg.run("9.9.10", opener=open_, pip=lambda cmd, **kw: ran.append(cmd), backup_db=False)
        self.assertIn("isn't a published release", str(e.exception))
        self.assertEqual(ran, [])

    def test_cli_upgrade_without_the_installer_prints_the_steps(self):
        out = []
        with mock.patch.object(updates, "latest_release", return_value={"version": "99.0.0", "tag": "v99.0.0"}), \
                mock.patch.dict(os.environ, {"BUBS_NO_UPDATE_CHECK": ""}):
            self.assertEqual(cli.main(["upgrade"], ask=lambda q: "y", say=out.append), 0)
        text = "\n".join(out)
        self.assertIn("99.0.0", text)
        self.assertIn("wasn't installed by the Bubs installer", text)


# ---------------------------------------------------------------- service and token
class ServiceTest(Home):
    def test_api_token_persists_is_private_and_rotates(self):
        t1 = service.api_token()
        self.assertEqual(service.api_token(), t1)
        self.assertGreaterEqual(len(t1), 32)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(os.stat(service.token_path()).st_mode), 0o600)
        self.assertNotEqual(service.api_token(rotate=True), t1)

    def test_unit_and_plist_start_serve_in_service_mode(self):
        unit = service.unit_text(port=8800)
        self.assertIn("-m bubs_core serve --service --port 8800", unit)
        self.assertIn(f"Environment=BUBS_HOME={os.environ['BUBS_HOME']}", unit)
        self.assertIn("Restart=on-failure", unit)
        pl = plistlib.loads(service.plist_text().encode())
        self.assertEqual(pl["Label"], service.LABEL)
        self.assertEqual(pl["ProgramArguments"][1:5], ["-m", "bubs_core", "serve", "--service"])
        self.assertTrue(pl["RunAtLoad"])

    def test_install_on_linux_writes_the_unit_and_enables_it(self):
        ran = []
        fake_home = os.path.join(self.tmp, "user")
        with mock.patch.object(service, "platform", return_value="linux"), \
                mock.patch("shutil.which", return_value="/bin/systemctl"), \
                mock.patch("os.path.expanduser", return_value=fake_home):
            lines = service.install(run=lambda cmd, check=True: ran.append(cmd))
        unit = os.path.join(fake_home, ".config", "systemd", "user", service.UNIT)
        self.assertTrue(os.path.exists(unit))
        self.assertIn(["systemctl", "--user", "enable", "--now", service.UNIT], ran)
        self.assertIn("linger", lines[-1])

    def test_install_on_windows_uses_task_scheduler(self):
        ran = []
        with mock.patch.object(service, "platform", return_value="windows"):
            service.install(run=lambda cmd, check=True: ran.append(cmd))
        self.assertEqual(ran[0][:6], ["schtasks", "/Create", "/F", "/SC", "ONLOGON", "/RL"])
        self.assertIn("bubs_core serve --service", ran[0][-1])

    def test_env_file_reads_only_key_variables_and_never_overrides(self):
        p = os.path.join(self.tmp, "service.env")
        with open(p, "w") as f:
            f.write("# keys\nANTHROPIC_API_KEY=sk-test\nexport OPENAI_API_KEY='o-test'\nPATH=/evil\nGEMINI_API_KEY=g\n")
        os.chmod(p, 0o600)
        env = {"GEMINI_API_KEY": "already"}
        self.assertEqual(sorted(service.load_env_file(p, env)), ["ANTHROPIC_API_KEY", "OPENAI_API_KEY"])
        self.assertEqual(env, {"GEMINI_API_KEY": "already", "ANTHROPIC_API_KEY": "sk-test", "OPENAI_API_KEY": "o-test"})

    @unittest.skipIf(os.name == "nt", "file modes are POSIX")
    def test_env_file_readable_by_others_is_refused(self):
        p = os.path.join(self.tmp, "service.env")
        with open(p, "w") as f:
            f.write("ANTHROPIC_API_KEY=sk-test\n")
        os.chmod(p, 0o644)
        with self.assertRaises(BubsError) as e:
            service.load_env_file(p, {})
        self.assertIn("chmod 600", str(e.exception))


class CliProfileTokenTest(Home):
    def run_cli(self, *argv):
        out = []
        code = cli.main(list(argv), ask=lambda q: "", say=out.append)
        return code, "\n".join(out)

    def test_profile_commands(self):
        self.assertIn("No profile yet", self.run_cli("profile")[1])
        code, out = self.run_cli("profile", "set", "--name", "Asha", "--format", "bullets first")
        self.assertEqual(code, 0)
        self.assertIn("Asha", out)
        self.assertEqual(self.run_cli("profile", "set")[0], 1)
        self.run_cli("profile", "clear")
        self.assertIn("No profile yet", self.run_cli("profile")[1])

    def test_token_command(self):
        code, out = self.run_cli("token")
        self.assertEqual(out.strip(), service.api_token())


@unittest.skipUnless(HAVE_WEB, "needs FastAPI's test client")
class WebCompleteTest(Home):
    def setUp(self):
        super().setUp()
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def tearDown(self):
        self.app.state.bubs.close()
        super().tearDown()

    def test_health_needs_no_token_and_holds_nothing_private(self):
        r = self.c.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.json()), {"ok", "version", "running"})

    def test_openapi_needs_the_token(self):
        self.assertEqual(self.c.get("/api/openapi.json").status_code, 401)
        doc = self.c.get("/api/openapi.json", headers=self.h).json()
        self.assertIn("/api/runs", doc["paths"])

    def test_profile_and_version(self):
        r = self.c.put("/api/profile", headers=self.h, json={"name": "Asha"})
        self.assertEqual(r.json()["profile"], {"name": "Asha"})
        self.assertEqual(self.c.put("/api/profile", headers=self.h, json={"pin": "1"}).status_code, 400)
        v = self.c.get("/api/version", headers=self.h).json()
        self.assertEqual(v["current"], updates.__version__)

    def test_fallbacks_through_settings(self):
        r = self.c.put("/api/settings", headers=self.h, json={"fallbacks": [{"provider": "mock", "model": "m2"}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsInstance(self.app.state.bubs.provider, FallbackProvider)

    def test_the_page_has_the_team_stage(self):
        html = self.c.get("/").text
        for name in ("function stageEvent", "function botSVG", 'id="stageHost"', "prefers-reduced-motion"):
            self.assertIn(name, html)


@unittest.skipUnless(os.environ.get("BUBS_TEST_INSTALLER") == "1" and os.name != "nt" and app_helpers.IN_REPO,
                     "set BUBS_TEST_INSTALLER=1 to install from a freshly built zip (uses pip and the network)")
class InstallerTest(Home):
    def test_install_sh_from_a_local_zip(self):
        sys.path.insert(0, os.path.join(app_helpers.REPO, "tools"))
        import make_bubs_app
        out = os.path.join(self.tmp, "dist")
        z = make_bubs_app.build(out)
        with open(z, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        with open(z + ".sha256", "w") as f:
            f.write(f"{digest}  {os.path.basename(z)}\n")
        env = {**os.environ, "BUBS_APP_DIR": os.path.join(self.tmp, "app"), "BUBS_BIN_DIR": os.path.join(self.tmp, "bin")}
        script = os.path.join(app_helpers.APP, "install", "install.sh")
        p = subprocess.run(["sh", script, "--from", z, "--no-web"], env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        exe = os.path.join(self.tmp, "bin", "bubs-app")
        self.assertEqual(subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip(), updates.__version__)
        with open(os.path.join(self.tmp, "app", "installer.json")) as f:
            self.assertEqual(json.load(f)["by"], "install.sh")
        with open(z + ".sha256", "w") as f:
            f.write("0" * 64 + "\n")
        p = subprocess.run(["sh", script, "--from", z, "--no-web"], env=env, capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("doesn't match its checksum", p.stderr)


class InstallerScriptTest(unittest.TestCase):
    """Cheap checks that run everywhere: the scripts exist, parse, and check checksums before installing."""

    def read(self, name):
        with open(os.path.join(app_helpers.APP, "install", name), encoding="utf-8") as f:
            return f.read()

    @unittest.skipIf(shutil.which("sh") is None, "no POSIX shell")
    def test_install_sh_parses(self):
        p = subprocess.run(["sh", "-n", os.path.join(app_helpers.APP, "install", "install.sh")], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    @unittest.skipIf(shutil.which("sh") is None or os.name == "nt", "no POSIX shell")
    def test_install_sh_picks_a_published_release_not_main(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "bin")
            os.makedirs(fake)
            with open(os.path.join(d, "releases.json"), "w") as f:
                json.dump([
                    {"tag_name": "v9.0.0b2", "draft": True,
                     "assets": [{"name": "bubs-app-9.0.0b2.zip"}, {"name": "bubs-app-9.0.0b2.zip.sha256"}]},
                    {"tag_name": "v9.0.0b1",
                     "assets": [{"name": "bubs-app-9.0.0b1.zip"}, {"name": "bubs-app-9.0.0b1.zip.sha256"}]},
                    {"tag_name": "v9.0.0", "assets": [{"name": "bubs-app-9.0.0.zip"}]},
                    {"tag_name": "v8.1.0",
                     "assets": [{"name": "bubs-app-8.1.0.zip"}, {"name": "bubs-app-8.1.0.zip.sha256"}]},
                ], f)
            # A stand-in curl: logs every address, serves the release list, and fails every download.
            with open(os.path.join(fake, "curl"), "w") as f:
                f.write('#!/bin/sh\nfor a; do out="$url"; url="$a"; done\necho "$url" >> "%s/urls"\n'
                        'case "$url" in *api.github.com*) cp "%s/releases.json" "$out" ;; *) exit 22 ;; esac\n' % (d, d))
            os.chmod(os.path.join(fake, "curl"), 0o755)
            env = dict(os.environ, PATH=fake + os.pathsep + os.environ["PATH"], HOME=d, BUBS_APP_DIR=os.path.join(d, "app"))
            script = os.path.join(app_helpers.APP, "install", "install.sh")

            p = subprocess.run(["sh", script], capture_output=True, text=True, env=env)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("couldn't download bubs-app-9.0.0b1.zip", p.stderr)
            with open(os.path.join(d, "urls")) as f:
                urls = f.read().split()
            self.assertIn("https://github.com/rachitjha20/bubs/releases/download/v9.0.0b1/bubs-app-9.0.0b1.zip", urls)
            self.assertFalse([u for u in urls if "/main/" in u], urls)

            p = subprocess.run(["sh", script, "--version", "7.7.7"], capture_output=True, text=True, env=env)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("7.7.7 isn't a published release", p.stderr)
            self.assertFalse(os.path.exists(os.path.join(d, "app")))

    def test_ps1_follows_releases_too(self):
        text = self.read("install.ps1")
        self.assertIn("api.github.com/repos/$Repo/releases", text)
        self.assertIn("$ReleaseDl/$($best.Tag)/bubs-app-$Version.zip", text)
        self.assertLess(text.index("if ($Main)"), text.index("$Dist/bubs-app-$Version.zip"))

    def test_both_check_the_checksum_before_pip(self):
        for name, check in (("install.sh", '[ "$WANT" = "$GOT" ]'), ("install.ps1", "$Want -ne $Got")):
            text = self.read(name)
            self.assertLess(text.index(check), text.index("pip install"), name)
            self.assertIn("installer.json", text)
