# Changelog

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
