"""Exercise daemon adoption and worker crash recovery with an offline Codex double."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.request

BINARY = Path(os.environ.get('FACTORY_TEST_BINARY', Path(__file__).resolve().parents[2] / 'build/release/factory'))


class RecoveryApiTest(unittest.TestCase):
    def test_daemon_restart_adopts_worker_and_worker_crash_resumes_checkpoint(self):
        with tempfile.TemporaryDirectory(prefix='factory-recovery-') as raw:
            root = Path(raw).resolve()
            home = root / 'home'
            home.mkdir()
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            calls = root / 'calls.jsonl'
            mock_pids = root / 'mock-pids'
            fake = root / 'codex'
            fake.write_text('#!/usr/bin/env python3\nimport json,sys,time,os\n'
                            f'with open({str(mock_pids)!r}, "a") as f: f.write(str(os.getpid())+"\\n")\n'
                            f'with open({str(calls)!r}, "a") as f: f.write(json.dumps(sys.argv)+"\\n")\n'
                            'print(json.dumps({"type":"thread.started","thread_id":"offline-recovery-thread"}),flush=True)\n'
                            'print(json.dumps({"type":"turn.started"}),flush=True)\n'
                            'time.sleep(120)\n')
            fake.chmod(0o755)
            (home / 'token').write_text('offline-token')
            (home / 'site.json').write_text(json.dumps({
                'port': port, 'name': 'recovery-test', 'isolation': 'none',
                'default_harness': 'codex', 'codex': str(fake), 'reviewers': 'none'}))
            env = {**os.environ, 'FACTORY_HOME': str(home)}
            daemons = []

            def start():
                process = subprocess.Popen([str(BINARY), 'daemon'], env=env,
                                           start_new_session=True, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL)
                daemons.append(process)
                wait_for(lambda: request('GET', '/v1/site'))
                return process

            def request(method, path, body=None):
                req = urllib.request.Request(f'http://127.0.0.1:{port}'+path,
                    data=None if body is None else json.dumps(body).encode(), method=method,
                    headers={'Authorization': 'Bearer offline-token', 'Content-Type': 'application/json'})
                with urllib.request.urlopen(req, timeout=3) as response:
                    return json.load(response)

            def wait_for(fn, timeout=20):
                deadline = time.monotonic()+timeout
                last = None
                while time.monotonic()<deadline:
                    try:
                        value = fn()
                        if value:
                            return value
                    except (OSError, ValueError) as error:
                        last = error
                    time.sleep(.1)
                raise AssertionError(f'Condition timed out: {last}')

            try:
                daemon = start()
                run = request('POST', '/v1/runs', {
                    'factory_text': '---\nname: recovery-test\nharness: codex\nmodel: offline-model\nreviewers: none\n---\n\n## Station: build\n\nWait for instructions.\n',
                    'brief': 'Offline recovery test', 'harness': 'codex',
                    'model': 'offline-model', 'reviewers': 'none'})
                run_dir = home / 'runs' / run['id']
                wait_for(lambda: calls.exists() and len(calls.read_text().splitlines()) == 1)
                worker = int((run_dir / 'pid').read_text())
                wait_for(lambda: (run_dir / 'agents/build.json').exists())
                daemon.terminate()
                daemon.wait(timeout=10)
                os.kill(worker, 0)  # A daemon shutdown must not kill the worker.
                start()
                self.assertEqual(int((run_dir / 'pid').read_text()), worker)
                self.assertTrue(request('GET', '/v1/runs/'+run['id'])['alive'])
                os.kill(worker, signal.SIGKILL)
                wait_for(lambda: int((run_dir / 'pid').read_text()) != worker, timeout=25)
                wait_for(lambda: len(calls.read_text().splitlines()) == 2)
                argv = json.loads(calls.read_text().splitlines()[-1])
                self.assertIn('resume', argv)
                self.assertIn('offline-recovery-thread', argv)
                state = request('GET', '/v1/runs/'+run['id'])
                self.assertEqual(state['recoveries'], 1)
                self.assertEqual(state['status'], 'running')
                self.assertTrue(state['alive'])
            finally:
                if mock_pids.exists():
                    for pid in mock_pids.read_text().splitlines():
                        try:
                            os.kill(int(pid), signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                for process in daemons:
                    # Worker/harness children remain in the daemon's process group.
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait(timeout=10)
