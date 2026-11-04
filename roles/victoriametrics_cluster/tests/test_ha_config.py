"""Render both deployment modes; verify HA identity, routing and interval policy."""
import os
from pathlib import Path
import tempfile
import unittest
import yaml

ROLE = Path(__file__).resolve().parents[1]
PROJECT = ROLE.parents[1]
TEMP = tempfile.TemporaryDirectory(prefix='.vm-ha-test-', dir=str(PROJECT))
os.environ['ANSIBLE_LOCAL_TEMP'] = TEMP.name
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar


class HAConfigTest(unittest.TestCase):
    def test_rendered_deployments(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        self.assertTrue(defaults['victoriametrics_cluster_diagnostics_enabled'])
        self.assertEqual(defaults['victoriametrics_cluster_dedup_min_scrape_interval'], '15s')
        self.assertEqual(defaults['victoriametrics_cluster_vmagent_scrape_interval'], '15s')
        self.assertEqual(defaults['victoriametrics_cluster_vmalert_evaluation_interval'], '15s')
        for mode in ['ha', 'single_host']:
            hosts = ['node-a', 'node-b', 'node-c'] if mode == 'ha' else ['node-a']
            hostvars = {h: {'ansible_host': '10.0.0.' + str(11 + i)} for i,h in enumerate(hosts)}
            hostvars['node-a']['victoriametrics_cluster_node_address'] = 'backend-a'
            for diagnostics in [True, False]:
                for tls in [True, False]:
                    with self.subTest(mode=mode, diagnostics=diagnostics, tls=tls):
                        common = []
                        for host in hosts:
                            variables = dict(defaults, inventory_hostname=host, inventory_hostname_short=host,
                                groups={'victoriametrics_cluster': hosts}, hostvars=hostvars,
                                ansible_managed='test', victoriametrics_cluster_mode=mode,
                                victoriametrics_cluster_diagnostics_enabled=diagnostics,
                                victoriametrics_cluster_https=tls,
                                victoriametrics_cluster_password_backend='test-backend-secret')
                            t = Templar(loader=DataLoader(), variables=variables)
                            config = yaml.safe_load(t.template((ROLE/'templates/vmagent-promscrape.yml.j2').read_text()))
                            jobs = config['scrape_configs']
                            shared = jobs[:5]
                            self.assertEqual(config['global']['scrape_interval'], '15s')
                            self.assertEqual({j['job_name'] for j in shared}, {'vmstorage','vminsert','vmselect','vmagent','vmalert'})
                            for job in shared:
                                self.assertIn('password_file', job['basic_auth'])
                                targets = job['static_configs']
                                self.assertEqual({x['labels']['node'] for x in targets}, set(hosts))
                                self.assertEqual(len({x['labels']['instance'] for x in targets}), len(hosts))
                                for target in targets:
                                    node = target['labels']['node']
                                    address = target['targets'][0]
                                    self.assertFalse(address.startswith('127.'))
                                    self.assertTrue(address.startswith('backend-a:' if node=='node-a' else hostvars[node]['ansible_host']+':'))
                                    prefix = '/diag/'+job['job_name']+'/'+node if diagnostics else ('/'+job['job_name'] if job['job_name'] in ['vmagent','vmalert'] else '')
                                    self.assertEqual(target['labels']['__metrics_path__'], prefix+'/metrics')
                            common.append(shared)
                            local = jobs[5]
                            self.assertEqual(local['job_name'], 'vmauth/'+host)
                            self.assertEqual(local['static_configs'][0]['targets'], ['127.0.0.1:8426'])
                            self.assertEqual(local['scheme'], 'https' if tls else 'http')
                            self.assertEqual('tls_config' in local, tls)
                            if tls:
                                self.assertEqual(local['tls_config']['server_name'], host)
                            for item in ['vmalert','vmstorage','vmselect','vmagent']:
                                t.available_variables = dict(variables,item=item)
                                env = t.template((ROLE/'templates/component.env.j2').read_text())
                                if item=='vmalert':
                                    self.assertIn('-evaluationInterval=15s', env)
                                    self.assertIn('-datasource.url='+('https://'+host if tls else 'http://127.0.0.1')+':8427 ', env)
                                elif item in ['vmselect','vmstorage']:
                                    self.assertIn('-dedup.minScrapeInterval=15s', env)
                                else:
                                    self.assertIn(':8427/api/v1/write ', env)
                            t.available_variables = variables
                            auth = yaml.safe_load(t.template((ROLE/'templates/vmauth.yml.j2').read_text()))
                            users={u['username']:u for u in auth['users']}
                            self.assertEqual('diagnostics' in users, diagnostics)
                            if diagnostics:
                                self.assertEqual(len(users['diagnostics']['url_map']),5*len(hosts))
                        self.assertTrue(all(c==common[0] for c in common))


if __name__ == '__main__':
    unittest.main()
