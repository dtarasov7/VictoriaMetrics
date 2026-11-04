"""Real --tags vmauth apply/idempotence/atomic-rejection test in a Docker fixture.

The five other services are sentinel processes; their InvocationIDs and files must
not change. Actual cluster/data-path behavior is exercised by Molecule separately.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import uuid

import yaml

ROLE = Path(__file__).resolve().parents[1]
WORK = ROLE.parents[1] / '.checks'
spec = importlib.util.spec_from_file_location('admin', ROLE / 'filter_plugins/vmauth_admin.py')
admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)


class TaggedApplyTest(unittest.TestCase):
    def test_only_vmauth_changes_and_invalid_candidate_preserves_live_config(self):
        WORK.mkdir(exist_ok=True)
        name = 'vm-vmauth-tag-' + uuid.uuid4().hex[:8]
        with tempfile.TemporaryDirectory(prefix='vmauth-tag-', dir=WORK) as temp:
            root = Path(temp).resolve()

            def docker(*args, **kwargs):
                return subprocess.run(['docker', *args], check=True, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, **kwargs).stdout

            docker('run', '-d', '--name', name, '--privileged', '--cgroupns=host',
                   '--tmpfs', '/run', '--tmpfs', '/tmp', '-v', '/sys/fs/cgroup:/sys/fs/cgroup:rw',
                   os.environ.get('MOLECULE_IMAGE', 'geerlingguy/docker-rockylinux9-ansible:latest'),
                   '/usr/sbin/init')
            try:
                docker('cp', str(Path(os.environ.get('VM_TEST_BIN_DIR', WORK / 'vm-1.130/bin')) / 'vmauth-prod'), name+':/usr/bin/vmauth')
                docker('exec', '-i', name, '/bin/bash', '-s', input='''set -eu
useradd --system victoriametrics
mkdir -p /etc/victoriametrics /srv/victoriametrics /var/log/victoriametrics
for component in vmstorage vminsert vmselect vmagent vmalert; do
  echo sentinel > /etc/victoriametrics/$component.env
  cat > /etc/systemd/system/$component.service <<EOF
[Service]
ExecStart=/usr/bin/sleep infinity
EOF
done
systemctl daemon-reload
systemctl start vmstorage vminsert vmselect vmagent vmalert
''')
                inventory = root / 'inventory.yml'
                inventory.write_text(yaml.safe_dump({'all': {'children': {'victoriametrics_cluster': {
                    'vars': {'victoriametrics_cluster_version': os.environ.get('VM_TEST_VERSION', '1.130.0')},
                    'hosts': {'tag-node': {'ansible_connection': 'community.docker.docker',
                                          'ansible_host': name, 'ansible_python_interpreter': '/usr/bin/python3'}}}}}}))
                env = dict(os.environ, ANSIBLE_ROLES_PATH=str(ROLE.parent),
                           ANSIBLE_LOCAL_TEMP=str(root / 'local-tmp'), ANSIBLE_REMOTE_TEMP='/tmp/.ansible/tmp',
                           ANSIBLE_HOME=str(root / 'ansible-home'))

                def snapshot():
                    return docker('exec', '-i', name, '/bin/bash', '-s', input='''set -eu
for component in vmstorage vminsert vmselect vmagent vmalert; do
  systemctl show "$component" --property=InvocationID --value
  sha256sum "/etc/victoriametrics/$component.env" "/etc/systemd/system/$component.service"
done
''')

                def play(*extra):
                    return subprocess.run(['ansible-playbook', '-i', str(inventory),
                        str(ROLE / 'tests/playbooks/vmauth-only.yml'), '--tags', 'vmauth', '-e', '{"victoriametrics_cluster_vmauth_admin_users": []}', *extra],
                        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

                before = snapshot()
                result = play('-e', '{"victoriametrics_cluster_vmauth_admin_users": [{"username": "test-admin", "password": "test-admin-secret", "permissions": ["snapshots_read"]}]}')
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(snapshot(), before)
                # Seed files representing a prior full deployment; backend processes remain sentinels.
                keys = {key: hashlib.sha256(('molecule-admin-api-seed:'+key).encode()).hexdigest()
                        for key in admin.KEYS}
                fixture = {('/etc/victoriametrics/admin-'+key+'-authkey'): value+'\n' for key,value in keys.items()}
                fixture.update({('/etc/victoriametrics/'+component+'.env'): 'sentinel '+admin.auth_flags(component, '/etc/victoriametrics')+'\n'
                                for component in admin.FLAGS})
                docker('exec', '-i', name, 'python3', '-c',
                       'import sys,json,pathlib; [pathlib.Path(k).write_text(v) for k,v in json.load(sys.stdin).items()]',
                       input=json.dumps(fixture))
                before = snapshot()
                result = play('-e', '{"victoriametrics_cluster_vmauth_admin_users": []}')
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(docker('exec', name, 'systemctl', 'is-active', 'vmauth').strip(), 'active')
                self.assertEqual(snapshot(), before)
                result = play('-e', '{"victoriametrics_cluster_vmauth_admin_users": []}')
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn('changed=0', result.stdout)
                auth = yaml.safe_load(docker('exec', name, 'cat', '/etc/victoriametrics/vmauth.yml'))
                users = {u['username']: u for u in auth['users']}
                self.assertIn('gui', users)
                self.assertEqual('access_log' in users['gui'], os.environ.get('VM_TEST_VERSION') == '1.146.0')
                self.assertEqual(docker('exec', name, 'sh', '-c', 'test ! -e /etc/victoriametrics/vmalert/rules/alerts/vmauth-auth-errors.rules && echo absent').strip(), 'absent')
                admin_override = '{"victoriametrics_cluster_vmauth_admin_users": [{"username": "admin-vim", "password": "molecule-admin-vim-password", "permissions": ["snapshots_read"]}]}'
                result = play('-e', admin_override)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(snapshot(), before)
                result = play('-e', admin_override)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn('changed=0', result.stdout)
                result = play('-e', admin_override, '-e', 'victoriametrics_cluster_password_admin_api=changed-operation-seed')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Run the full role', result.stdout)
                self.assertEqual(snapshot(), before)
                live = docker('exec', name, 'sha256sum', '/etc/victoriametrics/vmauth.yml')
                result = play('-e', 'victoriametrics_cluster_node_address=[invalid')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Validate candidate and atomically deploy', result.stdout)
                self.assertEqual(docker('exec', name, 'sha256sum', '/etc/victoriametrics/vmauth.yml'), live)
                self.assertEqual(snapshot(), before)
                # A version mismatch must fail before changing live configuration.
                mismatch = '1.146.0' if os.environ.get('VM_TEST_VERSION', '1.130.0') == '1.130.0' else '1.130.0'
                result = play('-e', 'victoriametrics_cluster_version=' + mismatch)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Verify installed OSS binaries match inventory', result.stdout)
                self.assertEqual(docker('exec', name, 'sha256sum', '/etc/victoriametrics/vmauth.yml'), live)
                self.assertEqual(snapshot(), before)
                for invalid in ['1.148.0', '1.146', '']:
                    result = play('-e', 'victoriametrics_cluster_version=' + invalid)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('Validate the requested product version', result.stdout)
            finally:
                docker('rm', '-f', name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
