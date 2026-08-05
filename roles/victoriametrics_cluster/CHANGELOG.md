# История изменений

## 1.2.0 — 2026-08-04

- добавлена переменная `victoriametrics_cluster_mode` с режимами `ha` и `single_host`, автоматическим выбором числа узлов и replication factor;
- добавлен отдельный Molecule-сценарий одноузлового кластера;
- примеры inventory переведены в формат INI; добавлен пример одноузлового кластера без отдельной переменной адреса узла;
- каталог file SD переименован в `file_sd`; прежний каталог `file-sd` удаляется при выполнении роли;
- добавлена генерация scrape-конфигурации и file SD из переменных `victoriametrics_scrape_configs`, `victoriametrics_targets` и `victoriametrics_static_targets_files`;
- добавлена генерация и копирование alert/recording rules из переменных `victoriametrics_alert_rules`, `victoriametrics_records`, `victoriametrics_alert_rules_files` и `victoriametrics_records_files`;
- добавлена проверка сгенерированной конфигурации и всех файлов правил;
- Molecule проверяет inventory-переменные, шаблоны targets и готовые rule-файлы.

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
