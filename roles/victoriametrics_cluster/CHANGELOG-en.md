# Changelog

## 1.0.0 — 2026-07-22

- added a three-node RedOS 7 role;
- added `vmagent`, `vmstorage`, `vmselect`, `vminsert`, and `vmauth` to every node;
- added RF=2, read/write separation, and vmauth backend load balancing;
- added version locking, systemd, logrotate, and local/HashiCorp Vault TLS sources;
- added a Molecule scenario covering writes, reads, and one backend-node failure.

