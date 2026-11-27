# Changelog

## 1.11.0 — 2026-11-26

- Added the optional per-user `allow_metadata` flag for filtered vmauth readers.
- With Ansible's linear strategy, an installation failure on any node aborts the deployment for the whole group.
- Select the versionlock package and CLI from the package manager. Red OS 7 with DNF uses `python3-dnf-plugin-versionlock`.
- Added an optional external Remote Write thinning route through dedicated vmagent instances on the cluster nodes. It supports last-sample selection and stream aggregation rules with optional metric name preservation.
- Added a three-node Red OS 7 deployment example, `vmauth` profiles, a Grafana scrape job, and an external Prometheus installer with direct and thinned write modes.

## 1.10.0 — 2026-10-27

- added personal administrators with explicit permissions and node restrictions; default `admin-vim` has all ten supported permissions;
- protected backend administrative APIs with operation keys in 0600 files and separate administrator password/API seed variables;
- routed administrative requests to one specific backend without HTTP-status retries; enabled per-admin access logs on 1.146.0;
- extended secret-redacted dry previews and vmauth-only backend protection checks requiring a full run for key rotation;
- expanded API, dry, tag and Molecule verification for both supported versions.

## 1.9.1 — 2026-10-27

- enable the GUI account by default, requiring a distinct password from inventory, group_vars or Vault;
- include a separate GUI secret variable in inventory examples; the account can still be disabled.

## 1.9.0 — 2026-10-27

- restrict Grafana to explicit read APIs and provide a separate opt-in GUI account;
- restrict instance diagnostics to explicit read operations and deny maintenance endpoints;
- add per-account access logging on 1.146.0 with version and status-code validation;
- add opt-in invalid-token logging (disabled by default) and a cluster-scoped vmalert rule based on the error counter;
- test GUI assets, denied operations, path traversal and isolated vmauth tag updates.

## 1.8.0 — 2026-10-27

- select VictoriaMetrics OSS 1.130.0 or 1.146.0 using one inventory variable;
- install the selected product version without an RPM release and refresh outdated version locks;
- verify binary versions before configuration, including standalone vmauth tag runs;
- use VM_TEST_VERSION consistently for Molecule preparation and role configuration.

## 1.7.0 — 2026-10-23

- Added read-only vmauth users with two-level AND/OR, global exclusions, strict validation and bounded expansion.
- Added the vmauth-only tag and a separate dry mode with controller-side change reports.
- Additional accounts accept URL parameters only, preventing form-body filter bypass on 1.130.0.
- Separated incoming vmauth TLS from internal HTTP HTTPS; native storage ports 8400/8401 remain unencrypted.
- Validate authorization candidates before atomic replacement.

## 1.6.0 — 2026-10-22

- all vmagent instances scrape the same backend targets with stable target labels; vmauth internal metrics remain local;
- HA scrape, rule evaluation and storage/query deduplication default to a common 15s resolution;
- per-instance diagnostics are enabled by default; a separate diagnostics secret is required.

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
