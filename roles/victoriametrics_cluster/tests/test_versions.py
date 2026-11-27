"""Check versionlock decisions using the actual Ansible task expressions."""
import itertools
import unittest

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar
from test_vmauth_policy import ROLE


class VersionTest(unittest.TestCase):
    def test_versionlock_package_matches_manager_used_by_all_commands(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        tasks = []
        for name in ('install.yml', 'clean.yml'):
            tasks.extend(yaml.safe_load((ROLE / 'tasks' / name).read_text()))
        commands = [
            task['ansible.builtin.command']['argv']
            for task in tasks
            if 'ansible.builtin.command' in task
            and task['ansible.builtin.command']['argv'][1] == 'versionlock'
        ]
        self.assertEqual(len(commands), 5)
        for manager, package in [
            ('dnf', 'python3-dnf-plugin-versionlock'),
            ('yum', 'yum-plugin-versionlock'),
        ]:
            templar = Templar(loader=DataLoader(), variables=dict(defaults, ansible_facts={'pkg_mgr': manager}))
            self.assertEqual(templar.template('{{ victoriametrics_cluster_versionlock_package }}'), package)
            for argv in commands:
                self.assertEqual(templar.template(argv[0]), manager)

    def test_versionlock_epochs_and_similar_package_names(self):
        tasks = yaml.safe_load((ROLE / 'tasks/install.yml').read_text())
        remove = next(t for t in tasks if 'Remove locks' in t['name'])['when'][-1]
        add = next(t for t in tasks if 'Lock the installed' in t['name'])['when'][-1]
        packages = ['victoria-metrics-cluster', 'victoria-metrics-cluster-utils']
        for target, installed, style in itertools.product(['1.130.0', '1.146.0'],
                                                         ['1.130.0', '1.146.0'], ['yum', 'dnf']):
            lines = [f'0:{p}-{installed}-1.*' if style == 'yum' else f'{p}-0:{installed}-1.*'
                     for p in packages]
            for package in packages:
                t = Templar(loader=DataLoader(), variables=dict(
                    item=package, victoriametrics_cluster_version=target,
                    victoriametrics_cluster_versionlock_list={'stdout_lines': lines},
                    victoriametrics_cluster_versionlock_installed={'stdout_lines': lines}))
                self.assertEqual(t.template('{{ ' + remove + ' }}'), target != installed)
                self.assertEqual(t.template('{{ ' + add + ' }}'), target != installed)
        # A utils lock must not be mistaken for a cluster package lock.
        t.available_variables = dict(item=packages[0], victoriametrics_cluster_version='1.146.0',
            victoriametrics_cluster_versionlock_installed={'stdout_lines': [lines[1]]})
        self.assertTrue(t.template('{{ ' + add + ' }}'))

    def test_binary_version_boundaries(self):
        tasks = yaml.safe_load((ROLE / 'tasks/version-check.yml').read_text())
        expression = tasks[1]['ansible.builtin.assert']['that'][0]
        for expected, actual in itertools.product(['1.130.0', '1.146.0'],
                                                  ['1.130.0', '1.146.0', '1.130.01', '1.146.0.1']):
            for field in ['stdout', 'stderr']:
                item = dict(stdout='', stderr='')
                item[field] = 'vmauth-20260619-123257-tags-v' + actual + '-0-gabcdef'
                t = Templar(loader=DataLoader(), variables=dict(
                    item=item, victoriametrics_cluster_version=expected))
                self.assertEqual(t.template('{{ ' + expression + ' }}'), expected == actual)
