"""PostgreSQL and Redis for the apps Bubs builds (2.0.0b46).

Aditya chose (30 Dec 2026) "In the apps Bubs builds": SQLite stays the default; a person can choose PostgreSQL,
and Redis as a cache, for an app, and Bubs sets them up and tests with them. Bubs' own storage stays SQLite.

Covered here:
1. the technology question carries the data choice; a request naming PostgreSQL or Redis is the answer; a
   project keeps it; every role is told the DATA / CACHE rule; bad ids are refused;
2. Bubs checks the code really uses what was chosen;
3. which servers an app needs is read from its own files, and the computer's own DATABASE_URL / REDIS_URL
   never reach built code;
4. honesty when a server is missing: no PostgreSQL means "not tested" (never "started" or "failed"), and no
   Redis means the app runs without it, said plainly. Nothing is installed or downloaded;
5. with PostgreSQL and Redis installed (skipped otherwise, and as root, which PostgreSQL refuses), a real
   temporary server starts on 127.0.0.1, the app gets it, and everything is deleted at the end.
"""
import glob
import json
import os
import shutil
import socket
import stat
import sys
import tempfile
import unittest
from unittest import mock

from bubs_core import BubsError, browsertest, runcheck, services, tech


def tree(root, files):
    for rel, body in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(json.dumps(body) if isinstance(body, dict) else body)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-data-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(services.release)


class TheQuestion(Tmp):
    def test_the_card_asks_where_the_data_goes_with_sqlite_recommended(self):
        kind, q = tech.resolve("a cafe ordering system with admin login")
        self.assertEqual(kind, "ask")
        d = q["data"]
        self.assertEqual([x["id"] for x in d["databases"]], ["sqlite", "postgres"])
        self.assertTrue(d["databases"][0]["recommended"])
        self.assertEqual([x["id"] for x in d["caches"] if x["recommended"]], ["none"])
        self.assertIn("test_note", d["databases"][1])          # says whether Bubs can test it here
        self.assertIn("static", d["no_data_for"])

    def test_a_request_naming_postgres_is_preselected_and_no_longer_a_technology_of_its_own(self):
        self.assertIsNone(tech.named_in("a booking site with PostgreSQL"))
        kind, q = tech.resolve("a booking site with PostgreSQL and Redis")
        self.assertEqual(kind, "ask")                       # still asks the stack
        self.assertEqual([x["id"] for x in q["data"]["databases"] if x["recommended"]], ["postgres"])
        self.assertEqual([x["id"] for x in q["data"]["caches"] if x["recommended"]], ["redis"])

    def test_a_request_naming_both_stack_and_data_needs_no_question(self):
        kind, t, _ = tech.resolve("build it in Django with Postgres and a Redis cache")
        self.assertEqual(kind, "use")
        self.assertEqual((t["id"], t["db"], t["cache"]), ("django", "postgres", "redis"))
        self.assertEqual(t["parts"], ["Python", "Django", "PostgreSQL", "Redis"])
        self.assertNotIn("SQLite", t["label"])

    def test_the_answer_swaps_the_database_part(self):
        t = tech.from_choice({"choice": "node-sqlite", "db": "postgres", "cache": "redis"})
        self.assertEqual(t["parts"], ["Node.js", "Express", "PostgreSQL", "Redis"])
        t = tech.from_choice({"choice": "laravel", "db": "postgres"})
        self.assertIn("PostgreSQL", t["parts"])
        self.assertNotIn("MySQL", t["parts"])
        t = tech.from_choice({"choice": "node-sqlite", "db": "sqlite"})
        self.assertEqual(t["label"], "Node.js + Express + SQLite")
        # no server, no data choice
        self.assertNotIn("db", tech.from_choice({"choice": "static", "db": "postgres"}))

    def test_bad_ids_are_refused(self):
        with self.assertRaises(BubsError):
            tech.from_choice({"choice": "django", "db": "mongodb"})
        with self.assertRaises(BubsError):
            tech.from_choice({"choice": "django", "cache": "memcached"})

    def test_you_choose_keeps_the_data_choice_for_the_captain(self):
        t = tech.from_choice({"choice": "auto", "db": "postgres"})
        self.assertEqual(t["db"], "postgres")
        self.assertIn("PostgreSQL", tech.captain_rule(t))
        picked = tech.with_data(tech.from_plan({"tech": {"label": "Node.js + Express + SQLite"}}), "postgres")
        self.assertIn("PostgreSQL", picked["parts"])

    def test_the_project_keeps_it(self):
        from bubs_core.projects import _tech
        saved = json.loads(_tech({"choice": "fastapi", "db": "postgres", "cache": "redis", "style": "material"}))
        self.assertEqual((saved["db"], saved["cache"], saved["style"]), ("postgres", "redis", "material"))
        back = tech.check_saved(saved)
        self.assertEqual(back["parts"], ["Python", "FastAPI", "PostgreSQL", "Redis"])
        kind, t, _ = tech.resolve("add a menu page", project=back)
        self.assertEqual((t["db"], t["cache"]), ("postgres", "redis"))
        # a typed technology keeps its words
        other = tech.check_saved(json.loads(_tech({"choice": "other", "text": "SvelteKit", "db": "postgres"})))
        self.assertEqual(other["label"], "SvelteKit + PostgreSQL")
        self.assertEqual(tech.check_saved(other)["label"], "SvelteKit + PostgreSQL")   # not added twice

    def test_every_role_is_told_how_to_use_them(self):
        b = tech.brief(tech.from_choice({"choice": "node-sqlite", "db": "postgres", "cache": "redis"}))
        self.assertIn("DATABASE_URL", b)
        self.assertIn("Don't fall back to SQLite", b)
        self.assertIn("REDIS_URL", b)
        self.assertIn("must still start and work fully without it", b)
        self.assertNotIn("DATA (", tech.brief(tech.from_choice({"choice": "node-sqlite"})))


class TheCodeCheck(Tmp):
    def test_postgres_chosen_but_sqlite_built_is_caught(self):
        t = tech.from_choice({"choice": "node-sqlite", "db": "postgres"})
        tree(self.tmp, {"package.json": {"dependencies": {"express": "4", "better-sqlite3": "9"}}})
        c = tech.check(t, self.tmp)
        self.assertFalse(c["ok"])
        self.assertIn("PostgreSQL was chosen", c["detail"])
        tree(self.tmp, {"package.json": {"dependencies": {"express": "4", "pg": "8"}}})
        self.assertTrue(tech.check(t, self.tmp)["ok"])

    def test_redis_chosen_but_missing_is_caught(self):
        t = tech.from_choice({"choice": "fastapi", "cache": "redis"})
        tree(self.tmp, {"requirements.txt": "fastapi\nuvicorn\n"})
        c = tech.check(t, self.tmp)
        self.assertFalse(c["ok"])
        self.assertIn("Redis was chosen", c["detail"])
        tree(self.tmp, {"requirements.txt": "fastapi\nredis>=5\n"})
        self.assertTrue(tech.check(t, self.tmp)["ok"])


class WhatTheAppNeeds(Tmp):
    def test_read_from_its_own_files(self):
        tree(self.tmp, {"package.json": {"dependencies": {"ioredis": "5", "express": "4"}}})
        self.assertEqual(services.needs(self.tmp), {services.REDIS})
        tree(self.tmp, {"prisma/schema.prisma": 'datasource db {\n  provider = "postgresql"\n}',
                        "package.json": {"dependencies": {"@prisma/client": "5"}}})
        self.assertEqual(services.needs(self.tmp), {services.POSTGRES})
        py = os.path.join(self.tmp, "py")
        tree(py, {"requirements.txt": "Django>=5\npsycopg[binary]>=3\ndjango-redis\n"})
        self.assertEqual(services.needs(py), {services.POSTGRES, services.REDIS})
        env = os.path.join(self.tmp, "env")
        tree(env, {".env.example": "DATABASE_URL=postgresql://user@localhost/app\n"})
        self.assertEqual(services.needs(env), {services.POSTGRES})
        plain = os.path.join(self.tmp, "plain")
        tree(plain, {"package.json": {"dependencies": {"express": "4", "better-sqlite3": "9"}}})
        self.assertEqual(services.needs(plain), set())

    def test_the_computers_own_database_never_reaches_built_code(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://me@prod/real", "REDIS_URL": "redis://prod",
                                          "PGHOST": "prod", "PGPASSWORD": "x"}):
            env = runcheck.safe_env()
        for k in ("DATABASE_URL", "REDIS_URL", "PGHOST", "PGPASSWORD"):
            self.assertNotIn(k, env)


# socketserver.TCPServer, not http.server.HTTPServer: its server_bind() calls socket.getfqdn(), which stalls on
# the macOS CI runner (the 2.0.0b39 lesson).
SERVE = """import http.server, os, socketserver, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = ("db=" + os.environ.get("DATABASE_URL", "none") + " cache=" + os.environ.get("REDIS_URL", "none")).encode()
        self.send_response(200); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
socketserver.TCPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""
NPM = """#!/bin/sh
case "$1" in
  install) exit 0;;
  run) echo "db=${DATABASE_URL:-none}"; exit 0;;
  start) exec {py} {serve} $PORT;;
esac
exit 2
"""


def nothing_installed():
    """This computer has no PostgreSQL, no Redis and no Docker images, as far as Bubs can see."""
    return mock.patch.multiple(services, _which=lambda name, kind: None, _docker_image=lambda name: (None, None))


@unittest.skipIf(os.name == "nt", "the fake npm is a shell script")
class FakeNpm(Tmp):
    def setUp(self):
        super().setUp()
        self.npm = os.path.join(self.tmp, "npm")
        serve = os.path.join(self.tmp, "serve.py")
        tree(self.tmp, {"serve.py": SERVE})
        with open(self.npm, "w") as f:
            f.write(NPM.replace("{py}", sys.executable).replace("{serve}", serve))
        os.chmod(self.npm, os.stat(self.npm).st_mode | stat.S_IEXEC)
        self.ws = os.path.join(self.tmp, "ws")

    def runner(self, deps):
        tree(self.ws, {"package.json": {"scripts": {"start": "node server.js", "test": "node test.js"},
                                        "dependencies": deps}})
        r = runcheck.Runner(self.ws, npm=self.npm)
        self.addCleanup(r.stop)
        return r


class WhenAServerIsMissing(FakeNpm):
    def test_no_postgres_means_not_tested_never_started_or_failed(self):
        r = self.runner({"pg": "8"})
        with nothing_installed():
            st = r.start()
            self.assertIsNone(st["started"])
            self.assertEqual(st["missing"], ["PostgreSQL"])
            self.assertIn("Not tested", st["detail"])
            self.assertIn("doesn't install one without asking", st["detail"])
            out = r.run_script("test")
            self.assertFalse(out["ran"])
            self.assertIn("Not tested", out["detail"])
            self.assertTrue(r.run_script("install")["ok"])      # installing packages needs no database
            chk = runcheck.start_check(self.ws, npm=self.npm)
            self.assertEqual((chk["ran"], chk["started"]), (False, None))
        self.assertIsNone(r.proc)

    def test_the_browser_test_reports_not_run_without_finding_a_fault(self):
        self.runner({"pg": "8"})
        with nothing_installed(), mock.patch.object(browsertest, "folder", return_value=os.path.join(self.tmp, "bt")):
            rep = browsertest.test_workspace(self.ws, "run1", npm=self.npm)
        self.assertFalse(rep["ran"])
        self.assertEqual(rep["problems"], [])
        self.assertIn("Not tested", browsertest.summary(rep))

    def test_no_redis_means_the_app_runs_without_it_and_says_so(self):
        r = self.runner({"redis": "4"})
        with nothing_installed():
            st = r.start()
            self.assertTrue(st["started"])
            self.assertEqual(r.open_page("/")["body"], "db=none cache=none")
            self.assertTrue(any("WITHOUT Redis" in n and "not tried" in n for n in st["services"]))

    def test_an_app_that_needs_neither_is_untouched(self):
        r = self.runner({"express": "4"})
        with mock.patch.object(services.Server, "start", side_effect=AssertionError("no server needed")):
            st = r.start()
        self.assertTrue(st["started"])
        self.assertNotIn("services", st)

    def test_nothing_is_downloaded(self):
        calls = []
        with mock.patch.object(services, "_run", side_effect=lambda cmd, **kw: (calls.append(cmd), (0, ""))[1]), \
                mock.patch.object(services.shutil, "which", side_effect=lambda n: "/usr/bin/docker" if n == "docker" else None), \
                mock.patch.object(services, "_search_dirs", return_value=[]):
            services.Server(services.POSTGRES).start()
        self.assertTrue(calls)
        self.assertFalse([c for c in calls if "pull" in c])
        self.assertFalse([c for c in calls if "run" in c and "--pull=never" not in c])


def _real():
    return (services._which("initdb", services.POSTGRES) and services._which("redis-server", services.REDIS)
            and not services.is_root() and os.name != "nt")


@unittest.skipUnless(_real(), "needs PostgreSQL and Redis installed, and a user that isn't root")
class RealServers(FakeNpm):
    def test_a_temporary_postgres_and_redis_start_and_are_deleted(self):
        r = self.runner({"pg": "8", "redis": "4"})
        st = r.start()
        self.assertTrue(st["started"])
        body = r.open_page("/")["body"]
        self.assertRegex(body, r"^db=postgresql://bubs@127\.0\.0\.1:\d+/app cache=redis://127\.0\.0\.1:\d+/0$")
        port = int(body.split("127.0.0.1:")[1].split("/")[0])
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            pass                                            # PostgreSQL is listening
        self.assertTrue(glob.glob(os.path.join(tempfile.gettempdir(), "bubs-pg-*")))
        r.stop()
        services.release(self.ws)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        self.assertFalse(glob.glob(os.path.join(tempfile.gettempdir(), "bubs-pg-*")))
        self.assertFalse(glob.glob(os.path.join(tempfile.gettempdir(), "bubs-redis-*")))


if __name__ == "__main__":
    unittest.main()
