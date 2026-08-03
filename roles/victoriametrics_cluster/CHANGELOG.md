# История изменений

## 1.1.1 — 2026-08-03

- плагин `yum versionlock` теперь устанавливается отдельной обязательной задачей до использования versionlock.

## 1.1.0 — 2026-08-03

- добавлен `vmalert` на каждом узле;
- чтение, remote read и запись recording rules `vmalert` направлены через балансировщик `vmauth`;
- GUI/API backend-компонентов защищены отдельной внутренней Basic Auth учётной записью;
- добавлены каталоги scrape.d, file SD, recording rules и alert rules;
- Molecule проверяет защиту GUI и полный recording-rule поток.

## 1.0.0 — 2026-07-22

- добавлена трёхузловая роль для RedOS 7;
- добавлены `vmagent`, `vmstorage`, `vmselect`, `vminsert` и `vmauth` на каждом узле;
- добавлены RF=2, read/write-разделение и балансировка в `vmauth`;
- добавлены versionlock, systemd, logrotate, TLS из локальных файлов или HashiCorp Vault;
- добавлен Molecule-сценарий с записью, чтением и отказом одного backend-узла.
