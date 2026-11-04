"""Administrative inventory validation and generated permission boundaries."""
import importlib.util
import json
import unittest
import yaml

from ansible.errors import AnsibleFilterError
from test_vmauth_policy import ROLE, policy
from test_vmauth_routes import render, matches

spec = importlib.util.spec_from_file_location('admin', ROLE / 'filter_plugins/vmauth_admin.py')
admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)


class AdminTest(unittest.TestCase):
    def test_default_example_has_every_supported_permission(self):
        defaults = yaml.safe_load((ROLE/'defaults/main.yml').read_text())
        users = defaults['victoriametrics_cluster_vmauth_admin_users']
        self.assertEqual(len(users), 1)
        self.assertEqual(users[0]['username'], 'admin-vim')
        self.assertEqual(set(users[0]['permissions']), set(admin.OPERATIONS))
        self.assertEqual(defaults['victoriametrics_cluster_password_admin_vim'], 'CHANGE_ME')

    def test_all_and_scoped_routes(self):
        users = admin.admin_users([
            dict(username='admin-vim', password='full-admin-password', permissions=list(admin.OPERATIONS)),
            dict(username='reader', password='read-admin-password', permissions=['snapshots_read'], nodes=['node-a']),
        ], ['node-a', 'node-b'], ['gui'], ['gui-password-123'])
        rendered = render(victoriametrics_cluster_vmauth_compiled_admin_users=users,
                          groups={'victoriametrics_cluster': ['node-a', 'node-b']},
                          hostvars={'node-a': {}, 'node-b': {}})
        for node in ['node-a', 'node-b']:
            self.assertTrue(matches(rendered['admin-vim'], '/admin/vmstorage/'+node+'/snapshot/create'))
        self.assertTrue(matches(rendered['reader'], '/admin/vmstorage/node-a/snapshot/list'))
        for name in ['grafana', 'gui', 'diagnostics', 'reader']:
            self.assertFalse(matches(rendered[name], '/admin/vmstorage/node-b/snapshot/create'))
        for path in ['/admin/vmstorage/node-a/snapshot/delete_all', '/admin/vmagent/node-a/config',
                     '/admin/vmauth/node-a/-/reload', '/admin/vmselect/node-a/delete/1/prometheus/api/v1/admin/tsdb/delete_series',
                     '/admin/vmstorage/other/snapshot/create']:
            self.assertFalse(matches(rendered['admin-vim'], path))
        for route in rendered['admin-vim']['url_map']:
            self.assertIsInstance(route['url_prefix'], str)
            self.assertEqual(route['retry_status_codes'], [])
            self.assertFalse(route['discover_backend_ips'])
            self.assertIn('authKey=', route['url_prefix'])
            self.assertIn('Content-Type: application/octet-stream', route['headers'])
        self.assertNotIn('access_log', rendered['admin-vim'])
        rendered = render(victoriametrics_cluster_version='1.146.0',
                          victoriametrics_cluster_vmauth_compiled_admin_users=users,
                          groups={'victoriametrics_cluster': ['node-a', 'node-b']}, hostvars={'node-a':{}, 'node-b':{}})
        self.assertEqual(rendered['admin-vim']['access_log']['filters']['skip_status_codes'], [])

    def test_invalid_inventory_does_not_silently_grant_access(self):
        valid = dict(username='admin', password='administrator-password', permissions=['snapshots_read'])
        for change in [dict(permissions=['snapshots_reed']), dict(permissions=['snapshots_read']*2),
                       dict(permissions=[]), dict(nodes=['other']), dict(nodes=[]),
                       dict(username='gui'), dict(password='CHANGE_ME'), dict(password='gui-password-123'),
                       dict(permisisons=['snapshots_read']), dict(nodes='node-a')]:
            with self.subTest(change=change), self.assertRaises(AnsibleFilterError):
                admin.admin_users([dict(valid, **change)], ['node-a'], ['gui'], ['gui-password-123'])
        with self.assertRaises(AnsibleFilterError):
            admin.admin_users([valid, valid], ['node-a'], [], [])

    def test_backend_protection_validation_and_secret_redaction(self):
        keys = {k: 'key-' + k + '-1234567890' for k in admin.KEYS}
        valid = admin.validate_admin([], ['node-a'], [], [], 'dedicated-seed-123', keys, {})
        self.assertTrue(valid['valid'])
        self.assertFalse(admin.validate_admin([], ['node-a'], [], [], 'CHANGE_ME', keys, {})['valid'])
        self.assertFalse(admin.validate_admin([], ['node-a'], [], [], 'dedicated-seed-123', dict(keys, snapshot=' key-with-spaces-123 '), {})['valid'])
        self.assertFalse(admin.validate_admin([], ['node-a'], [], [], 'dedicated-seed-123', keys,
                                             {'vmstorage':['-snapshotAuthKey=override']})['valid'])
        report = policy.config_report({}, {'vmauth.yml': {'users': [dict(username='admin', password='private-password',
            url_map=[dict(url_prefix='http://node/path/?authKey=operation-key-123')])]}}, 'node-a')
        encoded = json.dumps(report)
        self.assertNotIn('operation-key-123', encoded)
        self.assertNotIn('private-password', encoded)
        self.assertIn('authKey=<redacted>', encoded)
