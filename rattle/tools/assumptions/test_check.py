#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run with python3 -I rattle/tools/assumptions/test_check.py."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check

PROBE = """
import json, sys
from pathlib import Path

request = json.load(sys.stdin)
assert request['environment'] in ('local', 'hosted')
assert sorted(request['assumptions']) == ['store.atomic', 'store.read']
folder = Path(__file__).parent
(folder / 'ran').touch()
status = (folder / 'status').read_text()
if status == 'bad-json':
    print('{')
elif status == 'replay':
    print((folder / 'previous').read_text())
else:
    results = {key: {'status': status if key == 'store.atomic' else 'passed',
                     'detail': 'sample'} for key in request['assumptions']}
    reply = json.dumps(dict(nonce=request['nonce'], environment=request['environment'],
                            results=results))
    (folder / 'previous').write_text(reply)
    print(reply)
"""


class Assumptions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = self.root / 'manifest.json'
        self.evidence = self.root / 'evidence.json'
        self.hosted = self.root / 'hosted.json'
        self.probe = self.root / 'probe.py'
        self.probe.write_text(PROBE)
        (self.root / 'src.rt').write_text('ensures ok\nensures read\n')
        sources = {'local': {'ttl_seconds': 60}, 'hosted': {'ttl_seconds': 120, 'optional': True}}
        self.data = dict(version=1, sources=sources, assumptions={}, claims={})
        for key, anchor in [('atomic', 'ok'), ('read', 'read')]:
            self.data['assumptions']['store.' + key] = dict(
                statement='Observer checks ' + key, max_age_seconds=60, observer=['probe.py'])
            self.data['claims']['claim.' + key] = dict(
                statement='Caller uses ' + key, source='src.rt', anchor='ensures ' + anchor,
                requires=['store.' + key])

    def invoke(self, expected, *, observe=None, now=1000, sources=None, strict=False):
        self.manifest.write_text(json.dumps(self.data))
        args = ['observe' if observe else 'check', str(self.manifest), '--json']
        if strict:
            args.append('--strict')
        for environment, path in (sources or {'local': self.evidence}).items():
            args.extend(['--environment', environment, '--evidence', str(path)])
        if observe:
            (self.root / 'status').write_text(observe)
            args.extend(['--', sys.executable, str(self.probe)])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = check.main(args, now=lambda: now)
        self.assertEqual(code, expected, out.getvalue() + err.getvalue())
        if expected != 3:
            return json.loads(out.getvalue())

    def assert_status(self, report, key, status):
        self.assertEqual(report['assumptions']['store.' + key]['status'], status)
        self.assertEqual(report['claims']['claim.' + key]['status'], status)

    def test_only_explicit_observation_executes(self):
        self.assert_status(self.invoke(2), 'atomic', 'unconfirmed')
        marker = self.root / 'ran'
        self.assertFalse(marker.exists())
        self.assert_status(self.invoke(0, observe='passed'), 'atomic', 'observed')
        marker.unlink()
        self.assert_status(self.invoke(0, now=1059), 'atomic', 'observed')
        self.assertFalse(marker.exists())

    def test_time_and_environment_boundaries(self):
        self.invoke(0, observe='passed')
        for now in (999, 1060):
            self.assert_status(self.invoke(2, now=now), 'atomic', 'unconfirmed')
        report = self.invoke(2, sources={'hosted': self.evidence})
        self.assert_status(report, 'atomic', 'unconfirmed')

    def test_multiple_sources_expire_independently(self):
        del self.data['assumptions']['store.atomic']['max_age_seconds']
        hosted = {'hosted': self.hosted}
        both = {'local': self.evidence, **hosted}
        self.invoke(0, observe='passed')
        self.invoke(0, observe='passed', sources=hosted)
        self.assert_status(self.invoke(0, sources=both, now=1059), 'atomic', 'observed')
        report = self.invoke(2, sources=both, now=1060)
        self.assert_status(report, 'atomic', 'unconfirmed')
        sources = report['assumptions']['store.atomic']['sources']
        self.assertEqual(sources['local']['status'], 'unconfirmed')
        self.assertEqual(sources['hosted']['status'], 'observed')
        self.assertEqual(report['assumptions']['store.read']['sources']['hosted']['status'],
                         'unconfirmed')  # capped at 60 seconds
        self.assert_status(self.invoke(2, sources=hosted, now=1120), 'atomic', 'unconfirmed')

    def test_optional_absence_warns_and_never_substitutes_for_required(self):
        self.data['sources']['hosted']['refresh_hint'] = 'Ask CI to refresh'
        self.invoke(0, observe='passed')
        report = self.invoke(0)
        self.assert_status(report, 'atomic', 'observed')
        self.assertEqual({w['source'] for w in report['warnings']}, {'hosted'})
        self.assertEqual({w['suggestion'] for w in report['warnings']}, {'Ask CI to refresh'})
        self.assertEqual({tuple(w['claims']) for w in report['warnings']},
                         {('claim.atomic',), ('claim.read',)})
        self.assert_status(self.invoke(2, strict=True), 'atomic', 'unconfirmed')
        self.invoke(0, observe='passed', sources={'hosted': self.hosted})
        self.assert_status(self.invoke(2, sources={'hosted': self.hosted}), 'atomic', 'unconfirmed')

    def test_optional_expiry_change_and_outage_warn(self):
        both = {'local': self.evidence, 'hosted': self.hosted}
        self.invoke(0, observe='passed', sources={'hosted': self.hosted})
        self.invoke(0, observe='passed', now=1050)
        self.assertFalse(self.invoke(0, sources=both, now=1050)['warnings'])
        self.assertEqual(len(self.invoke(0, sources=both, now=1060)['warnings']), 2)
        self.data['assumptions']['store.atomic']['statement'] += ' after upgrade'
        self.invoke(0, observe='passed', now=1051)
        warning, = self.invoke(0, sources=both, now=1051)['warnings']
        self.assertEqual(warning['assumption'], 'store.atomic')
        self.invoke(2, observe='unavailable', sources={'hosted': self.hosted}, now=1052)
        self.assertEqual(len(self.invoke(0, sources=both, now=1052)['warnings']), 1)

    def test_bad_optional_policy_rejected(self):
        self.data['sources']['local']['optional'] = 'false'
        self.invoke(3)
        self.data['sources']['local']['optional'] = True
        self.invoke(3)

    def test_contradiction_wins_across_sources(self):
        self.invoke(0, observe='passed')
        self.invoke(1, observe='contradicted', sources={'hosted': self.hosted})
        conflict = self.invoke(1, sources={'local': self.evidence, 'hosted': self.hosted})
        self.assert_status(conflict, 'atomic', 'contradicted')
        self.assert_status(conflict, 'read', 'observed')
        sources = conflict['assumptions']['store.atomic']['sources']
        self.assertEqual(sources['local']['status'], 'observed')
        self.assertEqual(sources['hosted']['status'], 'contradicted')

    def test_only_dependent_claim_loses_support(self):
        report = self.invoke(1, observe='contradicted')
        self.assert_status(report, 'atomic', 'contradicted')
        self.assert_status(report, 'read', 'observed')
        expired = self.invoke(1, now=1060)
        self.assert_status(expired, 'atomic', 'contradicted')
        self.assert_status(expired, 'read', 'unconfirmed')
        self.assert_status(self.invoke(0, observe='passed', now=1061), 'atomic', 'observed')

    def test_all_dependencies_required(self):
        self.data['claims']['claim.read']['requires'].append('store.atomic')
        report = self.invoke(1, observe='contradicted')
        self.assertEqual(report['assumptions']['store.read']['status'], 'observed')
        self.assertEqual(report['claims']['claim.read']['status'], 'contradicted')

    def test_unavailable_does_not_mean_contradicted(self):
        report = self.invoke(2, observe='unavailable')
        self.assert_status(report, 'atomic', 'unconfirmed')
        self.assert_status(report, 'read', 'observed')

    def test_definition_and_observer_changes(self):
        self.invoke(0, observe='passed')
        self.data['assumptions']['store.atomic']['statement'] += ' differently'
        self.assert_status(self.invoke(2), 'atomic', 'unconfirmed')
        self.invoke(0, observe='passed', now=1001)
        self.probe.write_text(PROBE + '\n# new code\n')
        self.assert_status(self.invoke(2, now=1002), 'atomic', 'unconfirmed')

    def test_old_reply_cannot_refresh_expired_evidence(self):
        self.invoke(0, observe='passed')
        self.assert_status(self.invoke(2, observe='replay', now=1100), 'atomic', 'unconfirmed')
        self.assert_status(self.invoke(2, now=1101), 'atomic', 'unconfirmed')

    def test_malformed_reply_is_unconfirmed(self):
        self.assert_status(self.invoke(2, observe='bad-json'), 'atomic', 'unconfirmed')

    def test_extending_ttl_does_not_revive_evidence(self):
        del self.data['assumptions']['store.atomic']['max_age_seconds']
        self.invoke(0, observe='passed')
        self.data['sources']['local']['ttl_seconds'] = 600
        self.assert_status(self.invoke(2, now=1060), 'atomic', 'unconfirmed')

    def test_unavailability_preserves_counterexample(self):
        self.invoke(1, observe='contradicted')
        report = self.invoke(1, observe='unavailable', now=1001)
        self.assert_status(report, 'atomic', 'contradicted')

    def test_bad_manifest_never_runs_observer(self):
        claim = self.data['claims']['claim.atomic']
        for change in [dict(requires=['missing']), dict(anchor='ensures missing')]:
            with self.subTest(change=change):
                self.data['claims']['claim.atomic'] = {**claim, **change}
                self.invoke(3, observe='passed')
                self.assertFalse((self.root / 'ran').exists())


if __name__ == '__main__':
    unittest.main()
