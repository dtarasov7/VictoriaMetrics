"""Permission boundaries and opt-in access logging for built-in accounts."""
import re
import unittest

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar
from test_vmauth_policy import ROLE


def render(**overrides):
    variables = dict(yaml.safe_load((ROLE/'defaults/main.yml').read_text()),
        inventory_hostname='node-a', inventory_hostname_short='node-a',
        groups={'victoriametrics_cluster':['node-a']}, hostvars={'node-a':{}},
        ansible_managed='test')
    variables.update(overrides)
    text = Templar(loader=DataLoader(), variables=variables).template((ROLE/'templates/vmauth.yml.j2').read_text())
    return {u['username']: u for u in yaml.safe_load(text)['users']}


def matches(user, path):
    return any(re.fullmatch(pattern, path) for route in user['url_map'] for pattern in route['src_paths'])


class RouteTest(unittest.TestCase):
    def test_thinning_is_opt_in_and_only_routes_remote_write(self):
        original = render()
        self.assertNotIn('prometheus-thinned', original)
        users = render(
            victoriametrics_cluster_vmagent_thinning_enabled=True,
            groups={'victoriametrics_cluster': ['node-c', 'node-a', 'node-b']},
            hostvars={'node-a': {}, 'node-b': {'victoriametrics_cluster_vmagent_thinning_http_port': 8431},
                      'node-c': {}},
            victoriametrics_cluster_internal_http_tls_enabled=True,
        )
        account = users['prometheus-thinned']
        route, = account['url_map']
        self.assertEqual(route['load_balancing_policy'], 'first_available')
        self.assertEqual(route['url_prefix'], [
            'https://node-a:8430/', 'https://node-b:8431/', 'https://node-c:8430/',
        ])
        self.assertTrue(matches(account, '/api/v1/write'))
        for path in ['/api/v1/query', '/metrics', '/api/v1/import/prometheus', '/-/reload']:
            self.assertFalse(matches(account, path), path)
        self.assertNotIn('url_prefix', account)
        self.assertTrue(all('/insert/' in url for url in users['prometheus']['url_prefix']))

    def test_readers_cannot_reach_gui_or_service_operations(self):
        users = render(victoriametrics_cluster_vmauth_gui_enabled=True)
        for path in ['/api/v1/query', '/api/v1/query_range', '/api/v1/series', '/api/v1/labels',
                     '/api/v1/label/job/values', '/api/v1/metadata', '/api/v1/status/buildinfo']:
            self.assertTrue(matches(users['grafana'], path), path)
        for name in ['grafana','gui','diagnostics']:
            for path in ['/api/v1/admin/tsdb/delete_series', '/-/reload', '/config',
                         '/debug/pprof/profile', '/api/v1/export', '/api/v1/write',
                         '/diag/vmstorage/node-a/snapshot/create',
                         '/diag/vmstorage/node-a/internal/force_merge',
                         '/diag/vmagent/node-a/-/reload', '/diag/vmagent/node-a/config',
                         '/diag/vmalert/node-a/debug/pprof/profile']:
                self.assertFalse(matches(users[name], path), (name, path))
        for path in ['/vmui/', '/vmagent/', '/vmalert/', '/api/v1/status/tsdb']:
            self.assertFalse(matches(users['grafana'], path), path)
        for component in ['vmstorage','vminsert','vmselect','vmagent','vmalert']:
            self.assertTrue(matches(users['diagnostics'], f'/diag/{component}/node-a/metrics'))
            self.assertFalse(matches(users['diagnostics'], f'/diag/{component}/other-node/metrics'))

    def test_gui_can_be_disabled_independently_of_diagnostics(self):
        self.assertIn('gui', render())
        self.assertNotIn('gui', render(victoriametrics_cluster_vmauth_gui_enabled=False))
        users = render(victoriametrics_cluster_vmauth_gui_enabled=True,
                       victoriametrics_cluster_diagnostics_enabled=False)
        self.assertNotIn('diagnostics', users)
        for path in ['/vmui/', '/vmagent/targets', '/vmalert/vmalert/groups']:
            self.assertTrue(matches(users['gui'], path), path)

    def test_access_log_is_opt_in_per_account(self):
        for version in ['1.130.0', '1.146.0']:
            self.assertTrue(all('access_log' not in u for u in render(victoriametrics_cluster_version=version).values()))
        users = render(victoriametrics_cluster_version='1.146.0',
                       victoriametrics_cluster_vmauth_gui_enabled=True,
                       victoriametrics_cluster_vmauth_access_log_users=['diagnostics','gui'],
                       victoriametrics_cluster_vmauth_access_log_skip_status_codes=[200,204])
        self.assertEqual({name for name,u in users.items() if 'access_log' in u}, {'diagnostics','gui'})
        self.assertEqual(users['gui']['access_log']['filters']['skip_status_codes'], [200,204])
