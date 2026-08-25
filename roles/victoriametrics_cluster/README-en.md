# `victoriametrics_cluster` Ansible role

This role deploys a VictoriaMetrics cluster on RedOS 7-compatible hosts. Every node runs `vmagent`, `vmstorage`, `vmselect`, `vminsert`, `vmauth`, and `vmalert`. The default topology uses three nodes and replication factor two, so the cluster can keep writing and return complete reads when one `vmstorage` node is unavailable. A non-HA single-host cluster is also supported for test and small installations.

Every `vmauth` balances requests across all backends in the inventory group and separates permissions:

- the Grafana user is routed only to `vmselect` (`/select/0/prometheus/`);
- the Prometheus user is routed only to `vminsert` (`/insert/0/prometheus/`).
- the vmalert user routes datasource/remote-read requests to the balanced vmselect pool and remote writes to the vminsert pool.

Every backend HTTP interface has separate internal Basic Auth, so direct component access cannot bypass vmauth. vmagent and vmalert GUIs are available through `/vmagent/` and `/vmalert/`. vmauth internal endpoints listen only on `127.0.0.1:8426`.

An optional diagnostics plane routes requests through any `vmauth` to one exact backend process. The `/diag/<component>/<inventory_hostname>/` path selects the target after keepalived/IPVS has selected an arbitrary healthy `vmauth`. Every `vmauth` receives the same inventory-derived routing table; diagnostic requests are neither balanced nor failed over to another backend.

VictoriaMetrics intentionally leaves component `/health` endpoints unauthenticated; they expose readiness only, not GUIs, metrics, or configuration.

A single highly available public endpoint for the three-node topology requires an external L4/L7 load balancer or DNS in front of port `8427` on every node. Do not expose internal ports `8400`, `8401`, and `8480`–`8482` outside the trusted network.

## Requirements

- Ansible Core 2.14 or newer;
- three hosts in the `victoriametrics_cluster` inventory group for `ha`, or one host for `single_host`;
- RedOS 7 or a compatible EL7+ system with systemd;
- an RPM repository containing packages with all six binaries;
- for multi-node installations, inter-node TCP access on 8400, 8401, 8480, 8481, and 8482;
- external TCP access to port 8427.

The role creates `vmagent/vmagent.yml`, `vmagent/scrape.d`, `vmagent/file_sd`, `vmalert/rules/recording`, and `vmalert/rules/alerts` under `/etc/victoriametrics`. The main vmagent config loads YAML scrape fragments and YAML/JSON file-SD targets from these directories. The legacy `file-sd` directory is removed when the role runs.

## Main variables

| Variable | Default | Purpose |
|---|---:|---|
| `victoriametrics_cluster_group` | `victoriametrics_cluster` | Cluster inventory group |
| `victoriametrics_cluster_name` | `victoriametrics_cluster` | `cluster` label value for metrics from the built-in scrape jobs |
| `victoriametrics_cluster_mode` | `ha` | Topology mode: `ha` or `single_host` |
| `victoriametrics_cluster_required_nodes` | calculated | `3` for `ha`, `1` for `single_host`; do not override separately |
| `victoriametrics_cluster_replication_factor` | calculated | `2` for `ha`, `1` for `single_host`; do not override separately |
| `victoriametrics_cluster_account_id` | `0` | VictoriaMetrics tenant/account ID |
| `victoriametrics_cluster_packages` | `[victoria-metrics-cluster]` | Packages from the RedOS repository |
| `victoriametrics_cluster_package_version` | empty | Exact package version |
| `victoriametrics_cluster_versionlock_enabled` | `true` | Lock installed RPM versions |
| `victoriametrics_cluster_versionlock_package` | `yum-plugin-versionlock` | Plugin installed by a dedicated package task whenever package management is enabled |
| `victoriametrics_cluster_config_dir` | `/etc/victoriametrics` | Configuration directory |
| `victoriametrics_cluster_data_dir` | `/srv/victoriametrics` | Storage, cache, and vmagent queue |
| `victoriametrics_cluster_retention_period` | `12` | vmstorage retention |
| `victoriametrics_cluster_dedup_min_scrape_interval` | `1ms` | Deduplication with RF > 1 |
| `victoriametrics_cluster_vmauth_grafana_username` | `grafana` | Read-only Grafana user |
| `victoriametrics_cluster_vmauth_prometheus_username` | `prometheus` | Write-only Prometheus/vmagent user |
| `victoriametrics_cluster_password_grafana` | `CHANGE_ME` | Grafana password, at least 12 characters |
| `victoriametrics_cluster_password_prometheus` | `CHANGE_ME` | Separate Prometheus password |
| `victoriametrics_cluster_password_vmalert` | `CHANGE_ME` | Separate vmalert password |
| `victoriametrics_cluster_password_backend` | `CHANGE_ME` | Internal backend HTTP password |
| `victoriametrics_cluster_vmalert_notifier_urls` | `[]` | Alertmanager URLs |
| `victoriametrics_cluster_diagnostics_enabled` | `false` | Enable per-instance diagnostic routes through vmauth |
| `victoriametrics_cluster_diagnostics_path_prefix` | `/diag` | Common diagnostic URL prefix |
| `victoriametrics_cluster_vmauth_diagnostics_username` | `diagnostics` | Per-instance backend diagnostics user |
| `victoriametrics_cluster_password_diagnostics` | `CHANGE_ME` | Separate diagnostics password, at least 12 characters |
| `victoriametrics_cluster_https` | `false` | Enable TLS termination on vmauth |
| `victoriametrics_cluster_hashi_vault_path` | empty | Certificate Vault path; empty selects local files |

Binary paths use `victoriametrics_cluster_<component>_binary`. Extra flags use `victoriametrics_cluster_<component>_extra_args`. The `vmagent_*_dir` and `vmalert_*_dir` variables control config paths; `vmalert_datasource_url`, `vmalert_remote_read_url`, and `vmalert_remote_write_url` default to local vmauth. Inter-node connections use `ansible_host`, falling back to the inventory hostname when it is not set. The optional per-host `victoriametrics_cluster_node_address` override is only needed when cluster traffic must use an address different from the Ansible management address, for example on a multi-homed host. `victoriametrics_cluster_vmauth_scrape_tls_server_name` controls certificate-name verification for the built-in vmauth scrape job. See `defaults/main.yml` for every path, port, TLS, secret-file, package, and component variable.

## Inventory-driven vmagent and vmalert configuration

The role processes the following common variables. Their names are identical for the cluster and single-node roles:

| Variable | Default | Result |
|---|---:|---|
| `victoriametrics_scrape_configs` | `[]` | scrape jobs in `vmagent.yml` |
| `victoriametrics_targets` | `{}` | `<name>.yml` files in `vmagent/file_sd` |
| `victoriametrics_static_targets_files` | `[]` | controller-side templates rendered into `vmagent/file_sd` |
| `victoriametrics_auto_remove_config` | `true` | rename file-SD files absent from the current configuration to `<name>.bak` |
| `victoriametrics_alert_rules` | `[]` | `vmalert/rules/alerts/ansible_managed.rules` |
| `victoriametrics_records` | `[]` | `vmalert/rules/recording/ansible_managed.records` |
| `victoriametrics_alert_rules_files` | `[]` | controller-side alert rule files copied into the alerts directory |
| `victoriametrics_records_files` | `[]` | controller-side recording rule files copied into the recording directory |

Values from `victoriametrics_scrape_configs` are written unchanged, so file-SD paths must point to `victoriametrics_cluster_vmagent_file_sd_dir`. When the list is empty, the role creates a default `file-sd` job that loads every YAML/JSON file from the managed directory. vmagent configuration and every generated or copied rule file are validated before services restart.

With `victoriametrics_auto_remove_config=true`, before deploying targets the role compares active `*.yml`, `*.yaml`, and `*.json` files in `file_sd` with the filenames derived from `victoriametrics_targets` and the current `victoriametrics_static_targets_files` set. Files absent from both sources are renamed to `<original-name>.bak` and are no longer loaded by vmagent. Existing `.bak` files are ignored. Set the variable to `false` to leave all existing file-SD files untouched.

When `victoriametrics_cluster_vmalert_notifier_urls` is empty, vmalert starts with `-notifier.blackhole`; otherwise each URL is passed through `-notifier.url`.

## Inventory and playbook

### Three-node cluster

`inventory.ini`:

```ini
[victoriametrics_cluster]
vm01 ansible_host=10.20.30.11
vm02 ansible_host=10.20.30.12
vm03 ansible_host=10.20.30.13

[victoriametrics_cluster:vars]
victoriametrics_cluster_mode=ha
victoriametrics_cluster_name=production
victoriametrics_auto_remove_config=true
victoriametrics_cluster_https=true
victoriametrics_cluster_diagnostics_enabled=true
victoriametrics_cluster_packages=["victoria-metrics-cluster-redos7"]
victoriametrics_cluster_package_version=1.148.0-1
victoriametrics_cluster_password_grafana={{ vault_vm_grafana_password }}
victoriametrics_cluster_password_prometheus={{ vault_vm_prometheus_password }}
victoriametrics_cluster_password_vmalert={{ vault_vm_vmalert_password }}
victoriametrics_cluster_password_diagnostics={{ vault_vm_diagnostics_password }}
victoriametrics_cluster_password_backend={{ vault_vm_backend_password }}
```

### Single-host cluster

`inventory.ini`:

```ini
[victoriametrics_cluster]
vm01 ansible_host=10.20.30.11

[victoriametrics_cluster:vars]
victoriametrics_cluster_mode=single_host
victoriametrics_cluster_name=development
victoriametrics_auto_remove_config=true
victoriametrics_cluster_packages=["victoria-metrics-cluster-redos7"]
victoriametrics_cluster_package_version=1.148.0-1
victoriametrics_cluster_password_grafana={{ vault_vm_grafana_password }}
victoriametrics_cluster_password_prometheus={{ vault_vm_prometheus_password }}
victoriametrics_cluster_password_vmalert={{ vault_vm_vmalert_password }}
victoriametrics_cluster_password_backend={{ vault_vm_backend_password }}
```

The single-host topology preserves the cluster APIs and vmauth request separation, but it provides neither data replication nor host-failure tolerance.

The `vault_vm_*` variables in these examples must be defined in an encrypted Ansible Vault file, such as `group_vars/victoriametrics_cluster/vault.yml`.

```yaml
---
- name: Deploy VictoriaMetrics cluster
  hosts: victoriametrics_cluster
  become: true
  serial: 1
  roles:
    - role: victoriametrics_cluster
```

## Client configuration

Prometheus remote write:

```yaml
remote_write:
  - url: "https://victoriametrics.example.net/api/v1/write"
    basic_auth:
      username: prometheus
      password_file: /etc/prometheus/secrets/victoriametrics-password
```

Configure a Prometheus Grafana datasource with URL `https://victoriametrics.example.net` and Basic Auth user `grafana`. `vmauth` adds the cluster select prefix. The same credentials provide GUI access at `/vmagent/` and `/vmalert/`.

## Per-instance diagnostics

Enable the diagnostics plane together with HTTPS and provide its separate secret:

```yaml
victoriametrics_cluster_https: true
victoriametrics_cluster_diagnostics_enabled: true
victoriametrics_cluster_vmauth_diagnostics_username: diagnostics
victoriametrics_cluster_password_diagnostics: "{{ vault_vm_diagnostics_password }}"
```

The role creates routes for every `vmagent`, `vmalert`, `vmstorage`, `vminsert`, and `vmselect`. The node segment is the exact `inventory_hostname`:

```text
https://vmauth-vip.local/diag/vmagent/vm01/
https://vmauth-vip.local/diag/vmalert/vm02/
https://vmauth-vip.local/diag/vmstorage/vm03/
https://vmauth-vip.local/diag/vminsert/vm01/
https://vmauth-vip.local/diag/vmselect/vm02/
```

Keepalived/IPVS may send the HTTPS request to any healthy `vmauth`; all instances select the same backend address from `victoriametrics_cluster_node_address`, `ansible_host`, or the inventory hostname. A diagnostic route contains exactly one backend, so an unavailable selected instance returns an error instead of failing over to another node.

When enabled, the role assigns matching `-http.pathPrefix=/diag/<component>/<inventory_hostname>` values, updates built-in scrape jobs, and preserves the regular balanced routes. Browser-to-vmauth traffic uses the existing TLS termination while vmauth-to-backend traffic stays HTTP. The diagnostics account can reach the entire HTTP interface of the listed components, so keep its password in Ansible Vault/HashiCorp Vault and use it only over HTTPS. Inventory hostnames must contain only `A-Z`, `a-z`, `0-9`, `.`, `_`, and `-` when this feature is enabled.

Keep `serial: 1` in the playbook so rolling configuration changes do not restart the same component on all nodes at once. With TLS enabled, each node certificate must contain its inventory hostname in SAN. The built-in vmauth scrape job automatically uses HTTPS and the installed CA; override `victoriametrics_cluster_vmagent_remote_write_tls_server_name` or `victoriametrics_cluster_vmauth_scrape_tls_server_name` when the certificate name differs.

`victoriametrics_cluster_certificate_items` describes the three prepared TLS files. `victoriametrics_cluster_certificates` exposes that list only when HTTPS is enabled and otherwise resolves to `[]`, so certificate lookup, validation, and deployment tasks do not process TLS files. Normally neither variable needs to be overridden.

## Tags and tests

Tags are `pre-req`, `user`, `install`, `ssl`/`certs`, `config`, and the opt-in destructive `clean` tag. The default three-node Docker Molecule scenario tests `ha`, including idempotence, an independent cluster name, all six services, protected direct GUIs, identical routing from every `vmauth` to one selected backend, inventory-generated configuration, recording rules, and degraded reads. The `single_host` scenario tests all components with RF=1, vmauth TLS, its metrics scrape and diagnostics over HTTPS, and data writes and reads on one node.

```bash
cd roles/victoriametrics_cluster
molecule test
molecule test -s single_host
```

Set `MOLECULE_IMAGE` to an internal systemd-capable RedOS 7 image for distribution-specific validation.
