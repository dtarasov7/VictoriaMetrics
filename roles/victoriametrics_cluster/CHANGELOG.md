# История изменений

## 1.0.0 — 2026-07-22

- добавлена трёхузловая роль для RedOS 7;
- добавлены `vmagent`, `vmstorage`, `vmselect`, `vminsert` и `vmauth` на каждом узле;
- добавлены RF=2, read/write-разделение и балансировка в `vmauth`;
- добавлены versionlock, systemd, logrotate, TLS из локальных файлов или HashiCorp Vault;
- добавлен Molecule-сценарий с записью, чтением и отказом одного backend-узла.

