# Changelog

## 1.2.0 — 2026-08-07

- added automatic `.bak` renaming for stale file-SD files based on the current `victoriametrics_targets` and `victoriametrics_static_targets_files` values;
- added the shared `victoriametrics_auto_remove_config` inventory variable, enabled by default;
- extended Molecule coverage for archiving stale file-SD files while preserving desired files.

## 1.1.0 — 2026-08-04

- renamed the file-SD directory to `file_sd`; the legacy `file-sd` directory is removed when the role runs;
- added scrape configuration and file-SD generation from `victoriametrics_scrape_configs`, `victoriametrics_targets`, and `victoriametrics_static_targets_files`;
- added alert and recording rule generation/copying from `victoriametrics_alert_rules`, `victoriametrics_records`, `victoriametrics_alert_rules_files`, and `victoriametrics_records_files`;
- added validation for generated configuration and every rule file;
- extended Molecule coverage for inventory variables, target templates, and copied rule files.

## 1.0.1 — 2026-08-03

- install the `yum versionlock` plugin in a dedicated mandatory task before using versionlock.

## 1.0.0 — 2026-08-03

- added the single-node role for RedOS 7 and compatible EL7+ systems;
- added `victoria-metrics`, `vmagent`, `vmalert`, and `vmauth`;
- protected component GUI/API endpoints with separate internal Basic Auth;
- routed vmalert reads and writes through vmauth;
- added scrape.d, file SD, recording-rule, and alert-rule directories;
- added version locking, systemd, logrotate, and local/HashiCorp Vault TLS sources;
- added a Molecule scenario covering idempotence and the full recording-rule flow.
