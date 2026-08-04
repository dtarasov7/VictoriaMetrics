# Changelog

## 1.2.0 — 2026-08-04

- added unchanged-inventory compatibility with the previous Prometheus role variables;
- mapped scrape configuration and file SD to vmagent, and alert/recording rules and Alertmanager settings to vmalert;
- added validation for generated configuration and every rule file;
- extended Molecule coverage for legacy `prometheus_*` variables, target templates, and copied rule files.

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
