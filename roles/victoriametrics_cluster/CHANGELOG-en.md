# Changelog

## 1.5.0 — 2026-08-25

- added optional routing through any `vmauth` to a specific backend instance at `/diag/<component>/<inventory_hostname>/`;
- added a separate diagnostics account, secret validation, and unique `http.pathPrefix` values for `vmagent`, `vmalert`, `vmstorage`, `vminsert`, and `vmselect`;
- adapted the regular balanced write, query, and GUI routes to diagnostic prefixes without enabling TLS on backend connections;
- extended Molecule coverage for identical deterministic routing through every `vmauth` and diagnostics over HTTPS in the single-host scenario.

## 1.4.0 — 2026-08-07

- added the separate `victoriametrics_cluster_name` variable for the `cluster` metric label; `victoriametrics_cluster_group` now selects only the inventory group;
- switched the built-in vmauth metrics scrape to HTTPS with the configured CA and TLS server name when `victoriametrics_cluster_https=true`;
- extended Molecule coverage for an independent cluster name and vmauth metrics collection over TLS.

## 1.3.0 — 2026-08-07

- added automatic `.bak` renaming for stale file-SD files based on the current `victoriametrics_targets` and `victoriametrics_static_targets_files` values;
- added the shared `victoriametrics_auto_remove_config` inventory variable, enabled by default;
- extended Molecule coverage for default archival, preservation of desired files, and disabling the operation on an individual node.

## 1.2.0 — 2026-08-04

- added `victoriametrics_cluster_mode` with `ha` and `single_host` modes and automatic node-count and replication-factor selection;
- added a dedicated single-host cluster Molecule scenario;
- converted inventory examples to INI and added a single-host example without a separate node-address variable;
- renamed the file-SD directory to `file_sd`; the legacy `file-sd` directory is removed when the role runs;
- added scrape configuration and file-SD generation from `victoriametrics_scrape_configs`, `victoriametrics_targets`, and `victoriametrics_static_targets_files`;
- added alert and recording rule generation/copying from `victoriametrics_alert_rules`, `victoriametrics_records`, `victoriametrics_alert_rules_files`, and `victoriametrics_records_files`;
- added validation for generated configuration and every rule file;
- extended Molecule coverage for inventory variables, target templates, and copied rule files.

## 1.1.1 — 2026-08-03

- install the `yum versionlock` plugin in a dedicated mandatory task before using versionlock.

## 1.1.0 — 2026-08-03

- added `vmalert` to every node;
- routed vmalert datasource, remote read, and recording-rule writes through the vmauth balancer;
- protected backend component GUI/API endpoints with separate internal Basic Auth;
- added scrape.d, file SD, recording-rule, and alert-rule directories;
- extended Molecule coverage for GUI authentication and the full recording-rule flow.

## 1.0.0 — 2026-07-22

- added a three-node RedOS 7 role;
- added `vmagent`, `vmstorage`, `vmselect`, `vminsert`, and `vmauth` to every node;
- added RF=2, read/write separation, and vmauth backend load balancing;
- added version locking, systemd, logrotate, and local/HashiCorp Vault TLS sources;
- added a Molecule scenario covering writes, reads, and one backend-node failure.
