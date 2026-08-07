# История изменений

## 1.2.0 — 2026-08-07

- добавлено автоматическое переименование устаревших file SD-файлов в `.bak` по текущим `victoriametrics_targets` и `victoriametrics_static_targets_files`;
- добавлена общая inventory-переменная `victoriametrics_auto_remove_config`, включённая по умолчанию;
- Molecule проверяет архивирование устаревших и сохранение актуальных file SD-файлов.

## 1.1.0 — 2026-08-04

- пример inventory переведён в формат INI;
- каталог file SD переименован в `file_sd`; прежний каталог `file-sd` удаляется при выполнении роли;
- добавлена генерация scrape-конфигурации и file SD из переменных `victoriametrics_scrape_configs`, `victoriametrics_targets` и `victoriametrics_static_targets_files`;
- добавлена генерация и копирование alert/recording rules из переменных `victoriametrics_alert_rules`, `victoriametrics_records`, `victoriametrics_alert_rules_files` и `victoriametrics_records_files`;
- добавлена проверка сгенерированной конфигурации и всех файлов правил;
- Molecule проверяет inventory-переменные, шаблоны targets и готовые rule-файлы.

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
