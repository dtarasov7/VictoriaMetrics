# `victoriametrics_single` Ansible role

This role deploys single-node VictoriaMetrics with `vmagent`, `vmalert`, and `vmauth` on RedOS 7 or a compatible EL7+ system. Publish only `vmauth` on TCP 8427. Every component backend has separate Basic Auth, while the vmauth internal metrics and health listener is restricted to `127.0.0.1:8426`.

VictoriaMetrics intentionally leaves component `/health` endpoints unauthenticated; they expose readiness only, not GUIs, metrics, or configuration.

The role creates:

```text
/etc/victoriametrics/
├── vmagent/
│   ├── vmagent.yml
│   ├── scrape.d/
│   └── file_sd/
└── vmalert/rules/
    ├── recording/
    └── alerts/
```

`vmagent.yml` loads YAML scrape jobs from `scrape.d` and YAML/JSON file-SD targets from `file_sd`. `vmalert` reads YAML rules from both rule directories and uses `vmauth` for datasource queries, remote read, and recording-rule remote write. The legacy `file-sd` directory is removed when the role runs.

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

Values from `victoriametrics_scrape_configs` are written unchanged, so file-SD paths must point to `victoriametrics_single_vmagent_file_sd_dir`. When the list is empty, the role creates a default `file-sd` job that loads every YAML/JSON file from the managed directory. vmagent configuration and every generated or copied rule file are validated before services restart.

With `victoriametrics_auto_remove_config=true`, before deploying targets the role compares active `*.yml`, `*.yaml`, and `*.json` files in `file_sd` with the filenames derived from `victoriametrics_targets` and the current `victoriametrics_static_targets_files` set. Files absent from both sources are renamed to `<original-name>.bak` and are no longer loaded by vmagent. Existing `.bak` files are ignored. Set the variable to `false` to leave all existing file-SD files untouched.

When `victoriametrics_single_vmalert_notifier_urls` is empty, vmalert starts with `-notifier.blackhole`; otherwise each URL is passed through `-notifier.url`.

## Inventory and playbook

`inventory.ini`:

```ini
[victoriametrics_single]
vm01 ansible_host=10.20.30.11

[victoriametrics_single:vars]
victoriametrics_single_package_version=1.148.0-1
victoriametrics_auto_remove_config=true
victoriametrics_single_password_grafana={{ vault_vm_grafana_password }}
victoriametrics_single_password_prometheus={{ vault_vm_prometheus_password }}
victoriametrics_single_password_vmalert={{ vault_vm_vmalert_password }}
victoriametrics_single_password_backend={{ vault_vm_backend_password }}
```

The `vault_vm_*` variables must be defined in an encrypted Ansible Vault file, such as `group_vars/victoriametrics_single/vault.yml`.

```yaml
---
- name: Deploy single-node VictoriaMetrics
  hosts: victoriametrics_single
  become: true
  roles:
    - role: victoriametrics_single
```

VMUI is available at `/vmui/`, vmagent at `/vmagent/`, and vmalert at `/vmalert/` through vmauth with the Grafana account. Prometheus writes to `/api/v1/write` with the Prometheus account.

Tags are `pre-req`, `user`, `install`, `ssl`/`certs`, `config`, and the opt-in `never,clean` cleanup. The Docker Molecule scenario verifies idempotence, services, protected direct GUI access, processing of `victoriametrics_*` variables and controller files, write/read, directories, and a recording rule evaluated and persisted through vmauth.

```bash
cd roles/victoriametrics_single
molecule test
```
