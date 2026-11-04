"""Exercise real Ansible dry runs and prove managed files remain unchanged."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar
from test_vmauth_policy import ROLE


class DryRunTest(unittest.TestCase):
    def test_preview_added_removed_changed_and_no_remote_mutation(self):
        work = ROLE.parents[1] / '.checks'
        work.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='ansible-vmauth-dry-', dir=work) as temp:
            root = Path(temp).resolve()
            config = root / 'remote-config'
            units = root / 'remote-units'
            config.mkdir()
            units.mkdir()
            variables = dict(
                victoriametrics_cluster_version=os.environ.get('VM_TEST_VERSION', '1.130.0'),
                victoriametrics_cluster_mode='single_host',
                victoriametrics_cluster_password_gui='test-gui-secret',
                victoriametrics_cluster_password_admin_vim='test-admin-vim-secret',
                victoriametrics_cluster_password_admin_api='test-admin-api-seed',
                victoriametrics_cluster_vmauth_access_log_users=['diagnostics','gui','new-team'] if os.environ.get('VM_TEST_VERSION') == '1.146.0' else [],
                victoriametrics_cluster_password_grafana='test-grafana-secret',
                victoriametrics_cluster_password_prometheus='test-prometheus-secret',
                victoriametrics_cluster_password_vmalert='test-vmalert-secret',
                victoriametrics_cluster_password_diagnostics='test-diagnostics-secret',
                victoriametrics_cluster_password_backend='test-backend-secret',
                victoriametrics_cluster_vmauth_dry=True,
                victoriametrics_cluster_config_dir=str(config),
                victoriametrics_cluster_systemd_dir=str(units),
                victoriametrics_cluster_vmauth_read_users=[dict(
                    username='new-team', password='test-team-secret', access={'mode':'all'})])
            defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
            t = Templar(loader=DataLoader(), variables=dict(defaults, **variables,
                inventory_hostname='dry-node', inventory_hostname_short='dry-node',
                groups={'victoriametrics_cluster':['dry-node']}, hostvars={'dry-node':{}},
                item='vmauth', ansible_managed='Ansible managed'))
            auth = yaml.safe_load(t.template((ROLE / 'templates/vmauth.yml.j2').read_text()))
            # Current config has one removed account and a changed built-in password.
            auth['users'].append(dict(username='old-team', password='removed-password', url_prefix='http://old/'))
            auth['users'][1]['password'] = 'original-password'
            auth['users'].append(dict(username='admin-vim', password='old-admin-password',
                url_map=[dict(src_paths=['/old/admin/route'], url_prefix='http://old/?authKey=old-operation-key')]))
            (config / 'vmauth.yml').write_text(yaml.safe_dump(auth))
            (config / 'vmauth.env').write_text(t.template((ROLE / 'templates/component.env.j2').read_text()))
            (units / 'vmauth.service').write_text(t.template((ROLE / 'templates/component.service.j2').read_text()))
            inventory = root / 'inventory.yml'
            inventory.write_text(yaml.safe_dump({'all':{'children':{'victoriametrics_cluster':{
                'hosts':{'dry-node':{'ansible_connection':'local'}}, 'vars':variables}}}}))
            play = root / 'play.yml'
            play.write_text(yaml.safe_dump([dict(hosts='victoriametrics_cluster', gather_facts=False,
                                                 roles=['victoriametrics_cluster'])]))
            env = dict(os.environ, ANSIBLE_ROLES_PATH=str(ROLE.parent),
                       ANSIBLE_LOCAL_TEMP=str(root / 'local-tmp'), ANSIBLE_REMOTE_TEMP=str(root / 'remote-tmp'),
                       ANSIBLE_HOME=str(root / 'ansible-home'))

            def snapshot():
                return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                        for directory in (config, units) for p in directory.rglob('*') if p.is_file()}

            before = snapshot()
            for flags in ([], ['--tags','vmauth'], ['--tags','vmauth','--check']):
                result = subprocess.run(['ansible-playbook','-i',str(inventory),str(play)] + flags,
                                        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(snapshot(), before)
                report = json.loads((root / 'vmauth-dry/dry-node.json').read_text())
                self.assertFalse(report['applied'])
                changes = report['changes']
                self.assertEqual({c['operation'] for c in changes}, {'add','remove','change'})
                self.assertTrue(any(c['path'][-1] == 'old-team' and c['operation']=='remove' for c in changes))
                self.assertTrue(any(c['path'][-1] == 'new-team' and c['operation']=='add' for c in changes))
                self.assertTrue(any('admin-vim' in c['path'] and c['operation']=='change' for c in changes))
                self.assertNotIn('old-operation-key', json.dumps(report))
                self.assertNotIn('old-admin-password', json.dumps(report))
                self.assertNotIn('secret', json.dumps(report))
                self.assertNotIn('original-password', json.dumps(report))
                self.assertNotIn('removed-password', json.dumps(report))
                self.assertEqual((root / 'vmauth-dry/dry-node.json').stat().st_mode & 0o777, 0o600)

            # Preview certificate updates without writing certificates on the managed host.
            ssl_dir = config / 'ssl'
            ssl_dir.mkdir()
            for name in ['root.cer', 'dry-node.cer', 'dry-node.key']:
                (ssl_dir / name).write_text('old-content\n')
            variables['victoriametrics_cluster_vmauth_tls_enabled'] = True
            variables['victoriametrics_cluster_certificate_items'] = [
                dict(name='root.cer', content='old-content'),
                dict(name='dry-node.cer', content='old-content'),
                dict(name='dry-node.key', content='new-private-key'),
                dict(name='new.cer', content='new-certificate')]
            inventory.write_text(yaml.safe_dump({'all':{'children':{'victoriametrics_cluster':{
                'hosts':{'dry-node':{'ansible_connection':'local'}}, 'vars':variables}}}}))
            before = snapshot()
            result = subprocess.run(['ansible-playbook','-i',str(inventory),str(play),'--tags','vmauth'],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(snapshot(), before)
            report = json.loads((root / 'vmauth-dry/dry-node.json').read_text())
            cert_changes = [c for c in report['changes'] if c['path'][0] == 'certificates']
            self.assertEqual(len(cert_changes), 2, cert_changes)
            self.assertEqual({c['operation'] for c in cert_changes}, {'add', 'change'})
            self.assertNotIn('new-private-key', json.dumps(report))
            report_path = root / 'vmauth-dry/dry-node.json'
            # Removing all administrative accounts is visible without touching remote files.
            inventory.write_text(yaml.safe_dump({'all':{'children':{'victoriametrics_cluster':{
                'hosts':{'dry-node':{'ansible_connection':'local'}},
                'vars':dict(variables, victoriametrics_cluster_vmauth_admin_users=[])}}}}))
            result = subprocess.run(['ansible-playbook','-i',str(inventory),str(play),'--tags','vmauth'],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(snapshot(), before)
            report = json.loads(report_path.read_text())
            self.assertTrue(any(c['path'][-1] == 'admin-vim' and c['operation']=='remove' for c in report['changes']))
            previous_report = report_path.read_bytes()
            invalid_settings = [
                dict(victoriametrics_cluster_vmauth_admin_users=[dict(username='admin-vim', password='valid-admin-password', permissions=['snapshot_reed'])]),
                dict(victoriametrics_cluster_password_admin_api='CHANGE_ME'),
                dict(victoriametrics_cluster_vmauth_extra_args=['-mergeQueryArgs=authKey']),
                dict(victoriametrics_cluster_version='1.130.0', victoriametrics_cluster_vmauth_access_log_users=['diagnostics']),
                dict(victoriametrics_cluster_version='1.146.0', victoriametrics_cluster_vmauth_access_log_users=['unknown']),
                dict(victoriametrics_cluster_version='1.146.0', victoriametrics_cluster_vmauth_access_log_users=['gui','gui']),
                dict(victoriametrics_cluster_version='1.146.0', victoriametrics_cluster_vmauth_gui_enabled=False,
                     victoriametrics_cluster_vmauth_access_log_users=['gui']),
                dict(victoriametrics_cluster_vmauth_access_log_skip_status_codes=['200']),
                dict(victoriametrics_cluster_vmauth_auth_errors_alert_window='0m')]
            for overrides in invalid_settings:
                inventory.write_text(yaml.safe_dump({'all':{'children':{'victoriametrics_cluster':{
                    'hosts':{'dry-node':{'ansible_connection':'local'}}, 'vars':dict(variables, **overrides)}}}}))
                result = subprocess.run(['ansible-playbook','-i',str(inventory),str(play),'--tags','vmauth'],
                                        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertEqual(snapshot(), before)
                self.assertEqual(report_path.read_bytes(), previous_report)



if __name__ == '__main__':
    unittest.main(verbosity=2)
