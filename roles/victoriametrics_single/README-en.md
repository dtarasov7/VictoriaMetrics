# `victoriametrics_single` Ansible role

This role deploys single-node VictoriaMetrics with `vmagent`, `vmalert`, and `vmauth` on RedOS 7 or a compatible EL7+ system. Publish only `vmauth` on TCP 8427. Every component backend has separate Basic Auth, while the vmauth internal metrics and health listener is restricted to `127.0.0.1:8426`.

VictoriaMetrics intentionally leaves component `/health` endpoints unauthenticated; they expose readiness only, not GUIs, metrics, or configuration.

The role creates:

```text
/etc/victoriametrics/
├── vmagent/
│   ├── vmagent.yml
│   ├── scrape.d/
│   └── file-sd/
└── vmalert/rules/
    ├── recording/
    └── alerts/
```

`vmagent.yml` loads YAML scrape jobs from `scrape.d` and YAML/JSON file-SD targets from `file-sd`. `vmalert` reads YAML rules from both rule directories and uses `vmauth` for datasource queries, remote read, and recording-rule remote write.

## Requirements and variables

Requirements are Ansible Core 2.14+, a RedOS 7 or EL7+ system with systemd, suitable RPM repositories, and four distinct passwords of at least 12 characters.

All variables use the `victoriametrics_single_` prefix. They are documented by category below; defaults are in `defaults/main.yml`. When package management is enabled, the role installs `versionlock_package` with a dedicated task before any versionlock command, regardless of `versionlock_enabled`.

| Variables | Purpose |
|---|---|
| `bind_address`, `supported_distributions`, `minimum_os_major_version` | Host validation and listener address |
| `manage_package`, `packages`, `package_version`, `versionlock_enabled`, `versionlock_package`, `prerequisite_packages` | RPM installation and version locking |
| `user`, `group_name` | Service account |
| `config_dir`, `data_dir`, `log_dir`, `log_archive_dir`, `systemd_dir`, `logrotate_file`, `ssl_dir` | Managed system paths |
| `vmagent_config_dir`, `vmagent_config_file`, `vmagent_scrape_config_dir`, `vmagent_file_sd_dir` | vmagent config, scrape fragments, and file SD |
| `vmalert_config_dir`, `vmalert_rules_dir`, `vmalert_recording_rules_dir`, `vmalert_alert_rules_dir` | vmalert rule paths |
| `victoriametrics_binary`, `vmauth_binary`, `vmagent_binary`, `vmalert_binary`, `components` | Binary paths and service order |
| `http_port`, `vmauth_http_port`, `vmauth_internal_http_port`, `vmagent_http_port`, `vmalert_http_port` | Listener ports |
| `retention_period`, `dedup_min_scrape_interval`, `<component>_extra_args` | VictoriaMetrics and component flags |
| `vmagent_scrape_interval`, `vmagent_config_check_interval`, `vmagent_file_sd_check_interval` | Scrape reload settings |
| `vmauth_url`, `vmagent_remote_write_url`, `vmagent_remote_write_tls_server_name` | vmagent destination and TLS name |
| `vmalert_datasource_url`, `vmalert_remote_read_url`, `vmalert_remote_write_url`, `vmalert_tls_server_name` | vmalert connections through vmauth |
| `vmalert_rule_patterns`, `vmalert_notifier_urls`, `vmalert_config_check_interval` | Rules, Alertmanager URLs, and reload interval |
| `vmauth_grafana_username`, `vmauth_prometheus_username`, `vmauth_vmalert_username`, `backend_username` | Public and internal users |
| `password_grafana`, `password_prometheus`, `password_vmalert`, `password_backend` | Required distinct secrets; defaults deliberately fail |
| `backend_password_file`, `vmagent_remote_write_password_file`, `vmalert_password_file` | Process-readable secret files |
| `hashi_vault_path_password`, `no_log` | Password source example and log protection |
| `https`, `hashi_vault_path`, `hashi_vault_path_root`, `hashi_vault_path_certificates` | TLS mode and Vault selection |
| `certfile`, `cerkeyfile`, `cacertfile`, `local_certs_path`, `certificate_items`, `certificates` | TLS file names, local source, and prepared content |

## Compatibility with the previous Prometheus inventory

Compatibility is enabled by default with `victoriametrics_single_prometheus_compatibility_enabled`. The role consumes the existing `prometheus_*` variables, so scrape targets and rules do not have to be converted to a new inventory format:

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

Legacy `{{ prometheus_config_dir }}/file_sd` and `{{ prometheus_config_dir }}/ssl` references in scrape jobs are rewritten to the role paths. Non-empty `victoriametrics_single_vmalert_notifier_urls` takes precedence over the compatibility notifier configuration.

`prometheus_remote_write`, `prometheus_remote_read`, `prometheus_web_config`, and a custom `prometheus_config_file` are intentionally not copied: this architecture manages read/write routing and authentication through vmauth and process flags. vmagent configuration and every rule file are validated before services restart.

## Inventory and playbook

```yaml
all:
  children:
    victoriametrics_single:
      hosts:
        vm01: {ansible_host: 10.20.30.11}
      vars:
        victoriametrics_single_password_grafana: "{{ vault_vm_grafana_password }}"
        victoriametrics_single_password_prometheus: "{{ vault_vm_prometheus_password }}"
        victoriametrics_single_password_vmalert: "{{ vault_vm_vmalert_password }}"
        victoriametrics_single_password_backend: "{{ vault_vm_backend_password }}"
```

```yaml
---
- name: Deploy single-node VictoriaMetrics
  hosts: victoriametrics_single
  become: true
  roles:
    - role: victoriametrics_single
```

VMUI is available at `/vmui/`, vmagent at `/vmagent/`, and vmalert at `/vmalert/` through vmauth with the Grafana account. Prometheus writes to `/api/v1/write` with the Prometheus account.

Tags are `pre-req`, `user`, `install`, `ssl`/`certs`, `config`, and the opt-in `never,clean` cleanup. The Docker Molecule scenario verifies idempotence, services, protected direct GUI access, generation of file SD and rules from legacy `prometheus_*` variables and controller files, write/read, directories, and a recording rule evaluated and persisted through vmauth.

```bash
cd roles/victoriametrics_single
molecule test
```
