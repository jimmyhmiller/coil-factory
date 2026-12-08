import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from paper_factory import probe_tasks
from paper_factory.common import atomic_json, free_pause
from paper_factory.models import CHECK_RESEARCH, Registry, parse_catalogue, research_errors

REPO = Path(__file__).resolve().parents[2]


class FakeAPI:
    """Native transport double."""
    def __init__(self, home):
        self.home = home
        self.runs = {}
        self.creates = 0
        self.posts = []

    def reconcile(self, tag):
        for run_id, run in self.runs.items():
            if run["tag"] == tag:
                return run_id

    def request(self, method, path, body=None):
        if path == "/v1/site":
            return {"name": "test"}
        if path == "/v1/runs":
            self.creates += 1
            run_id = "papers-" + str(self.creates)
            self.posts.append(body)
            run = {"id": run_id, "status": "running", "alive": True,
                   "tag": body["brief"].splitlines()[0], "current": "probe",
                   "stations": [{"name": "probe", "status": "running"}]}
            self.runs[run_id] = run
            (self.home / "runs" / run_id / "workspace").mkdir(parents=True, exist_ok=True)
            return run
        run = self.runs[path.split("/")[3]]
        if path.endswith("/cancel"):
            run.update(status="cancelled", alive=False)
        return run


def entry(name, cost=0, context=1_000_000, tools=True):
    return {"name": name, "release_date": "2026-09-01", "cost": {"input": cost, "output": cost},
            "limit": {"context": context}, "capabilities": {"toolcall": tools}}


class FakeOpenCode:
    def __init__(self):
        self.models = {}

    def catalogue(self):
        return self.models


class ModelsAPI(FakeAPI):
    def request(self, method, path, body=None):
        run = super().request(method, path, body)
        if path == "/v1/runs":
            run["body"] = body
        return run


SETTINGS = {"port": 7798, "opencode": "/usr/bin/false", "research_model": "gpt-5.5",
            "probe_recipe": str(REPO / "factories/model-probe.md"),
            "research_recipe": str(REPO / "factories/model-research.md"),
            "min_context": 128000, "max_turn_seconds": 30, "max_probe_seconds": 900, "probe_idle_seconds": 180,
            "max_research_seconds": 1800, "research_idle_seconds": 900, "min_probe_score": 5,
            "probe_every_seconds": 86400, "discover_every_seconds": 3600, "research_retry_seconds": 86400,
            "incident_seconds": 259200, "ranking_max_age_seconds": 7200}


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.config = {"state_dir": str(self.root / "state"), "output_dir": str(self.root / "out"),
                       "flow_state": str(self.root / "flow/state.json"),
                       "models": {**SETTINGS, "site_home": str(self.root / "models-site"), "opencode_home": str(self.root / "oc"),
                                  "denied": {"opencode/denied-one": "out by decision"}}}
        self.api = ModelsAPI(Path(self.config["models"]["site_home"]))
        self.opencode = FakeOpenCode()
        self.opencode.models = {"opencode/smart": entry("Smart"), "opencode/quick": entry("Quick"),
                                "opencode/denied-one": entry("Denied"), "opencode/paid": entry("Paid", cost=1),
                                "opencode/tiny": entry("Tiny", context=32000), "opencode/notools": entry("No tools", tools=False)}
        self.time = dt.datetime(2026, 10, 9, 12, 0, tzinfo=dt.timezone.utc)
        self.seeds = iter(range(100, 200))

    def tearDown(self):
        self.temp.cleanup()

    def registry(self, now=None):
        return Registry(self.config, api=self.api, now=now or self.time, opencode=self.opencode, seed=lambda: next(self.seeds))

    def tick(self, seconds=0):
        registry = self.registry(self.time + dt.timedelta(seconds=seconds))
        registry.tick()
        return registry

    def test_lost_worker_retries_without_penalizing_the_model(self):
        first = self.tick()
        active = first.state["active"]
        model = active["model"]
        self.assertEqual(self.api.posts[-1]["recovery"], "controller")
        self.api.runs[active["run_id"]].update(status="lost", alive=False)
        after = self.tick(1)
        self.assertEqual(after.state["active"]["status"], "retrying")
        self.assertNotIn("probe", after.record(model))
        self.tick(30)
        self.assertEqual(self.api.creates, 1)
        retried = self.tick(62)
        self.assertEqual(self.api.creates, 2)
        self.assertEqual(retried.state["active"]["model"], model)
        self.assertNotIn("probe", retried.record(model))

    def test_withdrawn_model_is_not_retried_after_worker_loss(self):
        first = self.tick()
        active = first.state["active"]
        model = active["model"]
        self.api.runs[active["run_id"]].update(status="lost", alive=False)
        self.tick(1)
        changed = self.registry(self.time + dt.timedelta(seconds=2))
        changed.record(model)["listed"] = False
        changed.save()
        after = self.tick(62)
        self.assertNotIn("probe", after.record(model))
        self.assertNotEqual(after.state["active"]["model"], model)

    def run_for(self, model):
        run_id = max((r for r in self.api.runs if self.api.runs[r]["body"]["brief"].split("\n")[0].split("/")[2:4] == model.split("/")),
                     key=lambda r: int(r.split("-")[1]))
        return run_id, self.api.runs[run_id], Path(self.config["models"]["site_home"]) / "runs" / run_id / "workspace"

    def journal(self, workspace, events):
        start = self.time.timestamp() * 1000
        (workspace.parent / "events.jsonl").write_text(
            "".join(json.dumps({"t": start + seconds * 1000, "kind": kind, **extra}) + "\n" for seconds, kind, extra in events))

    def solve(self, model, correct=7, seconds=300, turn=5):
        """Finish the active probe of model with `correct` right answers."""
        key = self.registry().state["active"]["key"]
        run_id, run, workspace = self.run_for(model)
        answers = {q: key[q] for q in probe_tasks.QUESTIONS[:correct]}
        answers.update({q: "wrong" for q in probe_tasks.QUESTIONS[correct:]})
        atomic_json(workspace / "ANSWERS.json", answers)
        self.journal(workspace, [(0, "run.started", {})] + [(1 + i * turn, "agent.turn", {}) for i in range(6)]
                     + [(seconds, "run.finished", {"status": "succeeded"})])
        run.update(status="succeeded", alive=False)

    def research_file(self, model, **fields):
        return {"model": model, "identity": "known", "developer": "Lab", "underlying_model": "Lab 5",
                "parameters_total": "600B", "parameters_active": "27B", "open_weights": False,
                "published_index": {"name": "Artificial Analysis Intelligence Index", "value": 44, "url": "https://example.org/aa"},
                "data_terms": None, "summary": "Lab's model.", "notes": "None.", "sources": ["https://example.org/card"], **fields}

    def test_discovery_keeps_free_tool_models_and_never_tests_denied_ones(self):
        registry = self.tick()
        self.assertEqual(sorted(registry.state["models"]), ["opencode/denied-one", "opencode/quick", "opencode/smart"])
        for model in ("opencode/smart", "opencode/quick"):
            self.solve(registry.state["active"]["model"])
            registry = self.tick(1)
        self.assertNotIn("opencode/denied-one", [r["body"]["model"] for r in self.api.runs.values()])
        self.assertEqual(registry.state["out"]["opencode/denied-one"], "denied: out by decision")

    def test_probe_runs_sandboxed_on_generated_tasks_and_grades_outside(self):
        self.tick()
        active = self.registry().state["active"]
        self.assertEqual(active["kind"], "probe")
        model = active["model"]
        run_id, run, _ = self.run_for(model)
        self.assertEqual((run["body"]["harness"], run["body"]["model"]), ("opencode", model))
        self.assertIn("## Station: solve", run["body"]["factory_text"])
        project = Path(run["body"]["project"])
        self.assertEqual(sorted(p.name for p in project.iterdir() if p.name != ".git"),
                         ["PROCEDURE.md", "TASKS.md", "archive.md", "loop.py"])
        self.assertNotIn(str(active["key"]["loop"]), (project / "TASKS.md").read_text() + (project / "loop.py").read_text())
        self.solve(model, correct=6, seconds=240, turn=8)
        self.tick(300)
        probe = self.registry().state["models"][model]["probe"]
        self.assertEqual((probe["score"], probe["of"], probe["seconds"], probe["finished"], probe["turns"], probe["turn_seconds"]),
                         (6, 7, 240.0, True, 6, 8.0))

    def test_a_model_that_never_answers_is_out_with_the_runs_own_words(self):
        self.tick()
        model = self.registry().state["active"]["model"]
        _, run, workspace = self.run_for(model)
        self.journal(workspace, [(0, "run.started", {}), (2, "station.finished", {"outcome": "failed"}),
                                 (2, "run.finished", {"status": "failed", "reason": "the free tier rejected the request"})])
        run.update(status="failed", alive=False, reason="the free tier rejected the request")
        state = self.tick(5).state
        self.assertTrue(state["out"][model].startswith("never answered: native run failed: the free tier rejected the request"))
        self.assertIn("run.finished: status=failed; reason=the free tier rejected the request", state["out"][model])
        # It is not researched, and is tested again the next day.
        self.assertNotEqual((state["active"] or {}).get("kind"), "research")

    def test_slow_turns_are_out(self):
        self.tick()
        model = self.registry().state["active"]["model"]
        self.solve(model, seconds=600, turn=45)
        self.assertEqual(self.tick(1).state["out"][model], "too slow: median 45s per turn (limit 30s)")

    def test_stalled_and_slow_probes_are_stopped_and_out(self):
        self.tick()
        model = self.registry().state["active"]["model"]
        run_id, run, _ = self.run_for(model)
        self.tick(181)  # No progress at all.
        self.assertEqual(run["status"], "cancelled")
        state = self.tick(200).state
        self.assertEqual(state["out"][model], "never answered: stalled: no progress for 180s")
        # The next model's probe starts at once. One that keeps working but
        # runs too long is out as well.
        other = state["active"]
        self.assertNotEqual(other["model"], model)
        _, run2, workspace = self.run_for(other["model"])
        self.journal(workspace, [(s, "agent.turn", {}) for s in range(0, 1200, 20)])
        self.tick(1150)
        self.tick(1160)
        self.assertTrue(self.registry().state["out"][other["model"]].startswith("test: too slow: not finished within 900s"))

    def test_blocked_probe_with_a_live_worker_is_cancelled(self):
        self.tick()
        model = self.registry().state["active"]["model"]
        _, run, _ = self.run_for(model)
        run.update(status="blocked", alive=True, reason="gate failed")
        self.tick(10)
        self.assertEqual(run["status"], "cancelled")
        self.tick(20)
        self.assertTrue(self.registry().state["out"][model].startswith("never answered: native run blocked: gate failed"))

    def test_ranking_is_score_then_published_index_then_time(self):
        self.opencode.models["opencode/third"] = entry("Third")
        self.tick()
        for _ in range(3):
            model = self.registry().state["active"]["model"]
            score, seconds = {"opencode/smart": (6, 500), "opencode/quick": (6, 200), "opencode/third": (7, 800)}[model]
            self.solve(model, score, seconds)
            self.tick(1)
        path = self.root / "research.json"
        path.write_text(json.dumps([self.research_file("opencode/smart", published_index={"name": "AA", "value": 50, "url": "https://x.org/a"}),
                                    self.research_file("opencode/quick", published_index=None)]))
        self.registry().import_research(path)
        self.tick(2)
        self.assertEqual(self.registry().state["ranking"], ["opencode/third", "opencode/smart", "opencode/quick"])
        page = (Path(self.config["output_dir"]) / "models.html").read_text()
        self.assertIn("#1 · in use", page)
        self.assertIn("denied: out by decision", page)

    def test_low_scores_and_stale_results_do_not_qualify(self):
        self.tick()
        model = self.registry().state["active"]["model"]
        self.solve(model, correct=4)
        self.assertEqual(self.tick(1).state["out"][model], "test score 4/7 is below 5")
        other = self.registry().state["active"]["model"]
        self.solve(other)
        self.assertIn(other, self.tick(2).state["ranking"])
        self.api.runs.clear()
        state = Registry(self.config, api=self.api, now=self.time + dt.timedelta(days=3), opencode=self.opencode,
                         seed=lambda: 1)
        state.publish()
        self.assertEqual(state.state["out"][other], "test is out of date")

    def test_a_failure_in_a_real_paper_run_puts_the_model_out(self):
        self.tick()
        model = self.registry().state["active"]["model"]
        self.solve(model)
        self.assertIn(model, self.tick(1).state["ranking"])
        atomic_json(Path(self.config["flow_state"]), {"version": 1, "flow": "papers", "pauses": [], "runs": [
            {"id": "2026-10-09", "steps": [{"name": "build", "attempts": [
                {"source": "free", "model": model, "outcome": "stalled", "finished": int(self.time.timestamp() * 1000),
                 "failure": "no agent, tool, gate or station progress for 15 minutes"}]}]}]})
        state = self.tick(2).state
        self.assertNotIn(model, state["ranking"])
        self.assertTrue(state["out"][model].startswith("failed in a paper run: 2026-10-09 build: stalled"))
        # Three days later it may compete again.
        self.assertNotIn(model, self.registry(self.time + dt.timedelta(days=4)).incidents())

    def test_a_provider_refusal_pauses_probes_without_blaming_the_model(self):
        self.tick()
        model = self.registry().state["active"]["model"]
        _, run, workspace = self.run_for(model)
        self.journal(workspace, [(0, "run.started", {}),
                                 (1, "agent.retry", {"agent": "solve", "attempt": 1, "status": 0, "delay_ms": 3600000,
                                                     "message": "Free usage exceeded, subscribe to Go", "action": "free_tier_limit"}),
                                 (1, "run.finished", {"status": "failed", "reason": "the provider refused"})])
        run.update(status="failed", alive=False, reason="the provider refused")
        state = self.tick(5).state
        self.assertNotIn("probe", state["models"][model])
        self.assertEqual(state["out"][model], "not yet tested")
        self.assertEqual(state["free_pause"]["until"], self.time.timestamp() + 3601)
        self.assertIsNone(state["active"])
        self.assertIn("Free models are paused until 2026-10-09 13:00 UTC: the provider refused (free_tier_limit): "
                      "Free usage exceeded, subscribe to Go", (Path(self.config["output_dir"]) / "models.html").read_text())
        self.assertIsNone(self.tick(3000).state["active"])
        self.assertEqual(self.tick(3700).state["active"]["kind"], "probe")

    def test_models_that_answered_are_researched_and_bad_research_is_rejected(self):
        self.tick()
        for _ in range(2):
            self.solve(self.registry().state["active"]["model"])
            self.tick(1)
        active = self.registry().state["active"]
        self.assertEqual(active["kind"], "research")
        run_id, run, workspace = self.run_for(active["model"])
        self.assertEqual((run["body"]["harness"], run["body"]["model"]), ("codex", "gpt-5.5"))
        atomic_json(workspace / "RESEARCH.json", self.research_file(active["model"], sources=[]))
        run.update(status="succeeded", alive=False)
        record = self.tick(2).state["models"][active["model"]]
        self.assertNotIn("research", record)
        self.assertIn("research_failed", record)
        # The other model is researched next; the failed one only after the retry interval.
        self.assertNotEqual((self.registry().state["active"] or {}).get("model"), active["model"])

    def test_research_check_script_runs_standalone(self):
        work = self.root / "check"
        work.mkdir()
        (work / "check_research.py").write_text(CHECK_RESEARCH)
        (work / "MODEL.json").write_text(json.dumps({"id": "opencode/smart"}))
        (work / "RESEARCH.json").write_text(json.dumps(self.research_file("opencode/smart")))
        self.assertEqual(subprocess.run([sys.executable, "check_research.py"], cwd=work).returncode, 0)
        (work / "RESEARCH.json").write_text(json.dumps(self.research_file("opencode/smart", identity="maybe")))
        result = subprocess.run([sys.executable, "check_research.py"], cwd=work, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("identity", result.stdout)
        self.assertEqual(research_errors(self.research_file("opencode/smart", identity="stealth", developer=None), "opencode/smart"), [])

    def test_catalogue_parsing(self):
        text = 'opencode/a\n{"name": "A", "cost": {"input": 0}}\nopencode/b-free\n{\n  "name": "B"\n}\n'
        self.assertEqual(parse_catalogue(text), {"opencode/a": {"name": "A", "cost": {"input": 0}}, "opencode/b-free": {"name": "B"}})


class FlowStateTests(unittest.TestCase):
    """The paper flow's engine records every attempt and every provider
    refusal in its state.json; the registry reads both from there."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.time = dt.datetime(2026, 10, 8, 13, 0, tzinfo=dt.timezone.utc)
        self.flow_state = self.root / "flow/state.json"
        self.config = {"state_dir": str(self.root / "state"), "output_dir": str(self.root / "out"),
                       "flow_state": str(self.flow_state),
                       "models": {**SETTINGS, "site_home": str(self.root / "ms"), "opencode_home": str(self.root / "oc"),
                                  "denied": {}}}

    def tearDown(self):
        self.temp.cleanup()

    def ms(self, seconds_ago):
        return int((self.time.timestamp() - seconds_ago) * 1000)

    def attempt(self, source, model, outcome, seconds_ago=60):
        return {"number": 1, "source": source, "model": model, "outcome": outcome,
                "failure": "no progress for 15 minutes", "finished": self.ms(seconds_ago)}

    def state(self, attempts, pauses=()):
        atomic_json(self.flow_state, {"version": 1, "flow": "papers", "pauses": list(pauses),
                                      "runs": [{"id": "2026-10-08", "steps": [{"name": "build", "attempts": attempts}]}]})

    def registry(self):
        return Registry(self.config, api=FakeAPI(self.root / "ms"), now=self.time, opencode=FakeOpenCode(), seed=lambda: 1)

    def test_a_free_attempt_that_went_badly_is_an_incident_for_its_model(self):
        self.state([self.attempt("free", "opencode/step-5", "stalled"),
                    self.attempt("free", "opencode/mimo", "rejected"),
                    self.attempt("free", "opencode/ok", "passed"),
                    self.attempt("free", "opencode/quota", "refused"),
                    self.attempt("free", "opencode/stopped", "cancelled"),
                    self.attempt("paid", "gpt-5.5", "stalled"),
                    self.attempt("free", "opencode/old", "stalled", seconds_ago=SETTINGS["incident_seconds"] + 10)])
        incidents = self.registry().incidents()
        self.assertEqual(sorted(incidents), ["opencode/mimo", "opencode/step-5"])
        self.assertIn("2026-10-08 build: stalled", incidents["opencode/step-5"][0])

    def test_no_flow_state_means_no_incidents(self):
        self.assertEqual(self.registry().incidents(), {})

    def test_a_refusal_the_flow_met_pauses_free_models(self):
        until = self.ms(-7200)
        self.state([], pauses=[{"source": "free", "model": "opencode/step-5", "action": "free_tier_limit",
                                "message": "Free usage exceeded", "until": until, "seen": self.ms(0)},
                               {"source": "paid", "model": "gpt-5.5", "action": "x", "message": "",
                                "until": self.ms(-99999), "seen": self.ms(0)}])
        pause = free_pause(self.config["state_dir"], self.time.timestamp(), self.config["flow_state"])
        self.assertEqual(pause["action"], "free_tier_limit")
        self.assertEqual(pause["until"], until / 1000)
        self.assertIsNone(free_pause(self.config["state_dir"], self.time.timestamp() + 7201, self.config["flow_state"]))


class ProbeTaskTests(unittest.TestCase):
    def test_tasks_are_deterministic_per_seed_and_differ_between_seeds(self):
        self.assertEqual(probe_tasks.generate(7), probe_tasks.generate(7))
        self.assertNotEqual(probe_tasks.generate(7)[1], probe_tasks.generate(8)[1])

    def test_archive_is_large_enough_to_test_long_context(self):
        files, _ = probe_tasks.generate(3)
        self.assertGreater(len(files["archive.md"]) / 4, 40000)

    def test_procedure_follows_its_prose_on_a_hand_worked_example(self):
        # K=3, M=101 on [4, 9, 5]: t=1 removes 9 (pos 1) -> divisible by 3, pos 1 of [4, 5] becomes 14;
        # t=2 removes position 0 (4) -> even, nothing more; [14] remains.
        self.assertEqual(probe_tasks.procedure([4, 9, 5], 3, 101), 14)
        # K=4, M=101 on [2, 7]: t=1 removes 7 -> odd, last of [2] becomes 2 + 49 = 51.
        self.assertEqual(probe_tasks.procedure([2, 7], 4, 101), 51)

    def test_grading_accepts_equivalent_forms_only(self):
        key = {q: 0 for q in probe_tasks.QUESTIONS}
        key.update(cited="P-0012", author="Oskar Kowalczyk", queries=23986)
        answers = {**key, "cited": "p-0012", "author": " oskar  kowalczyk ", "queries": "23,986", "loop": 0.0}
        self.assertTrue(all(probe_tasks.grade(answers, key).values()))
        self.assertFalse(probe_tasks.grade({**answers, "queries": True}, key)["queries"])
        self.assertEqual(sum(probe_tasks.grade(None, key).values()), 0)
        self.assertEqual(sum(probe_tasks.grade({}, key).values()), 0)


if __name__ == "__main__":
    unittest.main()
