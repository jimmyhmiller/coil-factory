"""Run after coil build: python3 -m unittest discover -s tests/live -p test_questions_api.py -v"""
import concurrent.futures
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

TOKEN = 'question-test-token'
ASK = {'questions': [
    {'question': 'Which database?', 'header': 'Storage',
     'options': [{'label': 'SQLite', 'description': 'One file'}, {'label': 'Postgres'}]},
    {'question': 'Which extras?', 'multi_select': True,
     'options': [{'label': 'Metrics'}, {'label': 'Tracing'}]}]}


class QuestionsApiTest(unittest.TestCase):
    """A factory agent's questions through its site's API, as the dashboard
    answers them for a run on another machine."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='factory-questions-')
        self.home = Path(self.temp.name).resolve() / 'home'
        self.home.mkdir()
        with socket.socket() as handle:
            handle.bind(('127.0.0.1', 0))
            self.port = handle.getsockname()[1]
        # No model: a delivered answer can never start a paid agent turn.
        (self.home / 'site.json').write_text(json.dumps({
            'port': self.port, 'name': 'questions-test', 'isolation': 'none',
            'default_harness': 'builtin', 'default_model': ''}))
        (self.home / 'token').write_text(TOKEN)
        self.run_dir = self.home / 'runs' / 'finished-fixture'
        (self.run_dir / 'workspace').mkdir(parents=True)
        records = [{'kind': 'run.created', 't': 1, 'stations': ['build']},
                   {'kind': 'run.finished', 't': 2, 'status': 'succeeded'}]
        (self.run_dir / 'events.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in records))
        self.daemon = subprocess.Popen([str(BINARY), 'daemon'],
                                       env={**os.environ, 'FACTORY_HOME': str(self.home)},
                                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.agent = MCP(self.home, self.home, command=[
            str(BINARY), '_mcp-harness', str(self.run_dir), 'build'])
        deadline = time.monotonic() + 10
        while True:
            try:
                self.request('GET')
                break
            except urllib.error.URLError:
                if time.monotonic() > deadline:
                    self.fail('Site API did not become ready')
                time.sleep(.05)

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

    def request(self, method, body=None, agent='build'):
        req = urllib.request.Request(
            f'http://127.0.0.1:{self.port}/v1/runs/finished-fixture/agents/{agent}/question',
            data=None if body is None else json.dumps(body).encode(),
            headers={'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'},
            method=method)
        with urllib.request.urlopen(req, timeout=10) as reply:
            return json.load(reply)

    def journal(self):
        lines = (self.run_dir / 'events.jsonl').read_text().splitlines()
        return [json.loads(line) for line in lines if line]

    def test_an_answer_to_ask_user_arrives_as_a_message(self):
        self.assertIsNone(self.request('GET')['question'])
        result = self.agent.request('tools/call', {'name': 'ask_user', 'arguments': ASK})
        self.assertFalse(result.get('isError'), result)
        question = self.request('GET')['question']
        self.assertEqual(question['mode'], 'turn')
        self.assertEqual(question['questions'][0]['options'][0]['description'], 'One file')
        with self.assertRaises(urllib.error.HTTPError) as stale:
            self.request('POST', {'id': 'q-stale', 'answers': []})
        self.assertEqual(stale.exception.code, 409)
        stale.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as unfit:
            self.request('POST', {'id': question['id'], 'answers': [{'selected': ['MySQL']}]})
        self.assertEqual(unfit.exception.code, 409)
        unfit.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as unknown:
            self.request('GET', agent='nobody')
        self.assertEqual(unknown.exception.code, 404)
        unknown.exception.close()
        reply = self.request('POST', {'id': question['id'], 'answers': [
            {'selected': ['Postgres']}, {'selected': ['Metrics', 'Tracing'], 'other': 'and logs'}]})
        self.assertEqual(reply['status'], 'answered')
        self.assertGreater(reply['ref'], 0)
        self.assertIsNone(self.request('GET')['question'])
        sent = [r for r in self.journal() if r.get('kind') == 'message.sent']
        self.assertEqual(sent[-1]['agent'], 'build')
        self.assertEqual(sent[-1]['text'],
                         'Answers to your question:\nQ: Which database?\nA: Postgres\n'
                         'Q: Which extras?\nA: Metrics; Tracing; and logs')

    def test_ask_user_and_wait_returns_the_answer_given_through_the_api(self):
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            waiting = pool.submit(self.agent.request, 'tools/call',
                                  {'name': 'ask_user_and_wait', 'arguments': ASK})
            deadline = time.monotonic() + 10
            while (question := self.request('GET')['question']) is None:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.05)
            self.assertEqual(question['mode'], 'wait')
            self.assertTrue((self.run_dir / 'questions' / 'build.waiting').exists())
            reply = self.request('POST', {'id': question['id'], 'answers': [
                {'selected': ['SQLite']}, {'selected': [], 'other': 'none yet'}]})
            self.assertEqual(reply['status'], 'answered')
            self.assertNotIn('ref', reply)
            result = waiting.result(timeout=10)
        text = '\n'.join(c.get('text', '') for c in result['content'])
        self.assertFalse(result.get('isError'), text)
        self.assertEqual(text, 'The user answered.\nQ: Which database?\nA: SQLite\n'
                               'Q: Which extras?\nA: none yet')
        self.assertFalse((self.run_dir / 'questions' / 'build.waiting').exists())
        self.assertFalse(any(r.get('kind') == 'message.sent' for r in self.journal()))

    def test_closing_unanswered_ends_the_wait(self):
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            waiting = pool.submit(self.agent.request, 'tools/call',
                                  {'name': 'ask_user_and_wait', 'arguments': ASK})
            deadline = time.monotonic() + 10
            while (question := self.request('GET')['question']) is None:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.05)
            self.assertEqual(self.request('POST', {'id': question['id'], 'dismiss': True})['status'],
                             'dismissed')
            result = waiting.result(timeout=10)
        text = '\n'.join(c.get('text', '') for c in result['content'])
        self.assertTrue(text.startswith('The user closed the question'), text)


if __name__ == '__main__':
    unittest.main()
