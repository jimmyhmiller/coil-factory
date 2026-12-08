"""Run after coil build: python3 -m unittest discover -s tests/live -p test_goals_api.py -v"""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request

from test_project_actions import BINARY, MCP

TOKEN = 'goal-test-token'
FACTORY = '---\nname: one\n---\n\nOne station.\n\n## Station: build\n\nBuild it.\n'


class GoalsApiTest(unittest.TestCase):
    """A finished run's agent pursues a goal set through its site's API, as
    the dashboard sets one for a run on another machine. The agent's side is
    the real MCP server it is given."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='factory-goals-')
        self.home = Path(self.temp.name).resolve() / 'home'
        self.home.mkdir()
        with socket.socket() as handle:
            handle.bind(('127.0.0.1', 0))
            self.port = handle.getsockname()[1]
        # No model: a delivered message can never start a paid agent turn.
        (self.home / 'site.json').write_text(json.dumps({
            'port': self.port, 'name': 'goals-test', 'isolation': 'none',
            'default_harness': 'builtin', 'default_model': ''}))
        (self.home / 'token').write_text(TOKEN)
        self.run_dir = self.fixture('finished-fixture', 'cancelled')
        self.fixture('working-fixture', None)
        self.daemon = subprocess.Popen([str(BINARY), 'daemon'],
                                       env={**os.environ, 'FACTORY_HOME': str(self.home)},
                                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.agent = MCP(self.home, self.home, command=[
            str(BINARY), '_mcp-harness', str(self.run_dir), 'build', '--goals'])
        deadline = time.monotonic() + 10
        while True:
            try:
                self.request('GET')
                break
            except urllib.error.URLError:
                if time.monotonic() > deadline:
                    self.fail('Site API did not become ready')
                time.sleep(.05)

    def fixture(self, run, finished):
        run_dir = self.home / 'runs' / run
        (run_dir / 'workspace').mkdir(parents=True)
        (run_dir / 'run.json').write_text(json.dumps({
            'version': 1, 'id': run, 'factory': 'one', 'factory_text': FACTORY,
            'brief': 'Build it.', 'project': '', 'base': '', 'branch': '', 'model': '',
            'harness': '', 'reviewers': [], 'station_reviewers': [], 'station_reviews': [],
            'site': 'goals-test', 'created': 1}))
        records = [{'kind': 'run.created', 't': 1, 'stations': ['build']}]
        if finished:
            records.append({'kind': 'run.finished', 't': 2, 'status': finished})
        (run_dir / 'events.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in records))
        return run_dir

    def tearDown(self):
        self.agent.close()
        self.daemon.terminate()
        try:
            self.daemon.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.daemon.kill()
            self.daemon.wait()
        self.daemon.stderr.close()
        self.temp.cleanup()

    def call(self, method, path, body=None):
        req = urllib.request.Request(
            f'http://127.0.0.1:{self.port}{path}',
            data=None if body is None else json.dumps(body).encode(),
            headers={'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'},
            method=method)
        with urllib.request.urlopen(req, timeout=10) as reply:
            return json.load(reply)

    def request(self, method, body=None, agent='build', run='finished-fixture'):
        return self.call(method, f'/v1/runs/{run}/agents/{agent}/goal', body)

    def refused(self, code, *args, **kwargs):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.request(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        caught.exception.close()

    def tool(self, name, arguments=None):
        result = self.agent.request('tools/call', {'name': name, 'arguments': arguments or {}})
        text = '\n'.join(c.get('text', '') for c in result.get('content', []))
        self.assertFalse(result.get('isError'), text)
        return text

    def status(self):
        return self.request('GET')['goal']['status']

    def sent(self):
        lines = (self.run_dir / 'events.jsonl').read_text().splitlines()
        return [r for r in map(json.loads, filter(None, lines)) if r.get('kind') == 'message.sent']

    def test_the_goal_tools_come_only_with_goals(self):
        names = {t['name'] for t in self.agent.request('tools/list', {})['tools']}
        self.assertLessEqual({'goal_get', 'goal_set', 'goal_done', 'goal_blocked'}, names)
        plain = MCP(self.home, self.home, command=[
            str(BINARY), '_mcp-harness', str(self.run_dir), 'build'])
        try:
            names = {t['name'] for t in plain.request('tools/list', {})['tools']}
            self.assertFalse(any(n.startswith('goal_') for n in names))
        finally:
            plain.close()

    def test_a_goal_set_through_the_api_pauses_resumes_unblocks_and_clears(self):
        self.assertIsNone(self.request('GET')['goal'])
        self.refused(404, 'GET', agent='nobody')
        self.refused(400, 'POST', {'action': 'finish'})
        self.refused(409, 'POST', {'action': 'set', 'objective': ' '})
        self.refused(409, 'POST', {'action': 'set', 'objective': 'Build it.'}, run='working-fixture')
        reply = self.request('POST', {'action': 'set', 'objective': 'Make the build green.'})
        self.assertEqual(reply['goal']['status'], 'active')
        self.assertEqual(reply['goal']['set_by'], 'you')
        self.assertGreater(reply['ref'], 0)
        message = self.sent()[-1]
        self.assertEqual(message['agent'], 'build')
        self.assertTrue(message['text'].startswith(
            'Work toward this goal until a reviewer confirms it is achieved.'))
        self.assertIn('<goal>\nMake the build green.\n</goal>', message['text'])
        # The agent reads it and claims it; only a review can complete it.
        self.assertIn('Make the build green.', self.tool('goal_get'))
        self.tool('goal_done', {'evidence': 'make: all targets built'})
        self.assertEqual(self.status(), 'reviewing')
        # The person pauses and resumes it.
        self.assertEqual(self.request('POST', {'action': 'pause'})['goal']['status'], 'paused')
        resumed = self.request('POST', {'action': 'resume'})
        self.assertEqual(resumed['goal']['status'], 'active')
        self.assertGreater(resumed['ref'], reply['ref'])
        # A blocked goal resumes with the person's next message.
        self.tool('goal_blocked', {'reason': 'Which compiler?'})
        self.assertEqual(self.status(), 'blocked')
        self.call('POST', '/v1/runs/finished-fixture/agents/build/messages', {'text': 'Use clang.'})
        self.assertEqual(self.status(), 'active')
        self.assertIsNone(self.request('POST', {'action': 'clear'})['goal'])
        self.assertIsNone(self.request('GET')['goal'])
        self.refused(409, 'POST', {'action': 'clear'})


if __name__ == '__main__':
    unittest.main()
