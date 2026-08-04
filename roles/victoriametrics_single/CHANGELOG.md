# История изменений

## 1.1.0 — 2026-08-04

- добавлена совместимость с inventory-переменными прежней роли Prometheus без изменения inventory;
- генерация scrape-конфигурации и file SD перенесена в `vmagent`, alert/recording rules и Alertmanager — в `vmalert`;
- добавлена проверка сгенерированной конфигурации и всех файлов правил;
- Molecule проверяет старые `prometheus_*` переменные, шаблоны targets и готовые rule-файлы.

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
