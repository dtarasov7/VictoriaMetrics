# Соответствие роли и архитектуры VictoriaMetrics

Сравнение [архитектуры](all-schemes.md) с `roles/victoriametrics_cluster` для трёх узлов и tenant 0. Параметры из inventory могут переопределять defaults; фактическое развёртывание проверяется отдельно.

| № | Вопрос | Состояние |
| --- | --- | --- |
| 1 | Клиентские URL | Соответствуют: короткие пути, backend-префиксы добавляет vmauth |
| 2 | Endpoints и TLS | Соответствуют: точные пути, backend Basic Auth, локальный listener vmauth |
| 3 | HA сбора | Соответствует для встроенных backend jobs; внешние цели определяются inventory |
| 4 | Дедупликация | Единая политика 15s; пользовательские потоки и правила требуют согласования |
| 5 | Лимит очереди | Не определён численно; отложено |
| 6 | Диагностика | Включена по умолчанию; HTTPS настраивается отдельно |
| 7 | Версия | Архитектура 1.130.0 — текущая версия REDOS; изменение отложено |

## 1. Клиентские URL

Архитектура и роль используют базовый URL vmauth для datasource/remoteRead/remoteWrite vmalert и `/api/v1/write` для vmagent. Tenant 0 определяется учётной записью; vmauth добавляет backend-префиксы `/diag/<компонент>/<узел>/select/0/prometheus` или `/diag/<компонент>/<узел>/insert/0/prometheus`. Клиенты эти префиксы не передают.

**Вывод:** расхождения нет. Централизованное определение tenant и backend-пути в vmauth соответствует выбранной модели доступа.

Основание: [defaults/main.yml](roles/victoriametrics_cluster/defaults/main.yml), [vmauth.yml.j2](roles/victoriametrics_cluster/templates/vmauth.yml.j2), разделы 6.8 и 13.3 архитектуры.

## 2. Служебные endpoints и TLS

Пять backend-компонентов используют HTTP Basic Auth и `/diag/<компонент>/<узел>/metrics`. Внутренний listener vmauth остаётся на `127.0.0.1:8426`; его опрашивает только локальный агент. При включённом TLS listener опрашивается по HTTPS с CA и проверкой имени своего узла. Локальные клиенты записи и чтения используют HTTP на loopback :8427 либо HTTPS по имени своего узла.

**Вывод:** расхождения нет. Loopback ограничивает доступ к внутренним API vmauth; его метрики составляют явное исключение из общего HA scrape.

Основание: [component.env.j2](roles/victoriametrics_cluster/templates/component.env.j2), [vmagent-promscrape.yml.j2](roles/victoriametrics_cluster/templates/vmagent-promscrape.yml.j2), раздел 13.2 архитектуры.

## 3. Область сбора vmagent и labels

Каждый агент получает цели vmstorage, vminsert, vmselect, vmagent и vmalert всех узлов inventory-группы. `job` определяется компонентом, `node` — целевым узлом, `instance` — именем целевого узла и портом. Labels одной цели совпадают у всех сборщиков. Для внутреннего listener vmauth действует исключение пункта 2.

Внешние цели задаются через inventory: для HA у всех агентов должны совпадать цели, интервалы и итоговые labels. При непустом `victoriametrics_scrape_configs` встроенный job `file-sd` не создаётся; дополнительные jobs должны явно подключать файлы из `victoriametrics_targets`.

**Вывод:** встроенный HA scrape соответствует архитектуре. Соответствие внешнего сбора зависит от inventory и доступа всех агентов к целям.

Основание: [vmagent-promscrape.yml.j2](roles/victoriametrics_cluster/templates/vmagent-promscrape.yml.j2), разделы 13.2–13.4 архитектуры.

## 4. Дедупликация

Общая политика архитектуры и defaults роли: scrape `15s`, vmalert evaluation `15s`, `dedup.minScrapeInterval=15s` на vmselect и vmstorage. Сохраняется одна точка ряда за дискретный 15-секундный интервал. Группы правил также должны использовать 15s. Явные overrides интервалов в пользовательских конфигурациях не переписываются ролью.

**Вывод:** defaults соответствуют архитектуре. Внешние Remote Write потоки, дополнительные jobs и rule-файлы необходимо проверить до развёртывания: более частые данные теряют исходную частоту. Изменять окно отдельно от этих потоков нельзя.

Основание: [defaults/main.yml](roles/victoriametrics_cluster/defaults/main.yml), [component.env.j2](roles/victoriametrics_cluster/templates/component.env.j2), разделы 6.6 и 13.4 архитектуры; [дедупликация VictoriaMetrics](https://docs.victoriametrics.com/victoriametrics/cluster-victoriametrics/#deduplication).

## 5. Лимит очереди vmagent

Архитектура предусматривает ограниченную очередь, но не задаёт числовой размер. Роль задаёт `remoteWrite.tmpDataPath`, не передавая явный `remoteWrite.maxDiskUsagePerURL`.

**Вывод:** рассчитанный лимит не подтверждён; вопрос отложен. Размер определяется скоростью поступления, допустимым перерывом доставки и доступным диском. Для задания достаточно существующей `victoriametrics_cluster_vmagent_extra_args`.

Основание: [component.env.j2](roles/victoriametrics_cluster/templates/component.env.j2), раздел 13.5 архитектуры.

## 6. Активация адресной диагностики

`victoriametrics_cluster_diagnostics_enabled=true` по умолчанию. Требуется отдельный пароль диагностики. `victoriametrics_cluster_https=false` по умолчанию; HTTPS-доступ, предусмотренный архитектурой, требует включения TLS и предоставления сертификатов в inventory.

**Вывод:** диагностика включена в базовую конфигурацию. Для HTTPS-входа необходимо задать параметры конкретной установки; публикация диагностического доступа по HTTP не соответствует архитектуре. Имена узлов в архитектуре должны совпадать с именами inventory, по которым формируются маршруты.

Основание: [defaults/main.yml](roles/victoriametrics_cluster/defaults/main.yml), [pre-req.yml](roles/victoriametrics_cluster/tasks/pre-req.yml), раздел 5 архитектуры.

## 7. Версия

Архитектура рассчитана на VictoriaMetrics `1.130.0` — текущую доступную версию в REDOS. В роли версия пакета явно не задана; выбирается версия репозитория, установленный пакет фиксируется versionlock.

**Вывод:** изменение отложено. Появление новой версии в репозитории требует оценки её влияния на архитектуру; versionlock сам по себе не выбирает версию при первой установке. Изменение архитектурной версии и параметров установки сейчас не требуется.

Основание: [defaults/main.yml](roles/victoriametrics_cluster/defaults/main.yml), [install.yml](roles/victoriametrics_cluster/tasks/install.yml).
