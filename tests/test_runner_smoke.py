"""Hold this repository's runner-smoke caller to the reviewed toolkit bundle.

The probe itself is the toolkit's `scripts/runner_smoke.py`, rendered into the
`toolkit-runner-smoke-<revision>.yml` bundle this caller names, and its behaviour
is covered by the toolkit's own `tests/test_runner_smoke.py`. What this repository
owns — and what this test guards — is the call: one generated bundle, at the
revision the bundle ledger records, carrying the documented inputs.
"""
import json
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CALLER = ROOT / '.github/workflows/runner-smoke.yml'
LOCK = ROOT / '.github/ci-toolkit-workflows.lock.json'
BUNDLE = re.compile(r'\./\.github/workflows/toolkit-runner-smoke-([0-9a-f]{40})\.yml')
SOURCE = re.compile(
    r'victron-venus/venus-os-ci-toolkit/\.github/workflows/runner-smoke\.yml@([0-9a-f]{40})'
)
INPUTS = {'runner-labels', 'profile', 'pool', 'requires-docker'}


class RunnerSmokeCallerTests(unittest.TestCase):
    def setUp(self):
        self.job = yaml.safe_load(CALLER.read_text())['jobs']['smoke']

    def revision(self):
        match = BUNDLE.fullmatch(self.job['uses'])
        self.assertIsNotNone(match, self.job['uses'])
        self.assertTrue((ROOT / self.job['uses'].removeprefix('./')).is_file())
        return match.group(1)

    def test_calls_exactly_one_generated_bundle(self):
        self.revision()
        self.assertNotIn('steps', self.job)

    def test_bundle_is_the_revision_the_ledger_records(self):
        revision = self.revision()
        recorded = json.loads(LOCK.read_text())['calls'][
            '.github/workflows/runner-smoke.yml'
        ]['smoke']
        self.assertEqual(SOURCE.fullmatch(recorded).group(1), revision)

    def test_passes_the_documented_inputs(self):
        self.assertEqual(set(self.job['with']), INPUTS)
        for key in ('runner-labels', 'profile', 'pool'):
            self.assertEqual(self.job['with'][key], '${{ inputs.%s }}' % key)
        # The repository pins the capability it promises to the bundle, rather
        # than letting a dispatch decide whether Docker is present.
        self.assertIs(self.job['with']['requires-docker'], False)
