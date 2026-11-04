"""Strict administrative capabilities for OSS 1.130.0 and 1.146.0."""
import re
from ansible.errors import AnsibleFilterError

# permission -> (component, backend path, operation key). Never accept inventory regexes.
OPERATIONS = {
    'snapshots_read': [('vmstorage', '/snapshot/list', 'snapshot')],
    'snapshots_create': [('vmstorage', '/snapshot/create', 'snapshot')],
    'snapshots_delete': [('vmstorage', '/snapshot/delete', 'snapshot')],
    'series_delete': [('vmselect', '/delete/{account}/prometheus/api/v1/admin/tsdb/delete_series', 'delete_series')],
    'cache_reset': [('vmselect', '/internal/resetRollupResultCache', 'reset_cache')],
    'force_merge': [('vmstorage', '/internal/force_merge', 'force_merge')],
    'force_flush': [('vmstorage', '/internal/force_flush', 'force_flush')],
    'reload_vmagent': [('vmagent', '/-/reload', 'reload')],
    'reload_vmalert': [('vmalert', '/-/reload', 'reload')],
    'profiling_read': [(component, '/debug/pprof/(|cmdline|profile|symbol|trace|allocs|block|goroutine|heap|mutex|threadcreate)', 'profiling')
                       for component in ['vmstorage', 'vminsert', 'vmselect', 'vmagent', 'vmalert']],
}
KEYS = ['snapshot', 'delete_series', 'force_merge', 'force_flush', 'reset_cache', 'reload', 'profiling']
FLAGS = {
    'vmstorage': {'snapshot': 'snapshotAuthKey', 'force_merge': 'forceMergeAuthKey', 'force_flush': 'forceFlushAuthKey', 'profiling': 'pprofAuthKey'},
    'vmselect': {'delete_series': 'deleteAuthKey', 'reset_cache': 'search.resetCacheAuthKey', 'profiling': 'pprofAuthKey'},
    'vmagent': {'reload': 'reloadAuthKey', 'profiling': 'pprofAuthKey'},
    'vmalert': {'reload': 'reloadAuthKey', 'profiling': 'pprofAuthKey'},
    'vminsert': {'profiling': 'pprofAuthKey'},
}


def require(condition, message):
    if not condition:
        raise AnsibleFilterError(message)


def secret(value):
    return isinstance(value, str) and len(value) >= 12 and not any(c in value for c in '\r\n\x00') and value != 'CHANGE_ME'


def admin_users(users, nodes, reserved, passwords, account='0'):
    require(isinstance(users, list), 'Administrative users must be a list.')
    require(isinstance(account, (int, str)) and re.fullmatch(r'[0-9]+', str(account)), 'Administrative tenant must be numeric.')
    require(all(isinstance(n, str) and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._-]*', n) and n not in ['.', '..'] for n in nodes), 'Administrative nodes must be safe inventory hostnames.')
    names, secrets, result = set(reserved), set(passwords), []
    for i, user in enumerate(users):
        label = 'Administrative user #{}'.format(i + 1)
        require(isinstance(user, dict) and set(user) <= {'username', 'password', 'permissions', 'nodes'} and {'username', 'password', 'permissions'} <= set(user), label + ': allowed fields are username, password, permissions, nodes.')
        name = user['username']
        require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._@-]*', name) and name not in names, label + ': username must be unique and URL-safe.')
        password = user['password']
        require(secret(password) and password not in secrets, label + ': use a distinct password of at least 12 characters.')
        permissions = user['permissions']
        require(isinstance(permissions, list) and len(permissions) > 0 and all(isinstance(p, str) and p in OPERATIONS for p in permissions) and len(set(permissions)) == len(permissions), label + ': permissions must be a nonempty unique list of supported operations.')
        targets = user.get('nodes', nodes)
        require(isinstance(targets, list) and len(targets) > 0 and all(isinstance(n, str) and n in nodes for n in targets) and len(set(targets)) == len(targets), label + ': nodes must be a nonempty unique subset of cluster inventory hosts.')
        routes = []
        for node in targets:
            for permission in permissions:
                for component, path, key in OPERATIONS[permission]:
                    routes.append(dict(node=node, component=component, path=path.format(account=account), key=key))
        result.append(dict(username=name, password=password, routes=routes))
        names.add(name)
        secrets.add(password)
    return result


def validate_admin(users, nodes, reserved, passwords, seed, keys, extra_args, account='0'):
    try:
        require(secret(seed) and seed not in passwords, 'Set a separate password_admin_api seed of at least 12 characters.')
        require(isinstance(keys, dict) and set(keys) == set(KEYS), 'admin_keys must contain exactly snapshot, delete_series, force_merge, force_flush, reset_cache, reload, profiling.')
        require(all(secret(k) and k == k.strip() and k not in passwords and k != seed for k in keys.values()) and len(set(keys.values())) == len(KEYS), 'Administrative operation keys must be distinct secrets of at least 12 characters, separate from account passwords and the seed.')
        for component, arguments in extra_args.items():
            for argument in arguments:
                require(isinstance(argument, str), 'Component extra_args must contain strings.')
                if component == 'vmauth':
                    require(not re.search(r'(?:^|\s)-+(?:mergeQueryArgs|auth\.config|httpAuthHeader|httpInternalListenAddr)(?:=|\s|$)', argument), 'Do not override managed vmauth authentication, internal listener or query argument merging in extra_args.')
                    continue
                require(not re.search(r'(?:^|\s)-+(?:' + '|'.join(re.escape(f) for f in FLAGS.get(component, {}).values()) + r'|httpAuth\.[^=\s]+|http\.pathPrefix|httpListenAddr)(?:=|\s|$)', argument), 'Do not override managed administrative authentication, HTTP listeners, or path prefixes in extra_args.')
        compiled = admin_users(users, nodes, reserved, passwords + [seed] + list(keys.values()), account)
        return dict(valid=True, users=compiled, error='')
    except AnsibleFilterError as error:
        return dict(valid=False, users=[], error=str(error))


def auth_flags(component, config_dir):
    return ' '.join('-{}=file://{}/admin-{}-authkey'.format(flag, config_dir, key)
                    for key, flag in FLAGS.get(component, {}).items())


class FilterModule:
    def filters(self):
        return {'victoriametrics_admin_users': admin_users,
                'victoriametrics_validate_admin': validate_admin,
                'victoriametrics_admin_auth_flags': auth_flags}
