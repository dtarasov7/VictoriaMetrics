# История изменений

## 1.5.0 — 2026-08-25

- добавлена опциональная маршрутизация через любой `vmauth` к конкретному экземпляру backend-компонента по пути `/diag/<компонент>/<inventory_hostname>/`;
- добавлены отдельная диагностическая учётная запись, проверка её секрета и уникальные `http.pathPrefix` для `vmagent`, `vmalert`, `vmstorage`, `vminsert` и `vmselect`;
- штатные балансируемые write/query и GUI-маршруты адаптированы к диагностическим префиксам без включения TLS на backend-соединениях;
- Molecule проверяет одинаковую детерминированную маршрутизацию со всех экземпляров `vmauth`, а одноузловой сценарий — диагностический доступ через HTTPS.

## 1.4.0 — 2026-08-07

- добавлена отдельная переменная `victoriametrics_cluster_name` для метки `cluster`; `victoriametrics_cluster_group` теперь используется только для выбора inventory-группы;
- scrape встроенных метрик `vmauth` переключается на HTTPS и проверяет сертификат через настроенные CA и TLS server name при `victoriametrics_cluster_https=true`;
- Molecule проверяет независимое имя кластера и TLS-сбор метрик `vmauth`.

## 1.3.0 — 2026-08-07

- добавлено автоматическое переименование устаревших file SD-файлов в `.bak` по текущим `victoriametrics_targets` и `victoriametrics_static_targets_files`;
- добавлена общая inventory-переменная `victoriametrics_auto_remove_config`, включённая по умолчанию;
- Molecule проверяет стандартное архивирование, сохранение актуальных файлов и отключение операции на отдельном узле.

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
