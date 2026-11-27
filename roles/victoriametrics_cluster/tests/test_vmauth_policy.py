"""Truth-table, validation, redaction and independent TLS rendering checks."""
import importlib.util
import itertools
import json
from pathlib import Path
import re
import unittest

from ansible.errors import AnsibleFilterError
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar
from ansible.plugins.loader import filter_loader
import yaml

ROLE = Path(__file__).resolve().parents[1]
filter_loader.add_directory(str(ROLE / 'filter_plugins'))
spec = importlib.util.spec_from_file_location('policy', ROLE / 'filter_plugins/vmauth_policy.py')
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


def examples():
    text = (ROLE.parents[1] / 'vmauth-access-policy-proposal.md').read_text()
    section = text.split('## 4. Примеры')[1].split('## 5.')[0]
    return [yaml.safe_load(s)['access'] for s in re.findall(r'```yaml\n(.*?)```', section, re.S)]


def allowed(access, name, job):
    def rule(r):
        parts = []
        if 'jobs' in r:
            parts.append(job in r['jobs'])
        if 'metrics' in r or 'metric_prefixes' in r:
            parts.append(name in r.get('metrics', []) or any(name.startswith(p) for p in r.get('metric_prefixes', [])))
        return (all if r['match'] == 'all' else any)(parts)
    def block(b):
        return (all if b['match'] == 'all' else any)(rule(r) for r in b['rules'])
    return ((access['mode'] != 'include' or block(access['include'])) and
            ('exclude' not in access or not block(access['exclude'])))


def selector_matches(selector, name, job):
    parts = re.findall(r'(job|__name__)(=~|!~|!=|=)("(?:[^"\\]|\\.)*")', selector)
    assert parts, selector
    for label, op, quoted in parts:
        value = name if label == '__name__' else job
        expected = json.loads(quoted)
        matches = bool(re.fullmatch(expected, value)) if '~' in op else value == expected
        if matches == op.startswith('!'):
            return False
    return True


class PolicyTest(unittest.TestCase):
    def test_documented_truth_tables(self):
        self.assertEqual(len(examples()), 14)
        names = ['up', 'node_cpu_seconds_total', 'node_cpu_guest_seconds_total',
                 'node_memory_MemAvailable_bytes', 'node_network_receive_bytes_total',
                 'node_disk_io_time_seconds_total', 'http_requests_total',
                 'http_request_duration_seconds_bucket', 'http_request_duration_seconds_sum',
                 'process_cpu_seconds_total', 'unrelated']
        for i, access in enumerate(examples()):
            compiled = policy.compile_access(access)
            for name, job in itertools.product(names, ['', 'node-exporter', 'payments-api', 'a', 'b']):
                with self.subTest(example=i+1, name=name, job=job):
                    actual = not compiled or any(selector_matches(s, name, job) for s in compiled)
                    self.assertEqual(actual, allowed(access, name, job))

    def test_reject_invalid_and_unknown_fields(self):
        invalid = [
            {'mode': 'al'}, {'mode': 'include'}, {'mode': 'exclude'},
            {'mode': 'all', 'exclude': {}}, {'mode': 'include', 'exlude': {}},
        ]
        for rule in [{'match': 'all', 'metrcs': ['up']}, {'match': 'and', 'metrics': ['up']},
                     {'match': 'all', 'jobs': 'node'}, {'match': 'all', 'jobs': []},
                     {'match': 'all'}, {'match': 'all', 'metric_prefixes': ['node_*']},
                     {'match': 'all', 'metrics': ['up"}']}, {'match': 'all', 'jobs': [True]}]:
            invalid.append({'mode': 'include', 'include': {'match': 'any', 'rules': [rule]}})
        for access in invalid:
            with self.subTest(access=access), self.assertRaises(AnsibleFilterError):
                policy.compile_access(access)

    def test_branch_limit_and_contradiction(self):
        rules = [{'match': 'any', 'jobs': [str(i)], 'metrics': ['metric'+str(i)]} for i in range(7)]
        with self.assertRaises(AnsibleFilterError):
            policy.compile_access({'mode': 'include', 'include': {'match': 'all', 'rules': rules}})
        self.assertEqual(policy.compile_access(examples()[-1]), ['{__name__="up",__name__!="up"}'])

    def test_literal_escaping_and_user_validation(self):
        rule = {'match': 'all', 'jobs': ['a.b', 'c|d', 'x-y', '"}'], 'metrics': ['up']}
        access = {'mode': 'include', 'include': {'match': 'all', 'rules': [rule]}}
        for job in rule['jobs'] + ['axb', 'c', 'd']:
            self.assertEqual(selector_matches(policy.compile_access(access)[0], 'up', job), job in rule['jobs'])
        user = dict(username='team', password='test-secret-123', access=access)
        self.assertIn('extra_filters%5B%5D=', policy.compile_users([user], ['grafana'])[0]['query'])
        for users in [[user, user], [dict(user, username='grafana')], [dict(user, password='short')],
                      [dict(user, extra='typo')]]:
            with self.assertRaises(AnsibleFilterError):
                policy.compile_users(users, ['grafana'])

    def test_metadata_is_opt_in_and_keeps_series_filters(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        user = dict(username='team', password='test-team-secret', access=examples()[3])
        configs = []
        for options in ({}, {'allow_metadata': False}, {'allow_metadata': True}):
            compiled = policy.compile_users([dict(user, **options)], ['grafana'])
            variables = dict(defaults, ansible_managed='test', inventory_hostname='node-a',
                             groups={'victoriametrics_cluster': ['node-a']}, hostvars={'node-a': {}},
                             victoriametrics_cluster_vmauth_compiled_users=compiled)
            templar = Templar(loader=DataLoader(), variables=variables)
            auth = yaml.safe_load(templar.template((ROLE / 'templates/vmauth.yml.j2').read_text()))
            configs.append(next(u['url_map'] for u in auth['users'] if u['username'] == 'team'))
        self.assertEqual(configs[0], configs[1])
        self.assertEqual(len(configs[0]), 1)
        self.assertIn('extra_filters=', configs[0][0]['url_prefix'][0])
        self.assertNotIn('/api/v1/metadata', configs[0][0]['src_paths'])
        expected_route = dict(configs[0][0], src_paths=configs[0][0]['src_paths'] + ['/api/v1/metadata'])
        self.assertEqual(configs[2], [expected_route])
        with self.assertRaisesRegex(AnsibleFilterError, 'allow_metadata'):
            policy.compile_users([dict(user, allow_metadata='false')], ['grafana'])

    def test_report_detects_secret_only_and_user_removal(self):
        old = {'vmauth.yml': {'users': [dict(username='team', password='old-secret', headers=['Authorization: Basic abc'])]}}
        new = {'vmauth.yml': {'users': [dict(username='team', password='new-secret', headers=['Authorization: Basic def'])]}}
        report = policy.config_report(old, new, 'node')
        self.assertEqual(len(report['changes']), 2)
        self.assertNotIn('secret', json.dumps(report))
        self.assertNotIn('Basic ', json.dumps(report))
        report = policy.config_report(old, {'vmauth.yml': {'users': []}}, 'node')
        self.assertEqual(report['changes'][0]['operation'], 'remove')
        self.assertIn('<redacted>', json.dumps(report))
        self.assertFalse(policy.config_report(old, old, 'node')['changed'])
        report = policy.config_report({}, {'vmauth.env': '-password="space secret" -token=tokenvalue',
                                          'vmauth.yml': {'url_prefix': 'http://user:pass@server/'}}, 'node')
        self.assertNotIn('space secret', json.dumps(report))
        self.assertNotIn('tokenvalue', json.dumps(report))
        self.assertNotIn('user:pass', json.dumps(report))

    def test_four_independent_tls_modes(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        for external, internal in itertools.product([False, True], repeat=2):
            variables = dict(defaults, inventory_hostname='node-a', inventory_hostname_short='node-a',
                groups={'victoriametrics_cluster': ['node-a']}, hostvars={'node-a': {'ansible_host':'10.0.0.11'}},
                ansible_managed='test', victoriametrics_cluster_vmauth_tls_enabled=external,
                victoriametrics_cluster_internal_http_tls_enabled=internal,
                victoriametrics_cluster_vmauth_compiled_users=policy.compile_users([
                    dict(username='team', password='test-team-secret', access=examples()[3])], ['grafana']))
            t = Templar(loader=DataLoader(), variables=variables)
            auth = yaml.safe_load(t.template((ROLE / 'templates/vmauth.yml.j2').read_text()))
            for user in auth['users']:
                self.assertEqual('tls_ca_file' in user, internal)
                for mapping in user.get('url_map', [user]):
                    urls = mapping['url_prefix']
                    if isinstance(urls, str): urls = [urls]
                    for url in urls:
                        self.assertTrue(url.startswith('https://node-a:' if internal else 'http://10.0.0.11:'))
            for item in defaults['victoriametrics_cluster_components']:
                t.available_variables = dict(variables, item=item)
                env = t.template((ROLE / 'templates/component.env.j2').read_text())
                self.assertEqual(' -tls ' in env, external if item == 'vmauth' else internal)
                self.assertNotIn('-cluster.tls', env)
            t.available_variables = variables
            scrape = yaml.safe_load(t.template((ROLE / 'templates/vmagent-promscrape.yml.j2').read_text()))['scrape_configs']
            self.assertTrue(all(j['scheme'] == ('https' if internal else 'http') for j in scrape[:5]))
            self.assertEqual(scrape[5]['scheme'], 'https' if external else 'http')


if __name__ == '__main__':
    unittest.main()
