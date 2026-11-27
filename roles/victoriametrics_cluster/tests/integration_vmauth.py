"""Run against real 1.130.0 or 1.146.0 binaries. Set VM_TEST_BIN_DIR, then execute this file.

Uses ephemeral ports and a workspace-local temporary data directory. No systemd.
"""
import importlib.util
import base64
import itertools
import json
import os
import re
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import time
import unittest
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar
from test_vmauth_policy import ROLE, policy, examples, allowed

BIN = Path(os.environ.get('VM_TEST_BIN_DIR', ROLE.parents[1] / '.checks/vm-1.130/bin')).resolve()
spec = importlib.util.spec_from_file_location('admin', ROLE / 'filter_plugins/vmauth_admin.py')
admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)

WORK = ROLE.parents[1] / '.checks'
SSL_CONTEXT = None


def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def request(url, args=(), data=None, username=None, content_type=None):
    if args:
        url += '?' + urlencode(args)
    headers = {}
    if username:
        headers['Authorization'] = 'Basic ' + base64.b64encode((username+':test-password-123').encode()).decode()
    if content_type:
        headers['Content-Type'] = content_type
    try:
        with urlopen(Request(url, data=data, headers=headers), timeout=10, context=SSL_CONTEXT) as res:
            body = res.read()
            return res.status, json.loads(body) if body else None
    except HTTPError as exc:
        return exc.code, exc.read().decode()


class RealVmauthTest(unittest.TestCase):
    def setUp(self):
        WORK.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='vmauth-integration-', dir=WORK)
        self.root = Path(self.temp.name)
        self.external_tls = os.environ.get('VM_TEST_EXTERNAL_TLS', 'false') == 'true'
        self.internal_tls = os.environ.get('VM_TEST_INTERNAL_TLS', 'false') == 'true'
        self.server_tls_args = []
        self.admin_keys = {key: 'operation-key-' + key + '-123456' for key in admin.KEYS}
        for key, value in self.admin_keys.items():
            (self.root / ('admin-' + key + '-authkey')).write_text(value + '\n')
        global SSL_CONTEXT
        SSL_CONTEXT = None
        if self.external_tls or self.internal_tls:
            subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                '-keyout', str(self.root/'node-a.key'), '-out', str(self.root/'node-a.cer'),
                '-days', '2', '-subj', '/CN=node-a', '-addext', 'subjectAltName=DNS:node-a,IP:127.0.0.1'],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            (self.root/'root.cer').write_bytes((self.root/'node-a.cer').read_bytes())
            SSL_CONTEXT = ssl.create_default_context(cafile=str(self.root/'root.cer'))
            self.server_tls_args = ['-tls', f'-tlsCertFile={self.root}/node-a.cer', f'-tlsKeyFile={self.root}/node-a.key']
        self.backend_scheme = 'https' if self.internal_tls else 'http'
        self.processes = []
        self.logs = []
        self.ports = {n: port() for n in ['storage', 'insert-rpc', 'select-rpc', 'insert', 'select', 'auth', 'auth-internal', 'agent', 'alert']}
        self.addCleanup(self.cleanup)
        self.start('vmstorage', [f'-httpListenAddr=127.0.0.1:{self.ports["storage"]}',
            f'-vminsertAddr=127.0.0.1:{self.ports["insert-rpc"]}', f'-vmselectAddr=127.0.0.1:{self.ports["select-rpc"]}',
            f'-storageDataPath={self.root}/data', '-retentionPeriod=1', '-http.pathPrefix=/diag/vmstorage/node-a'])
        self.start('vminsert', [f'-httpListenAddr=127.0.0.1:{self.ports["insert"]}',
            f'-storageNode=127.0.0.1:{self.ports["insert-rpc"]}', '-http.pathPrefix=/diag/vminsert/node-a'])
        self.start('vmselect', [f'-httpListenAddr=127.0.0.1:{self.ports["select"]}',
            f'-storageNode=127.0.0.1:{self.ports["select-rpc"]}', f'-cacheDataPath={self.root}/cache',
            '-http.pathPrefix=/diag/vmselect/node-a'])
        (self.root / 'scrape.yml').write_text('scrape_configs: []\n')
        (self.root / 'rules.yml').write_text('groups: []\n')
        self.start('vmagent', [f'-httpListenAddr=127.0.0.1:{self.ports["agent"]}',
            '-http.pathPrefix=/diag/vmagent/node-a', f'-promscrape.config={self.root}/scrape.yml',
            f'-remoteWrite.url={self.backend_scheme}://127.0.0.1:{self.ports["insert"]}/diag/vminsert/node-a/insert/0/prometheus/api/v1/write',
            f'-remoteWrite.tmpDataPath={self.root}/agent-data', '-remoteWrite.tlsInsecureSkipVerify'])
        self.start('vmalert', [f'-httpListenAddr=127.0.0.1:{self.ports["alert"]}',
            '-http.pathPrefix=/diag/vmalert/node-a', f'-rule={self.root}/rules.yml',
            f'-datasource.url={self.backend_scheme}://127.0.0.1:{self.ports["select"]}/diag/vmselect/node-a/select/0/prometheus',
            '-notifier.blackhole', '-datasource.tlsInsecureSkipVerify'])
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        users = [dict(username='example'+str(i+1), password='test-password-123', access=a) for i,a in enumerate(examples())]
        users.append(dict(username='metadata-reader', password='test-password-123', allow_metadata=True,
                          access={'mode': 'include', 'include': {'match': 'all', 'rules': [
                              {'match': 'all', 'jobs': ['node-exporter']}]}}))
        v = dict(defaults, victoriametrics_cluster_version=os.environ.get('VM_TEST_VERSION', '1.130.0'),
            inventory_hostname='node-a', inventory_hostname_short='node-a',
            groups={'victoriametrics_cluster':['node-a']}, hostvars={'node-a':{'ansible_host':'127.0.0.1','victoriametrics_cluster_node_address':'127.0.0.1'}},
            victoriametrics_cluster_vmauth_tls_enabled=self.external_tls,
            victoriametrics_cluster_internal_http_tls_enabled=self.internal_tls,
            victoriametrics_cluster_ssl_dir=str(self.root),
            victoriametrics_cluster_vmauth_gui_enabled=True,
            victoriametrics_cluster_password_gui='test-password-123',
            victoriametrics_cluster_password_grafana='test-password-123',
            victoriametrics_cluster_password_diagnostics='test-password-123',
            victoriametrics_cluster_vmstorage_http_port=self.ports['storage'],
            victoriametrics_cluster_vmagent_http_port=self.ports['agent'],
            victoriametrics_cluster_vmalert_http_port=self.ports['alert'],
            victoriametrics_cluster_vmauth_access_log_users=['diagnostics'] if os.environ.get('VM_TEST_VERSION') == '1.146.0' else [],
            victoriametrics_cluster_admin_keys=self.admin_keys,
            victoriametrics_cluster_vmauth_compiled_admin_users=admin.admin_users([
                dict(username='admin-vim', password='test-password-123', permissions=list(admin.OPERATIONS)),
                dict(username='snapshot-reader', password='reader-password-123', permissions=['snapshots_read'], nodes=['node-a'])
            ], ['node-a'], [], []),
            ansible_managed='test', victoriametrics_cluster_vmselect_http_port=self.ports['select'],
            victoriametrics_cluster_vminsert_http_port=self.ports['insert'],
            victoriametrics_cluster_vmauth_compiled_users=policy.compile_users(users, ['grafana']))
        auth = Templar(loader=DataLoader(), variables=v).template((ROLE / 'templates/vmauth.yml.j2').read_text())
        (self.root / 'auth.yml').write_text(auth)
        self.start('vmauth', [f'-httpListenAddr=127.0.0.1:{self.ports["auth"]}',
            f'-httpInternalListenAddr=127.0.0.1:{self.ports["auth-internal"]}', f'-auth.config={self.root}/auth.yml', '-retryStatusCodes=500,502,503'])
        self.auth = ('https' if self.external_tls else 'http') + f'://127.0.0.1:{self.ports["auth"]}'
        self.now = int(time.time())
        self.series = []
        # Unique label lets labels/label-values tests detect leakage independently of names.
        for i, (name,job) in enumerate(itertools.product([
            'up', 'node_cpu_seconds_total', 'node_cpu_guest_seconds_total',
            'node_network_receive_bytes_total', 'http_requests_total', 'secret_metric'],
            ['', 'node-exporter', 'payments-api'])):
            metric = {'__name__':name, 'unique_'+str(i): 'row'+str(i)}
            if job: metric['job'] = job
            self.series.append(metric)
        payload = '\n'.join(json.dumps(dict(metric=m, values=[1], timestamps=[(self.now-120)*1000])) for m in self.series).encode()
        status,body = request(f'{self.backend_scheme}://127.0.0.1:{self.ports["insert"]}/diag/vminsert/node-a/insert/0/prometheus/api/v1/import', data=payload)
        self.assertEqual(status,204,body)
        for _ in range(60):
            status, body = request(self.auth+'/api/v1/query', [('query','last_over_time({__name__!=""}[1h])'), ('nocache','1')], username='example1')
            if status == 200 and len(body['data']['result']) == len(self.series): break
            time.sleep(.2)
        self.assertEqual(len(body['data']['result']), len(self.series), body)

    def start(self, component, args):
        args = args + admin.auth_flags(component, str(self.root)).split()
        use_tls = self.external_tls if component == 'vmauth' else self.internal_tls
        if use_tls:
            args = args + self.server_tls_args
        health_scheme = 'https' if use_tls else 'http'
        log = open(self.root / (component+'.log'), 'w+')
        self.logs.append(log)
        process = subprocess.Popen([str(BIN / (component+'-prod')), '-memory.allowedBytes=64MiB'] + args, stdout=log, stderr=log)
        self.processes.append(process)
        health_port = self.ports['auth-internal' if component=='vmauth' else {'vmstorage':'storage','vminsert':'insert','vmselect':'select','vmagent':'agent','vmalert':'alert'}[component]]
        prefix = '/diag/'+component+'/node-a' if component != 'vmauth' else ''
        for _ in range(60):
            if process.poll() is not None:
                log.seek(0)
                self.fail(log.read())
            try:
                status, _ = request(f'{health_scheme}://127.0.0.1:{health_port}{prefix}/health')
                if status==200: return
            except (URLError, json.JSONDecodeError):
                # /health returns plain text on some binaries.
                if process.poll() is None:
                    try:
                        with urlopen(f'{health_scheme}://127.0.0.1:{health_port}{prefix}/health',timeout=1,context=SSL_CONTEXT) as r:
                            if r.status==200: return
                    except URLError:
                        time.sleep(.1)
        self.fail(component+' did not become healthy')

    def raw_request(self, path, username, data=None, content_type=None):
        headers = {'Authorization': 'Basic ' + base64.b64encode((username+':' + ('reader-password-123' if username == 'snapshot-reader' else 'test-password-123')).encode()).decode()}
        if content_type:
            headers['Content-Type'] = content_type
        try:
            with urlopen(Request(self.auth+path, data=data, headers=headers), timeout=10, context=SSL_CONTEXT) as response:
                return response.status, response.read().decode()
        except HTTPError as exc:
            return exc.code, exc.read().decode()

    def test_personal_admin_operations_and_key_bypass_protection(self):
        base = '/admin/vmstorage/node-a'
        # URL and form-body authKey supplied by the client must never replace the service key.
        code, body = self.raw_request(base+'/snapshot/create?authKey=wrong&authKey=also-wrong',
            'admin-vim', data=b'authKey=wrong', content_type='application/x-www-form-urlencoded')
        self.assertEqual(code, 200, body)
        snapshot = json.loads(body)['snapshot']
        code, body = self.raw_request(base+'/snapshot/list', 'snapshot-reader')
        self.assertEqual(code, 200, body)
        self.assertIn(snapshot, body)
        for path in [base+'/snapshot/create', base+'/snapshot/delete?snapshot='+snapshot,
                     '/admin/vmstorage/node-b/snapshot/list', base+'/snapshot/delete_all',
                     '/admin/vmselect/node-a/delete/1/prometheus/api/v1/admin/tsdb/delete_series']:
            code, body = self.raw_request(path, 'snapshot-reader')
            self.assertGreaterEqual(code, 400, body)
            self.assertIn('missing route', body)
        for user in ['grafana','gui','diagnostics','example1']:
            code, body = self.raw_request(base+'/snapshot/create', user)
            self.assertGreaterEqual(code, 400, body)
            self.assertIn('missing route', body)
        for endpoint in ['/snapshot/list','/snapshot/create','/snapshot/delete_all','/internal/force_merge','/internal/force_flush']:
            code, body = request(self.backend_scheme+f'://127.0.0.1:{self.ports["storage"]}/diag/vmstorage/node-a'+endpoint,
                                 username='victoriametrics-internal')
            self.assertEqual(code, 401, (endpoint, body))
        direct_calls = [('select', 'vmselect', '/internal/resetRollupResultCache'),
                        ('select', 'vmselect', '/delete/0/prometheus/api/v1/admin/tsdb/delete_series?match[]=secret_metric'),
                        ('agent', 'vmagent', '/-/reload'), ('alert', 'vmalert', '/-/reload')]
        direct_calls += [(port_name, component, '/debug/pprof/') for port_name, component in
                         [('storage','vmstorage'),('insert','vminsert'),('select','vmselect'),('agent','vmagent'),('alert','vmalert')]]
        for port_name, component, suffix in direct_calls:
            code, body = request(self.backend_scheme+f'://127.0.0.1:{self.ports[port_name]}/diag/'+component+'/node-a'+suffix,
                                 username='victoriametrics-internal')
            self.assertEqual(code, 401, (component, suffix, body))
        for path in [base+'/snapshot/delete?snapshot='+snapshot, base+'/internal/force_flush',
                     base+'/internal/force_merge?partition_prefix=9999_01',
                     '/admin/vmselect/node-a/internal/resetRollupResultCache',
                     '/admin/vmagent/node-a/-/reload', '/admin/vmalert/node-a/-/reload']:
            code, body = self.raw_request(path, 'admin-vim', data=b'')
            self.assertIn(code, [200, 204], (path, body))
        for component in ['vmstorage','vminsert','vmselect','vmagent','vmalert']:
            code, body = self.raw_request('/admin/'+component+'/node-a/debug/pprof/', 'admin-vim')
            self.assertEqual(code, 200, (component, body))
        delete = '/admin/vmselect/node-a/delete/0/prometheus/api/v1/admin/tsdb/delete_series'
        # A form body is ignored; destructive selectors must be explicit URL parameters.
        code, body = self.raw_request(delete, 'admin-vim', data=b'match[]=secret_metric&authKey=wrong',
                                      content_type='application/x-www-form-urlencoded')
        self.assertGreaterEqual(code, 400, body)
        code, body = self.raw_request(delete+'?'+urlencode({'match[]': 'secret_metric'}), 'admin-vim', data=b'')
        self.assertEqual(code, 204, body)
        code, body = request(self.auth+'/api/v1/query', [('query','last_over_time(secret_metric[1h])'), ('nocache','1')], username='grafana')
        self.assertEqual(code, 200, body)
        self.assertEqual(body['data']['result'], [])
        if os.environ.get('VM_TEST_VERSION') == '1.146.0':
            log = (self.root/'vmauth.log').read_text()
            self.assertIn('username="admin-vim"', log)
            self.assertIn('username="snapshot-reader"', log)
            for key in self.admin_keys.values():
                self.assertNotIn(key, log)

    def test_metadata_opt_in_preserves_series_filter(self):
        for username, expected in [('example1', 400), ('metadata-reader', 200)]:
            for params in [(), [('metric', 'up')]]:
                code, body = request(self.auth+'/api/v1/metadata', params, username=username)
                self.assertEqual(code, expected, (username, body))
        code, body = request(self.auth+'/api/v1/query',
                             [('query', 'last_over_time({__name__!=""}[1h])')],
                             username='metadata-reader')
        self.assertEqual(code, 200, body)
        result = body['data']['result']
        self.assertTrue(result)
        self.assertTrue(all(row['metric'].get('job') == 'node-exporter' for row in result))

    def test_read_gui_diagnostics_and_audit(self):
        for username in ['grafana', 'gui']:
            status, _ = request(self.auth+'/api/v1/query', [('query','1')], username=username)
            self.assertEqual(status, 200)
        for endpoint in ['/api/v1/metadata', '/api/v1/status/buildinfo', '/api/v1/query_exemplars']:
            status, body = request(self.auth+endpoint, [('query','up')], username='grafana')
            self.assertEqual(status, 200, (endpoint, body))
        for path in ['/vmagent/', '/vmagent/targets', '/vmagent/service-discovery',
                     '/vmagent/api/v1/targets', '/vmalert/', '/vmalert/vmalert/groups',
                     '/vmalert/vmalert/alerts', '/vmalert/api/v1/rules', '/vmui/']:
            status, body = self.raw_request(path, 'gui')
            self.assertEqual(status, 200, (path, body))
            # Fetch embedded scripts/styles required to display these pages.
            assets = re.findall(r'(?:src|href)=["\']([^"\']+)["\']', body)
            for asset in assets:
                full = urljoin(self.auth+path, asset)
                if full.startswith(self.auth) and ('.js' in asset or '.css' in asset):
                    asset_path = full[len(self.auth):]
                    code, content = self.raw_request(asset_path, 'gui')
                    self.assertEqual(code, 200, asset_path)
                    self.assertTrue(content, asset_path)
        for component in ['vmstorage','vminsert','vmselect','vmagent','vmalert']:
            for suffix in ['/metrics','/flags']:
                path = '/diag/'+component+'/node-a'+suffix
                code, body = self.raw_request(path, 'diagnostics')
                self.assertEqual(code, 200, (path, body))
        denied = {
            'grafana': ['/vmui/', '/vmagent/', '/vmalert/', '/api/v1/status/tsdb', '/api/v1/export',
                        '/api/v1/write', '/diag/vmselect/node-a/flags'],
            'gui': ['/vmagent/-/reload', '/vmagent/config', '/vmagent/api/v1/write',
                    '/vmalert/-/reload', '/vmalert/config', '/vmalert/debug/pprof/',
                    '/api/v1/admin/tsdb/delete_series', '/api/v1/status/top_queries',
                    '/vmui/../api/v1/admin/tsdb/delete_series',
                    '/vmagent/static/../../-/reload', '/vmagent/static/%2e%2e/%2e%2e/-/reload'],
            'diagnostics': ['/diag/vmstorage/node-a/snapshot/create',
                    '/diag/vmstorage/node-a/snapshot/delete_all', '/diag/vmstorage/node-a/internal/force_merge',
                    '/diag/vmselect/node-a/internal/resetRollupResultCache',
                    '/diag/vmselect/node-a/delete/0/prometheus/api/v1/admin/tsdb/delete_series',
                    '/diag/vmagent/node-a/-/reload', '/diag/vmagent/node-a/config',
                    '/diag/vmalert/node-a/debug/pprof/', '/vmui/']}
        for username, paths in denied.items():
            for path in paths:
                code, body = self.raw_request(path, username)
                self.assertGreaterEqual(code, 400, (username, path, body))
                self.assertIn('missing route', body, (username, path, body))
        code, _ = self.raw_request('/api/v1/query?query=1', 'unknown-user')
        self.assertEqual(code, 401)
        # The error counter works without logging submitted credentials.
        with urlopen(f'{self.auth.split("://")[0]}://127.0.0.1:{self.ports["auth-internal"]}/metrics', context=SSL_CONTEXT) as response:
            metrics = response.read().decode()
        self.assertRegex(metrics, r'vmauth_http_request_errors_total\{reason="invalid_auth_token"\} [1-9]')
        log = (self.root/'vmauth.log').read_text()
        self.assertNotIn('auth tokens [', log)
        if os.environ.get('VM_TEST_VERSION') == '1.146.0':
            self.assertIn('access_log ', log)
            self.assertIn('username="diagnostics"', log)
            self.assertNotIn('username="grafana"', log)
            self.assertNotIn('test-password-123', log)

    def cleanup(self):
        for p in reversed(self.processes):
            p.terminate()
        for p in reversed(self.processes):
            try: p.wait(timeout=15)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
        for log in self.logs: log.close()
        self.temp.cleanup()

    def test_real_filters_api_and_override_attempts(self):
        for i, access in enumerate(examples()):
            user='example'+str(i+1)
            expected=[m for m in self.series if allowed(access,m['__name__'],m.get('job',''))]
            expected_ids={next(v for k,v in m.items() if k.startswith('unique_')) for m in expected}
            for endpoint in ['query','query_range','series','labels','label/__name__/values']:
                args=[('query','last_over_time({__name__!=""}[1h])'),('match[]','{__name__!=""}'),('start',str(self.now-180)),('end',str(self.now-60)),('step','1'),('nocache','1')]
                # vmauth must override both aliases, including repeated malicious OR branches.
                tampering=[('extra_filters','{__name__!=""}'),('extra_filters[]','{__name__!=""}'),('extra_filters[]','{job="node-exporter"}')]
                for transport in ['get','post-url','post-override']:
                    url_args=args+tampering
                    body=None if transport=='get' else urlencode(args+(tampering if transport=='post-override' else [])).encode()
                    status, payload=request(self.auth+'/api/v1/'+endpoint, url_args, data=body, username=user,
                                            content_type='application/x-www-form-urlencoded' if body else None)
                    with self.subTest(example=i+1,endpoint=endpoint,transport=transport):
                        self.assertEqual(status,200,payload)
                        data=payload['data']
                        if endpoint.startswith('query'):
                            actual={next(v for k,v in r['metric'].items() if k.startswith('unique_')) for r in data['result']}
                            self.assertEqual(actual,expected_ids,payload)
                        elif endpoint=='series':
                            actual={next(v for k,v in m.items() if k.startswith('unique_')) for m in data}
                            self.assertEqual(actual,expected_ids,payload)
                        elif endpoint=='labels':
                            self.assertEqual(set(data),{k for m in expected for k in m},payload)
                        else:
                            self.assertEqual(set(data),{m['__name__'] for m in expected},payload)
            status,_ = request(self.auth+'/api/v1/query', data=urlencode([
                ('query','last_over_time({__name__!=""}[1h])'),
                ('extra_filters[]','{__name__!=""}')]).encode(), username=user,
                content_type='application/x-www-form-urlencoded')
            self.assertGreaterEqual(status,400)
            for path in ['/api/v1/write','/api/v1/export','/vmagent/','/vmalert/','/diag/vmselect/node-a/','/select/1/prometheus/api/v1/query']:
                status,_=request(self.auth+path,[('query','up')],username=user)
                self.assertGreaterEqual(status,400)


if __name__ == '__main__':
    unittest.main(verbosity=2)
