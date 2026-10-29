"""Execute the workflow's Python with inert Docker responses, never a real daemon."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import uuid
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
STEPS = yaml.safe_load((ROOT / '.github/workflows/runner-smoke.yml').read_text())['jobs']['smoke']['steps']


def inline_python(name):
    run = next(step['run'] for step in STEPS if step['name'] == name)
    return run.split("<<'PYCODE'\n", 1)[1].rsplit('\nPYCODE', 1)[0]


PROBE = inline_python('Verify isolated runner and record non-sensitive evidence')
ROUND_TRIP = inline_python('Verify artifact round trip')
ENV = {
    'RUNNER_MODE': 'self-hosted', 'RUNNER_ENVIRONMENT': 'self-hosted',
    'SMOKE_PROFILE': 'ci', 'RUNNER_DISPLAY_NAME': 'synthetic-runner',
    'GITHUB_RUN_ID': '123', 'GITHUB_RUN_ATTEMPT': '2',
}
LIMITS = {'NanoCpus': 250000000, 'Memory': 33554432, 'PidsLimit': 32,
          'NetworkMode': 'none', 'ReadonlyRootfs': True, 'CapDrop': ['ALL'],
          'SecurityOpt': ['no-new-privileges:true']}


class RunnerSmokeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.commands = []
        self.cache_returncode = 1
        self.cache_error = 'Error response from daemon: No such image: synthetic-image'
        self.warm_limits = dict(LIMITS)
        self.warm_exit = '0'
        self.cleanup_error = False
        self.create_timeout = False
        self.mismatched_owner = False
        self.containers = {}

    def output(self, args, **kwargs):
        self.commands.append((args, kwargs))
        if args == ['node', '--version']:
            return 'v24.0.0\n'
        if args == ['gh', '--version']:
            return 'gh version synthetic\n'
        if args[:2] == ['docker', 'info']:
            return json.dumps({'OSType': 'linux', 'Architecture': 'x86_64', 'ServerVersion': 'synthetic'})
        if args[:2] == ['docker', 'create']:
            name = args[args.index('--name') + 1]
            phase = name.rsplit('-', 1)[1]
            labels = dict(args[index + 1].split('=', 1) for index, value in enumerate(args) if value == '--label')
            if self.mismatched_owner:
                labels['io.victron.runner-smoke.invocation'] = 'someone-else'
            self.containers[name] = {'Name': '/' + name, 'Id': ('1' if phase == 'cold' else '2') * 64,
                                     'Config': {'Image': args[-3], 'Labels': labels}}
            if self.create_timeout:
                raise subprocess.TimeoutExpired(args, kwargs['timeout'])
            return 'synthetic-container-id\n'
        if args[:3] == ['docker', 'inspect', '--format']:
            return self.warm_exit if args[-1].endswith('-warm') else '0'
        if args[:2] == ['docker', 'inspect']:
            limits = self.warm_limits if args[-1].endswith('-warm') else LIMITS
            return json.dumps([{'HostConfig': limits}])
        if args[:2] == ['docker', 'start']:
            return 'x86_64\n'
        raise AssertionError(f'Unexpected command: {args!r}')

    def run_command(self, args, **kwargs):
        self.commands.append((args, kwargs))
        if args[:3] == ['docker', 'image', 'inspect']:
            return subprocess.CompletedProcess(args, self.cache_returncode, '', self.cache_error)
        if args[:3] == ['docker', 'container', 'inspect']:
            metadata = self.containers.get(args[-1])
            if metadata is None:
                return subprocess.CompletedProcess(args, 1, '', 'Error: No such container: ' + args[-1])
            return subprocess.CompletedProcess(args, 0, json.dumps([metadata]), '')
        if args[:3] == ['docker', 'rm', '-f']:
            if self.cleanup_error:
                raise subprocess.CalledProcessError(1, args)
            self.containers = {name: value for name, value in self.containers.items() if value['Id'] != args[-1]}
            return subprocess.CompletedProcess(args, 0)
        raise AssertionError(f'Unexpected command: {args!r}')

    def probe(self):
        with contextlib.chdir(self.root), mock.patch.dict(os.environ, ENV, clear=True), \
                mock.patch('platform.system', return_value='Linux'), \
                mock.patch('platform.machine', return_value='x86_64'), \
                mock.patch('platform.release', return_value='synthetic-gvisor'), \
                mock.patch('os.geteuid', return_value=1001), \
                mock.patch('uuid.uuid4', return_value=uuid.UUID('a' * 32)), \
                mock.patch('subprocess.check_output', side_effect=self.output), \
                mock.patch('subprocess.run', side_effect=self.run_command), \
                contextlib.redirect_stdout(io.StringIO()):
            exec(compile(PROBE, 'runner-smoke.yml:probe', 'exec'), {})
        return json.loads((self.root / 'runner-smoke.json').read_bytes())

    def receipt(self):
        return json.loads((self.root / 'runner-smoke.json').read_bytes())

    def assert_removed(self, phases):
        removed = [args[-1] for args, _ in self.commands if args[:3] == ['docker', 'rm', '-f']]
        self.assertEqual(removed, [('1' if phase == 'cold' else '2') * 64 for phase in phases])

    def test_cold_then_no_pull_warm_reuses_digest_and_limits(self):
        result = self.probe()
        self.assertTrue(result['passed'])
        creates = [(args, kwargs) for args, kwargs in self.commands if args[:2] == ['docker', 'create']]
        self.assertEqual(len(creates), 2)
        self.assertEqual([args[args.index('--pull') + 1] for args, _ in creates], ['missing', 'never'])
        self.assertEqual([kwargs['timeout'] for _, kwargs in creates], [180, 30])
        self.assertEqual(creates[0][0][-3:], creates[1][0][-3:])
        self.assertEqual(result['docker_phases']['cold']['docker_container_limits'], LIMITS)
        self.assertEqual(result['docker_phases']['warm']['docker_container_limits'], LIMITS)
        self.assert_removed(['cold', 'warm'])

    def test_preexisting_image_fails_without_deleting_any_cache_or_container(self):
        self.cache_returncode = 0
        with self.assertRaisesRegex(RuntimeError, 'cache is not empty'):
            self.probe()
        self.assertFalse(self.receipt()['passed'])
        self.assertFalse(any(args[:2] == ['docker', 'create'] for args, _ in self.commands))
        self.assert_removed([])

    def test_daemon_error_does_not_masquerade_as_a_cold_cache(self):
        self.cache_error = 'Cannot connect to the Docker daemon'
        with self.assertRaisesRegex(RuntimeError, 'Cannot establish'):
            self.probe()
        self.assertFalse(self.receipt()['passed'])
        self.assert_removed([])

    def test_warm_phase_also_checks_limits_and_cleans_its_container(self):
        self.warm_limits['NetworkMode'] = 'host'
        with self.assertRaisesRegex(RuntimeError, 'configuration did not apply'):
            self.probe()
        self.assertFalse(self.receipt()['passed'])
        self.assertEqual(set(self.receipt()['docker_phases']), {'cold'})
        self.assert_removed(['cold', 'warm'])

    def test_warm_execution_failure_keeps_a_failed_receipt_and_cleans(self):
        self.warm_exit = '1'
        with self.assertRaisesRegex(RuntimeError, 'did not complete natively'):
            self.probe()
        self.assertFalse(self.receipt()['passed'])
        self.assert_removed(['cold', 'warm'])

    def test_cleanup_failure_prevents_a_success_receipt(self):
        self.cleanup_error = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.probe()
        self.assertFalse(self.receipt()['passed'])
        self.assertIn('error', self.receipt())
        self.assert_removed(['cold'])

    def test_create_succeeds_at_daemon_but_client_timeout_still_cleans_owned_id(self):
        self.create_timeout = True
        with self.assertRaises(subprocess.TimeoutExpired):
            self.probe()
        self.assertFalse(self.receipt()['passed'])
        self.assert_removed(['cold'])
        self.assertEqual(self.containers, {})

    def test_preexisting_name_is_not_replaced_or_removed(self):
        name = 'runner-smoke-123-2-' + 'a' * 32 + '-cold'
        self.containers[name] = {'Name': '/' + name, 'Id': '9' * 64}
        with self.assertRaisesRegex(RuntimeError, 'preexisting container'):
            self.probe()
        self.assertFalse(self.receipt()['passed'])
        self.assertFalse(any(args[:2] == ['docker', 'create'] for args, _ in self.commands))
        self.assert_removed([])
        self.assertIn(name, self.containers)

    def test_mismatched_owner_is_preserved_after_attempted_create(self):
        self.mismatched_owner = True
        with self.assertRaisesRegex(RuntimeError, 'mismatched ownership'):
            self.probe()
        self.assertFalse(self.receipt()['passed'])
        self.assert_removed([])
        self.assertEqual(len(self.containers), 1)

    def round_trip(self, original, received=None, extra=False, symlink=False):
        original_path = self.root / 'runner-smoke.json'
        original_path.write_bytes(original)
        target_dir = self.root / 'runner-smoke-roundtrip'
        target_dir.mkdir(exist_ok=True)
        target = target_dir / 'runner-smoke.json'
        if symlink:
            target.symlink_to(original_path)
        else:
            target.write_bytes(original if received is None else received)
        if extra:
            (target_dir / 'extra.txt').write_text('unexpected')
        with contextlib.chdir(self.root), \
                mock.patch.dict(os.environ, {**ENV, 'RUNNER_TEMP': str(self.root)}, clear=True), \
                contextlib.redirect_stdout(io.StringIO()):
            exec(compile(ROUND_TRIP, 'runner-smoke.yml:round-trip', 'exec'), {})

    def test_round_trip_accepts_the_same_successful_receipt(self):
        self.probe()
        self.round_trip((self.root / 'runner-smoke.json').read_bytes())

    def test_changed_download_is_rejected(self):
        self.probe()
        original = (self.root / 'runner-smoke.json').read_bytes()
        with self.assertRaisesRegex(RuntimeError, 'content changed'):
            self.round_trip(original, original + b' ')

    def test_other_run_and_unsuccessful_phase_are_rejected_even_if_bytes_match(self):
        result = self.probe()
        for field, value in [('run_id', '456'), ('passed', False), ('runner_environment', 'github-hosted')]:
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError, 'this successful'):
                self.round_trip(json.dumps({**result, field: value}).encode())
        result['docker_phases']['warm']['docker_container_exit_code'] = '1'
        with self.assertRaisesRegex(RuntimeError, 'this successful'):
            self.round_trip(json.dumps(result).encode())

    def test_extra_downloaded_members_are_rejected(self):
        self.probe()
        with self.assertRaisesRegex(RuntimeError, 'Unexpected artifact members'):
            self.round_trip((self.root / 'runner-smoke.json').read_bytes(), extra=True)

    def test_symlink_instead_of_downloaded_file_is_rejected(self):
        self.probe()
        with self.assertRaisesRegex(RuntimeError, 'Unexpected artifact members'):
            self.round_trip((self.root / 'runner-smoke.json').read_bytes(), symlink=True)


if __name__ == '__main__':
    unittest.main()
