"""Compile the inventory access language and produce secret-safe change reports."""

import itertools
import hashlib
import json
import re
from urllib.parse import urlencode

from ansible.errors import AnsibleFilterError


def _require(condition, path, message):
    if not condition:
        raise AnsibleFilterError("{}: {}".format(path, message))


def _keys(value, allowed, required, path):
    _require(isinstance(value, dict), path, "expected a mapping")
    unknown = set(value) - set(allowed)
    _require(not unknown, path, "unknown fields {}; allowed: {}".format(
        ", ".join(sorted(str(k) for k in unknown)), ", ".join(allowed)))
    _require(set(required) <= set(value), path, "missing required field")


def _regex_literal(value):
    # Escape RE2 metacharacters only; Python re.escape also escapes spaces/hyphens.
    return re.sub(r'([\\.^$|?*+()\[\]{}])', r'\\\1', value)


def _atom(label, values, prefixes=()):
    if len(values) == 1 and not prefixes:
        return (label, "=", values[0])
    pattern = "|".join([_regex_literal(v) for v in values] +
                       [_regex_literal(v) + ".*" for v in prefixes])
    return (label, "=~", pattern)


def _rule(rule, path):
    _keys(rule, ["match", "jobs", "metrics", "metric_prefixes"], ["match"], path)
    _require(rule["match"] in ("all", "any"), path + ".match", "expected all or any")
    for key in ("jobs", "metrics", "metric_prefixes"):
        if key not in rule:
            continue
        values = rule[key]
        _require(isinstance(values, list) and bool(values), path + "." + key,
                 "expected a non-empty list")
        for value in values:
            _require(isinstance(value, str) and bool(value) and
                     not any(ord(c) < 32 or ord(c) == 127 for c in value),
                     path + "." + key, "expected non-empty literal strings without control characters")
            if key != "jobs":
                _require(re.fullmatch(r"[a-zA-Z_:][a-zA-Z0-9_:]*", value) is not None,
                         path + "." + key, "expected metric names or literal prefixes, without regex or *")
    atoms = []
    if "jobs" in rule:
        atoms.append(_atom("job", rule["jobs"]))
    if "metrics" in rule or "metric_prefixes" in rule:
        atoms.append(_atom("__name__", rule.get("metrics", []), rule.get("metric_prefixes", [])))
    _require(bool(atoms), path, "empty rule")
    return (rule["match"], atoms)


def _block(block, path):
    _keys(block, ["match", "rules"], ["match", "rules"], path)
    _require(block["match"] in ("all", "any"), path + ".match", "expected all or any")
    _require(isinstance(block["rules"], list) and bool(block["rules"]), path + ".rules",
             "expected a non-empty list")
    return (block["match"], [_rule(r, path + ".rules[{}]".format(i))
                              for i, r in enumerate(block["rules"])])


def _dnf(node, limit, negate=False):
    if len(node) == 3:  # One matcher. A negative matcher also matches absent labels.
        label, op, value = node
        if negate:
            op = {"=": "!=", "=~": "!~"}[op]
        return [[(label, op, value)]]
    match, children = node
    if negate:
        match = "any" if match == "all" else "all"
    branches = [[]] if match == "all" else []
    for child in children:
        right = _dnf(child, limit, negate)
        count = len(branches) * len(right) if match == "all" else len(branches) + len(right)
        _require(count <= limit, "access", "policy exceeds {} expanded branches".format(limit))
        branches = [a + b for a, b in itertools.product(branches, right)] if match == "all" else branches + right
    return branches


def compile_access(access, max_branches=64):
    _require(type(max_branches) is int and max_branches > 0, "max_branches", "expected positive integer")
    _keys(access, ["mode", "include", "exclude"], ["mode"], "access")
    mode = access["mode"]
    _require(mode in ("all", "include", "exclude"), "access.mode", "expected all, include or exclude")
    if mode == "all":
        _require(set(access) == {"mode"}, "access", "all mode forbids include/exclude")
        return []
    _require((mode != "include" or "include" in access) and
             (mode != "exclude" or ("exclude" in access and "include" not in access)),
             "access", "include mode needs include; exclude mode needs exclude and forbids include")
    branches = _dnf(_block(access["include"], "access.include"), max_branches) if mode == "include" else [[]]
    if "exclude" in access:
        negative = _dnf(_block(access["exclude"], "access.exclude"), max_branches, negate=True)
        _require(len(branches) * len(negative) <= max_branches, "access", "too many expanded branches")
        branches = [a + b for a, b in itertools.product(branches, negative)]
    selectors = []
    for branch in branches:
        # Preserve contradictions: dropping all branches must never grant full access.
        matchers = list(dict.fromkeys(branch))
        selector = "{" + ",".join(k + op + json.dumps(v, ensure_ascii=False) for k, op, v in matchers) + "}"
        if selector not in selectors:
            selectors.append(selector)
    return selectors


def compile_users(users, reserved, max_branches=64):
    _require(isinstance(users, list), "vmauth_read_users", "expected a list")
    _require(all(isinstance(n, str) and n and ":" not in n and
                 not any(ord(c) < 32 or ord(c) == 127 for c in n) for n in reserved),
             "vmauth usernames", "expected non-empty Basic Auth usernames without colon/control characters")
    _require(len(set(reserved)) == len(reserved), "vmauth usernames", "duplicate built-in username")
    names = set(reserved)
    result = []
    for i, user in enumerate(users):
        path = "vmauth_read_users[{}]".format(i)
        _keys(user, ["username", "password", "access", "allow_metadata"],
              ["username", "password", "access"], path)
        name = user["username"]
        _require(isinstance(name, str) and bool(name) and ":" not in name and
                 not any(ord(c) < 32 or ord(c) == 127 for c in name), path + ".username", "invalid Basic Auth username")
        _require(name not in names, path + ".username", "duplicate or reserved username")
        names.add(name)
        password = user["password"]
        _require(isinstance(password, str) and len(password) >= 12 and
                 not any(ord(c) < 32 or ord(c) == 127 for c in password),
                 path + ".password", "expected a password of at least 12 characters without control characters")
        allow_metadata = user.get("allow_metadata", False)
        _require(isinstance(allow_metadata, bool), path + ".allow_metadata",
                 "expected a boolean true or false")
        selectors = compile_access(user["access"], max_branches)
        args = []
        for alias in ("extra_filters", "extra_filters[]"):
            args.extend((alias, s) for s in selectors)
        result.append(dict(username=name, password=password, allow_metadata=allow_metadata, selectors=selectors,
                           query=("?" + urlencode(args)) if selectors else ""))
    return result


def validate_users(users, reserved, max_branches=64):
    # Report only our own schema errors. Never stringify an entire user/password.
    try:
        return dict(valid=True, users=compile_users(users, reserved, max_branches), error="")
    except AnsibleFilterError as error:
        return dict(valid=False, users=[], error=str(error))


def certificate_checksum(content):
    # Match ssl.yml's trim + final newline; do this in Python because Ansible's
    # Templar escapes backslashes in Jinja expressions containing '\n'.
    return hashlib.sha256((content.strip() + "\n").encode("utf-8")).hexdigest()


def _redact(value):
    if isinstance(value, dict):
        return {k: ("<redacted>" if any(s in k.lower() for s in ("password", "token", "secret", "headers"))
                    else _redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    if isinstance(value, str):
        # Environment extra_args may contain a literal credential. Compare raw
        # values first, but never place their secret argument values in reports.
        value = re.sub(r"(https?://)[^/\s@]+@", r"\1<redacted>@", value)
        return re.sub(r'''(?i)((?:password|token|secret|authkey)=)("(?:[^"\\]|\\.)*"|'[^']*'|[^\s"']+)''',
                      r"\1<redacted>", value)
    return value


def config_report(current, desired, hostname):
    """Structured comparison before redaction, so password-only updates stay visible."""
    changes = []

    def walk(old, new, path):
        if old == new:
            return
        if isinstance(old, dict) and isinstance(new, dict):
            for key in sorted(set(old) | set(new)):
                location = path + [str(key)]
                if key not in old:
                    changes.append(dict(operation="add", path=location, after=_safe(new[key], location)))
                elif key not in new:
                    changes.append(dict(operation="remove", path=location, before=_safe(old[key], location)))
                else:
                    walk(old[key], new[key], location)
        else:
            changes.append(dict(operation="change", path=path, before=_safe(old, path), after=_safe(new, path)))

    def _safe(value, path):
        if any(any(s in p.lower() for s in ("password", "token", "secret", "headers", "certificates")) for p in path):
            return "<redacted>"
        return _redact(value)

    def normalize(files):
        files = dict(files)
        auth = files.get("vmauth.yml")
        if isinstance(auth, dict) and isinstance(auth.get("users"), list):
            auth = dict(auth)
            auth["users"] = {u.get("username", u.get("name", "user-{}".format(i))): u
                             for i, u in enumerate(auth["users"])}
            files["vmauth.yml"] = auth
        return files

    walk(normalize(current), normalize(desired), [])
    return dict(host=hostname, applied=False, changed=bool(changes), changes=changes)


class FilterModule:
    def filters(self):
        return {"victoriametrics_compile_access": compile_access,
                "victoriametrics_compile_users": compile_users,
                "victoriametrics_validate_users": validate_users,
                "victoriametrics_certificate_checksum": certificate_checksum,
                "victoriametrics_vmauth_report": config_report}
