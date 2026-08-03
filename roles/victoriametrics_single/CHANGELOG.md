# История изменений

## 1.0.1 — 2026-08-03

- плагин `yum versionlock` теперь устанавливается отдельной обязательной задачей до использования versionlock.

## 1.0.0 — 2026-08-03

- добавлена single-node роль для RedOS 7 и совместимых EL7+ систем;
- добавлены `victoria-metrics`, `vmagent`, `vmalert` и `vmauth`;
- GUI/API компонентов защищены отдельной внутренней Basic Auth учётной записью;
- `vmalert` читает и пишет через `vmauth`;
- добавлены каталоги scrape.d, file SD, recording rules и alert rules;
- добавлены versionlock, systemd, logrotate, TLS из локальных файлов или HashiCorp Vault;
- добавлен Molecule-сценарий с проверкой идемпотентности и полного recording-rule потока.
