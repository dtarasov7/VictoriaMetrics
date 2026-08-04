# Changelog

## 1.1.0 — 2026-08-04

- added unchanged-inventory compatibility with the previous Prometheus role variables;
- mapped scrape configuration and file SD to vmagent, and alert/recording rules and Alertmanager settings to vmalert;
- added validation for generated configuration and every rule file;
- extended Molecule coverage for legacy `prometheus_*` variables, target templates, and copied rule files.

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
