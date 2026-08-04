# `victoriametrics_cluster` Ansible role

This role deploys a highly available VictoriaMetrics cluster on three RedOS 7-compatible hosts. Every node runs `vmagent`, `vmstorage`, `vmselect`, `vminsert`, `vmauth`, and `vmalert`. The default replication factor is two, so the cluster can keep writing and return complete reads when one `vmstorage` node is unavailable.

Every `vmauth` balances requests across all three backends and separates permissions:

- the Grafana user is routed only to `vmselect` (`/select/0/prometheus/`);
- the Prometheus user is routed only to `vminsert` (`/insert/0/prometheus/`).
- the vmalert user routes datasource/remote-read requests to the balanced vmselect pool and remote writes to the vminsert pool.

Every backend HTTP interface has separate internal Basic Auth, so direct component access cannot bypass vmauth. vmagent and vmalert GUIs are available through `/vmagent/` and `/vmalert/`. vmauth internal endpoints listen only on `127.0.0.1:8426`.

VictoriaMetrics intentionally leaves component `/health` endpoints unauthenticated; they expose readiness only, not GUIs, metrics, or configuration.

A single highly available public endpoint requires an external L4/L7 load balancer or DNS in front of port `8427` on all three nodes. Do not expose internal ports `8400`, `8401`, and `8480`–`8482` outside the trusted network.

## Requirements

- Ansible Core 2.14 or newer;
- exactly three hosts in the `victoriametrics_cluster` inventory group;
- RedOS 7 or a compatible EL7+ system with systemd;
- an RPM repository containing packages with all six binaries;
- inter-node TCP access on 8400, 8401, 8480, 8481, and 8482;
- external TCP access to port 8427.

The role creates `vmagent/vmagent.yml`, `vmagent/scrape.d`, `vmagent/file-sd`, `vmalert/rules/recording`, and `vmalert/rules/alerts` under `/etc/victoriametrics`. The main vmagent config loads YAML scrape fragments and YAML/JSON file-SD targets from these directories.

## Main variables

| Variable | Default | Purpose |
|---|---:|---|
| `victoriametrics_cluster_group` | `victoriametrics_cluster` | Cluster inventory group |
| `victoriametrics_cluster_required_nodes` | `3` | Required node count |
| `victoriametrics_cluster_replication_factor` | `2` | Number of data copies |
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
| `victoriametrics_cluster_https` | `false` | Enable TLS termination on vmauth |
| `victoriametrics_cluster_hashi_vault_path` | empty | Certificate Vault path; empty selects local files |

Binary paths use `victoriametrics_cluster_<component>_binary`. Extra flags use `victoriametrics_cluster_<component>_extra_args`. The `vmagent_*_dir` and `vmalert_*_dir` variables control config paths; `vmalert_datasource_url`, `vmalert_remote_read_url`, and `vmalert_remote_write_url` default to local vmauth. A node's cluster address can be overridden with `victoriametrics_cluster_node_address`. See `defaults/main.yml` for every path, port, TLS, secret-file, package, and component variable.

## Compatibility with the previous Prometheus inventory

Compatibility is enabled by default with `victoriametrics_cluster_prometheus_compatibility_enabled`. The role consumes the existing `prometheus_*` variables, so scrape targets and rules do not have to be converted to a new inventory format:

| Previous role variable | VictoriaMetrics result |
|---|---|
| `prometheus_global` | `vmagent.yml` global settings; `evaluation_interval` becomes a vmalert flag |
| `prometheus_external_labels` | vmagent and vmalert external labels |
| `prometheus_scrape_configs` | scrape jobs in `vmagent.yml` |
| `prometheus_targets` | `<name>.yml` files in `vmagent/file-sd` |
| `prometheus_static_targets_files` | controller-side templates rendered into `vmagent/file-sd` |
| `prometheus_auto_remove_config` | backup to `.bkp` and removal of unmanaged file-SD YAML files |
| `prometheus_alert_rules`, `prometheus_records` | generated alert and recording rule files |
| `prometheus_alert_rules_files` | controller-side alert rule files copied into the alerts directory |
| `prometheus_record_rules_files` or `prometheus_records_files` | controller-side recording rule files copied into the recording directory |
| `prometheus_alertmanager_config`, `prometheus_alert_relabel_configs` | vmalert notifier configuration |

Legacy `{{ prometheus_config_dir }}/file_sd` and `{{ prometheus_config_dir }}/ssl` references in scrape jobs are rewritten to the role paths. Non-empty `victoriametrics_cluster_vmalert_notifier_urls` takes precedence over the compatibility notifier configuration.

`prometheus_remote_write`, `prometheus_remote_read`, `prometheus_web_config`, and a custom `prometheus_config_file` are intentionally not copied: this architecture manages read/write routing and authentication through vmauth and process flags. vmagent configuration and every rule file are validated before services restart.

## Inventory and playbook

```yaml
all:
  children:
    victoriametrics_cluster:
      hosts:
        vm01: {ansible_host: 10.20.30.11, victoriametrics_cluster_node_address: 10.20.30.11}
        vm02: {ansible_host: 10.20.30.12, victoriametrics_cluster_node_address: 10.20.30.12}
        vm03: {ansible_host: 10.20.30.13, victoriametrics_cluster_node_address: 10.20.30.13}
      vars:
        victoriametrics_cluster_packages: [victoria-metrics-cluster-redos7]
        victoriametrics_cluster_package_version: "1.148.0-1"
        victoriametrics_cluster_password_grafana: "{{ vault_vm_grafana_password }}"
        victoriametrics_cluster_password_prometheus: "{{ vault_vm_prometheus_password }}"
        victoriametrics_cluster_password_vmalert: "{{ vault_vm_vmalert_password }}"
        victoriametrics_cluster_password_backend: "{{ vault_vm_backend_password }}"
```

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

Keep `serial: 1` in the playbook so rolling configuration changes do not restart the same component on all nodes at once. With TLS enabled, each node certificate must contain its inventory hostname in SAN; override `victoriametrics_cluster_vmagent_remote_write_tls_server_name` when needed.

## Tags and tests

Tags are `pre-req`, `user`, `install`, `ssl`/`certs`, `config`, and the opt-in destructive `clean` tag. The three-node Docker Molecule scenario checks idempotence, all six services, protected direct GUIs, generation of file SD and rules from legacy `prometheus_*` variables and controller files, config directories, the vmalert recording-rule read/write flow, and reads after one backend node is stopped.

```bash
cd roles/victoriametrics_cluster
molecule test
```

Set `MOLECULE_IMAGE` to an internal systemd-capable RedOS 7 image for distribution-specific validation.
