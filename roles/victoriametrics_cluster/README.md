# Ansible-роль `victoriametrics_cluster`

Версия роли **1.11.0**. [История изменений](CHANGELOG.md)

Роль разворачивает кластер VictoriaMetrics на RedOS 7-совместимых хостах. На каждом узле запускаются `vmagent`, `vmstorage`, `vmselect`, `vminsert`, `vmauth` и `vmalert`. По умолчанию используются три узла и `replicationFactor=2`, поэтому кластер продолжает записывать и полностью читать данные при отказе одного `vmstorage`. Для тестовых и небольших установок роль также поддерживает кластер на одном узле без отказоустойчивости.

`vmauth` на каждом узле балансирует запросы по всем backend-узлам inventory-группы и разделяет права:

- пользователь Grafana направляется только в `vmselect` (`/select/0/prometheus/`);
- пользователь Prometheus направляется только в `vminsert` (`/insert/0/prometheus/`).
- пользователь `vmalert` направляет query/remote read в балансируемый пул `vmselect`, а remote write — в пул `vminsert`.

У всех backend-компонентов включена отдельная внутренняя Basic Auth, поэтому прямое подключение к их GUI/API не обходит `vmauth`. GUI `vmagent` и `vmalert` доступны через `vmauth` по `/vmagent/` и `/vmalert/`. Внутренние endpoints самого `vmauth` слушают только `127.0.0.1:8426`.

Включённый по умолчанию диагностический контур позволяет через любой экземпляр `vmauth` обратиться к строго заданному backend-процессу. Выбор выполняется по пути `/diag/<компонент>/<inventory_hostname>/`, а не экземпляром keepalived/IPVS, поэтому все `vmauth` используют одинаковую таблицу маршрутов из inventory. Диагностический запрос не балансируется и не переключается на другой backend.

Служебный `/health` у компонентов остаётся без авторизации согласно поведению VictoriaMetrics; он возвращает только состояние готовности и не предоставляет GUI, метрики или конфигурацию.

Для единой отказоустойчивой внешней точки входа в трёхузловой кластер нужен внешний L4/L7-балансировщик или DNS над портом `8427` всех узлов. Внутренние порты `8400`, `8401`, `8480`–`8482` не следует публиковать за пределами доверенной сети.

## Прореживание внешнего Remote Write

Функция по умолчанию выключена. Включите её в общих `group_vars` кластера и выполните полный запуск роли. Роль запускает `vmagent-thinning.service` на каждом узле из того же бинарника, что и штатный `vmagent`. У нового процесса отдельный порт, конфигурация и дисковая очередь `<data_dir>/vmagent-thinning`. Он отправляет результат через локальный `vmauth` с учётной записью обычной записи и теми же настройками TLS, что и штатный агент.

| Переменная (`victoriametrics_cluster_` + имя) | По умолчанию | Назначение |
| --- | --- | --- |
| `vmagent_thinning_enabled` | `false` | Сервис и маршрут прореживания |
| `vmagent_thinning_http_port` | `8430` | Внутренний HTTP(S)-порт выделенного агента |
| `vmagent_thinning_interval` | `30s` | Окно отбора последней точки каждой серии, например `30s` или `1m` |
| `vmagent_thinning_rules` | `[]` | Список правил потоковой агрегации vmagent. Непустой список заменяет отбор последней точки |
| `vmauth_thinning_username` | `prometheus-thinned` | Учётная запись для прореживания |
| `password_thinning` | `CHANGE_ME` | Отдельный пароль от 12 символов из inventory, Ansible Vault или HashiCorp Vault |

Внешний Prometheus сохраняет локальный `scrape_interval: 15s`. В его `remote_write` используйте существующий URL `vmauth` с путём `/api/v1/write` и учётную запись `prometheus-thinned`. Существующая учётная запись `prometheus` по-прежнему направляет запросы напрямую в `vminsert` без дополнительного прореживания.

По умолчанию выделенный агент сохраняет имена и метки и отправляет последнюю точку каждого окна. Для максимума по всем входным точкам задайте правило. Для среднего используйте `outputs: [avg]`.

```yaml
victoriametrics_cluster_vmagent_thinning_enabled: true
victoriametrics_cluster_password_thinning: "{{ vault_prometheus_thinned_password }}"
victoriametrics_cluster_vmagent_thinning_rules:
  - match: cpu_usage_percent
    interval: 1m
    outputs: [max]
    keep_metric_names: true
```

При использовании правил серии, которым не соответствует ни одно правило, проходят без изменений. Для одной серии в одном тенанте выбирайте один маршрут или различайте исходные и агрегированные данные по имени либо меткам.

Все экземпляры `vmauth` используют `first_available` с одним порядком агентов по имени узла в инвентаре. Текущее окно агрегации хранится в памяти выбранного агента, поэтому переключение при отказе может дать неполное окно. Ограничьте доступ к внутреннему порту агента сетью кластера. Полный запуск роли с `vmagent_thinning_enabled: false` убирает маршрут и сервис, сохраняя его дисковую очередь.

## Требования

- Ansible Core 2.14 или новее;
- три хоста в inventory-группе `victoriametrics_cluster` для режима `ha` или один хост для `single_host`;
- RedOS 7 или совместимая EL7+ система с systemd;
- RPM-репозиторий, содержащий пакеты со всеми шестью бинарниками (имена пакетов переопределяются);
- для многоузловой установки — сетевой доступ между узлами по TCP 8400, 8401, 8480, 8481 и 8482;
- внешний доступ к TCP 8427 (`vmauth`); TCP 8880 (`vmalert`) наружу публиковать не нужно.

## Каталоги конфигурации

```text
/etc/victoriametrics/
├── vmagent/
│   ├── vmagent.yml
│   ├── scrape.d/
│   └── file_sd/
└── vmalert/
    └── rules/
        ├── recording/
        └── alerts/
```

`vmagent.yml` подключает YAML-файлы дополнительных scrape jobs из `scrape.d` и YAML/JSON targets из `file_sd`. `vmalert` читает YAML-файлы из обоих каталогов правил. При выполнении роли прежний каталог `file-sd` удаляется.

## Основные переменные

| Переменная | По умолчанию | Назначение |
|---|---:|---|
| `victoriametrics_cluster_group` | `victoriametrics_cluster` | Inventory-группа кластера |
| `victoriametrics_cluster_name` | `victoriametrics_cluster` | Значение метки `cluster` у метрик встроенных scrape jobs |
| `victoriametrics_cluster_mode` | `ha` | Режим топологии: `ha` или `single_host` |
| `victoriametrics_cluster_required_nodes` | вычисляется | `3` для `ha`, `1` для `single_host`; отдельно не переопределяется |
| `victoriametrics_cluster_replication_factor` | вычисляется | `2` для `ha`, `1` для `single_host`; отдельно не переопределяется |
| `victoriametrics_cluster_account_id` | `0` | Tenant/account ID в URL VictoriaMetrics |
| `victoriametrics_cluster_bind_address` | `0.0.0.0` | Адрес прослушивания компонентов |
| `victoriametrics_cluster_packages` | `[victoria-metrics-cluster]` | Пакеты из репозитория RedOS 7 |
| `victoriametrics_cluster_version` | `1.130.0` | Версия VictoriaMetrics OSS: `1.130.0` или `1.146.0`; выбирается в inventory |
| `victoriametrics_cluster_manage_package` | `true` | Устанавливать и удалять пакеты |
| `victoriametrics_cluster_versionlock_enabled` | `true` | Устанавливать плагин versionlock и фиксировать установленную версию |
| `victoriametrics_cluster_versionlock_command` | `dnf` или `yum` | Команда выбирается по Ansible-факту `pkg_mgr` |
| `victoriametrics_cluster_versionlock_package` | `python3-dnf-plugin-versionlock` для DNF, `yum-plugin-versionlock` для YUM | Пакет плагина |
| `victoriametrics_cluster_user` | `victoriametrics` | Системный пользователь |
| `victoriametrics_cluster_config_dir` | `/etc/victoriametrics` | Конфигурация |
| `victoriametrics_cluster_data_dir` | `/srv/victoriametrics` | Данные, кеш и очередь vmagent |
| `victoriametrics_cluster_log_dir` | `/var/log/victoriametrics` | Каталог логов и logrotate |
| `victoriametrics_cluster_retention_period` | `12` | Retention для vmstorage |
| `victoriametrics_cluster_dedup_min_scrape_interval` | `15s` | Общее окно дедупликации HA scrape, rules и RF-копий |
| `victoriametrics_cluster_vmagent_scrape_interval` | `15s` | Интервал общего сбора метрик компонентов |
| `victoriametrics_cluster_vmalert_http_port` | `8880` | HTTP-порт vmalert |
| `victoriametrics_cluster_vmalert_notifier_urls` | `[]` | URL Alertmanager |
| `victoriametrics_cluster_diagnostics_enabled` | `true` | Включить адресные диагностические маршруты через `vmauth` |
| `victoriametrics_cluster_diagnostics_path_prefix` | `/diag` | Общий URL-префикс диагностических маршрутов |
| `victoriametrics_cluster_vmauth_grafana_username` | `grafana` | Read-only пользователь Grafana |
| `victoriametrics_cluster_vmauth_prometheus_username` | `prometheus` | Write-only пользователь Prometheus/vmagent |
| `victoriametrics_cluster_vmauth_vmalert_username` | `vmalert` | Внутренний пользователь vmalert |
| `victoriametrics_cluster_vmauth_diagnostics_username` | `diagnostics` | Пользователь адресной диагностики backend-компонентов |
| `victoriametrics_cluster_backend_username` | `victoriametrics-internal` | Пользователь прямых backend-портов |
| `victoriametrics_cluster_password_grafana` | `CHANGE_ME` | Пароль Grafana, минимум 12 символов |
| `victoriametrics_cluster_password_prometheus` | `CHANGE_ME` | Отдельный пароль Prometheus, минимум 12 символов |
| `victoriametrics_cluster_password_vmalert` | `CHANGE_ME` | Отдельный пароль vmalert |
| `victoriametrics_cluster_password_diagnostics` | `CHANGE_ME` | Отдельный пароль диагностики, минимум 12 символов |
| `victoriametrics_cluster_password_backend` | `CHANGE_ME` | Внутренний пароль backend-компонентов |
| `victoriametrics_cluster_https` | `false` | TLS termination на vmauth |
| `victoriametrics_cluster_local_certs_path` | `./certs/` | Локальный источник сертификатов |
| `victoriametrics_cluster_hashi_vault_path` | пусто | HashiCorp Vault path; пусто выбирает локальные файлы |
| `victoriametrics_cluster_no_log` | `true` | Скрывать задачи с секретами |

Пути бинарников задаются переменными `victoriametrics_cluster_<component>_binary`. Дополнительные флаги задаются списками `victoriametrics_cluster_<component>_extra_args` для каждого из шести компонентов. Для нативных соединений и HTTP без TLS роль использует `ansible_host`, а если он не задан — имя хоста из inventory. Для внутреннего HTTPS по умолчанию используется inventory hostname, соответствующий SAN сертификата. Необязательная host variable `victoriametrics_cluster_node_address` нужна только для отдельного адреса межузлового трафика, когда он отличается от management-адреса `ansible_host`, например на узле с несколькими сетевыми интерфейсами.

Остальные переменные:

| Переменная | Назначение |
|---|---|
| `victoriametrics_cluster_supported_distributions`, `victoriametrics_cluster_minimum_os_major_version` | Разрешённые ОС и минимальная major-версия |
| `victoriametrics_cluster_prerequisite_packages` | Системные зависимости помимо отдельно устанавливаемого плагина versionlock |
| `victoriametrics_cluster_group_name` | Системная группа процесса |
| `victoriametrics_cluster_vmagent_config_dir`, `victoriametrics_cluster_vmagent_config_file`, `victoriametrics_cluster_vmagent_scrape_config_dir`, `victoriametrics_cluster_vmagent_file_sd_dir` | Пути основной конфигурации, scrape fragments и file SD |
| `victoriametrics_cluster_vmalert_config_dir`, `victoriametrics_cluster_vmalert_rules_dir`, `victoriametrics_cluster_vmalert_recording_rules_dir`, `victoriametrics_cluster_vmalert_alert_rules_dir` | Пути правил vmalert |
| `victoriametrics_cluster_log_archive_dir`, `victoriametrics_cluster_ssl_dir`, `victoriametrics_cluster_systemd_dir`, `victoriametrics_cluster_logrotate_file` | Управляемые системные пути |
| `victoriametrics_cluster_vmagent_binary`, `victoriametrics_cluster_vmstorage_binary`, `victoriametrics_cluster_vmselect_binary`, `victoriametrics_cluster_vminsert_binary`, `victoriametrics_cluster_vmauth_binary`, `victoriametrics_cluster_vmalert_binary` | Пути шести исполняемых файлов |
| `victoriametrics_cluster_components` | Внутренний упорядоченный список сервисов |
| `victoriametrics_cluster_vmstorage_http_port`, `victoriametrics_cluster_vmstorage_vminsert_port`, `victoriametrics_cluster_vmstorage_vmselect_port` | HTTP и cluster-порты `vmstorage` |
| `victoriametrics_cluster_vminsert_http_port`, `victoriametrics_cluster_vmselect_http_port`, `victoriametrics_cluster_vmauth_http_port`, `victoriametrics_cluster_vmauth_internal_http_port`, `victoriametrics_cluster_vmagent_http_port`, `victoriametrics_cluster_vmalert_http_port` | HTTP-порты остальных компонентов |
| `victoriametrics_cluster_vmstorage_extra_args`, `victoriametrics_cluster_vminsert_extra_args`, `victoriametrics_cluster_vmselect_extra_args`, `victoriametrics_cluster_vmauth_extra_args`, `victoriametrics_cluster_vmagent_extra_args`, `victoriametrics_cluster_vmalert_extra_args` | Списки дополнительных CLI-флагов |
| `victoriametrics_cluster_vmagent_remote_write_url` | Локальная remote-write точка `vmauth` для `vmagent` |
| `victoriametrics_cluster_vmagent_config_check_interval`, `victoriametrics_cluster_vmagent_file_sd_check_interval` | Интервалы перезагрузки scrape-конфигурации и file SD |
| `victoriametrics_cluster_vmauth_url`, `victoriametrics_cluster_vmalert_datasource_url`, `victoriametrics_cluster_vmalert_remote_read_url`, `victoriametrics_cluster_vmalert_remote_write_url` | Подключения vmalert через vmauth |
| `victoriametrics_cluster_vmalert_config_check_interval`, `victoriametrics_cluster_vmalert_rule_patterns`, `victoriametrics_cluster_vmalert_notifier_urls` | Перезагрузка, glob-пути правил и Alertmanager endpoints |
| `victoriametrics_cluster_vmagent_remote_write_tls_server_name`, `victoriametrics_cluster_vmauth_scrape_tls_server_name`, `victoriametrics_cluster_vmalert_tls_server_name` | TLS ServerName внутренних клиентов и scrape job `vmauth` |
| `victoriametrics_cluster_backend_password_file`, `victoriametrics_cluster_vmagent_remote_write_password_file`, `victoriametrics_cluster_vmalert_password_file` | Файлы паролей процессов |
| `victoriametrics_cluster_hashi_vault_path_password` | Базовый Vault path для паролей |
| `victoriametrics_cluster_hashi_vault_path_root`, `victoriametrics_cluster_hashi_vault_path_certificates` | Vault paths корневого и узлового сертификатов |
| `victoriametrics_cluster_certfile`, `victoriametrics_cluster_cerkeyfile`, `victoriametrics_cluster_cacertfile` | Имена сертификата, ключа и CA |
| `victoriametrics_cluster_certificate_items`, `victoriametrics_cluster_certificates` | Подготовленный список TLS-файлов; обычно не переопределяется |

## Конфигурация vmagent и vmalert из inventory

Роль обрабатывает следующие общие переменные. Они имеют одинаковые имена для cluster и single-node ролей:

| Переменная | По умолчанию | Результат |
|---|---:|---|
| `victoriametrics_scrape_configs` | `[]` | scrape jobs в `vmagent.yml` |
| `victoriametrics_targets` | `{}` | файлы `<имя>.yml` в `vmagent/file_sd` |
| `victoriametrics_static_targets_files` | `[]` | шаблоны с Ansible controller, отрисованные в `vmagent/file_sd` |
| `victoriametrics_auto_remove_config` | `true` | переименовывать отсутствующие в текущей конфигурации file SD-файлы в `<имя>.bak` |
| `victoriametrics_alert_rules` | `[]` | `vmalert/rules/alerts/ansible_managed.rules` |
| `victoriametrics_records` | `[]` | `vmalert/rules/recording/ansible_managed.records` |
| `victoriametrics_alert_rules_files` | `[]` | готовые alert rules с controller, скопированные в каталог alerts |
| `victoriametrics_records_files` | `[]` | готовые recording rules с controller, скопированные в каталог recording |

Значения `victoriametrics_scrape_configs` записываются как есть, поэтому пути к file SD в них должны указывать на `victoriametrics_cluster_vmagent_file_sd_dir`. При пустом списке роль создаёт стандартный job `file-sd`, читающий все YAML/JSON-файлы из управляемого каталога. Конфигурация `vmagent` и каждый сгенерированный или скопированный файл правил проверяются соответствующим бинарником до перезапуска сервисов.

При `victoriametrics_auto_remove_config=true` роль перед развёртыванием targets сравнивает активные `*.yml`, `*.yaml` и `*.json` в `file_sd` с именами из `victoriametrics_targets` и текущего набора файлов `victoriametrics_static_targets_files`. Файлы, которых больше нет в этих источниках, переименовываются в `<исходное-имя>.bak` и перестают загружаться `vmagent`. Существующие `.bak`-файлы не обрабатываются. Значение `false` полностью отключает эту операцию.

Если `victoriametrics_cluster_vmalert_notifier_urls` пуст, `vmalert` запускается с `-notifier.blackhole`; при наличии URL каждый из них передаётся через `-notifier.url`.

## Inventory

### Кластер из трёх узлов

`inventory.ini`:

```ini
[victoriametrics_cluster]
vm01 ansible_host=10.20.30.11
vm02 ansible_host=10.20.30.12
vm03 ansible_host=10.20.30.13

[victoriametrics_cluster:vars]
victoriametrics_cluster_mode=ha
victoriametrics_cluster_name=production
victoriametrics_auto_remove_config=true
victoriametrics_cluster_https=true
victoriametrics_cluster_diagnostics_enabled=true
victoriametrics_cluster_packages=["victoria-metrics-cluster-redos7"]
victoriametrics_cluster_version=1.130.0
victoriametrics_cluster_vmauth_gui_enabled=true
victoriametrics_cluster_password_gui={{ vault_vm_gui_password }}
victoriametrics_cluster_password_admin_vim={{ vault_vm_admin_vim_password }}
victoriametrics_cluster_password_admin_api={{ vault_vm_admin_api_seed }}
victoriametrics_cluster_password_grafana={{ vault_vm_grafana_password }}
victoriametrics_cluster_password_prometheus={{ vault_vm_prometheus_password }}
victoriametrics_cluster_password_vmalert={{ vault_vm_vmalert_password }}
victoriametrics_cluster_password_diagnostics={{ vault_vm_diagnostics_password }}
victoriametrics_cluster_password_backend={{ vault_vm_backend_password }}
```

### Кластер на одном узле

`inventory.ini`:

```ini
[victoriametrics_cluster]
vm01 ansible_host=10.20.30.11

[victoriametrics_cluster:vars]
victoriametrics_cluster_mode=single_host
victoriametrics_cluster_name=development
victoriametrics_auto_remove_config=true
victoriametrics_cluster_packages=["victoria-metrics-cluster-redos7"]
victoriametrics_cluster_version=1.130.0
victoriametrics_cluster_vmauth_gui_enabled=true
victoriametrics_cluster_password_gui={{ vault_vm_gui_password }}
victoriametrics_cluster_password_admin_vim={{ vault_vm_admin_vim_password }}
victoriametrics_cluster_password_admin_api={{ vault_vm_admin_api_seed }}
victoriametrics_cluster_password_grafana={{ vault_vm_grafana_password }}
victoriametrics_cluster_password_prometheus={{ vault_vm_prometheus_password }}
victoriametrics_cluster_password_vmalert={{ vault_vm_vmalert_password }}
victoriametrics_cluster_password_backend={{ vault_vm_backend_password }}
```

В одноузловом варианте сохраняются кластерные API и разделение запросов через `vmauth`, но нет репликации данных и устойчивости к отказу узла.

Переменные `vault_vm_*` в примерах должны быть определены в зашифрованном Ansible Vault-файле, например в `group_vars/victoriametrics_cluster/vault.yml`. Вместо Ansible Vault можно использовать lookup-примеры `victoriametrics_cluster_hashi_vault_path_password` из `defaults/main.yml`, задав корректный Vault path/token.

## Playbook

```yaml
---
- name: Deploy VictoriaMetrics cluster
  hosts: victoriametrics_cluster
  become: true
  serial: 1
  roles:
    - role: victoriametrics_cluster
```

## Подключение клиентов

Внешний Prometheus:

```yaml
remote_write:
  - url: "https://victoriametrics.example.net/api/v1/write"
    basic_auth:
      username: prometheus
      password_file: /etc/prometheus/secrets/victoriametrics-password
```

Для Grafana создайте datasource типа Prometheus с URL `https://victoriametrics.example.net`, Basic Auth username `grafana` и соответствующим паролем. Дописывать `/select/0/prometheus` не нужно: это делает `vmauth`. Для браузерного GUI задайте отдельный пароль аккаунта `gui`, описанного ниже.

## Адресная диагностика компонентов

Диагностический контур включён по умолчанию. Для маршрутизации через HTTPS VIP задайте отдельный секрет и включите HTTPS:

```yaml
victoriametrics_cluster_https: true
victoriametrics_cluster_diagnostics_enabled: true
victoriametrics_cluster_vmauth_diagnostics_username: diagnostics
victoriametrics_cluster_password_diagnostics: "{{ vault_vm_diagnostics_password }}"
```

Роль создаёт маршруты для `vmagent`, `vmalert`, `vmstorage`, `vminsert` и `vmselect` на каждом узле. Идентификатор узла в URL совпадает с `inventory_hostname`:

```text
https://vmauth-vip.local/diag/vmagent/vm01/metrics
https://vmauth-vip.local/diag/vmalert/vm02/flags
https://vmauth-vip.local/diag/vmstorage/vm03/metrics
https://vmauth-vip.local/diag/vminsert/vm01/flags
https://vmauth-vip.local/diag/vmselect/vm02/metrics
```

Keepalived/IPVS может передать HTTPS-запрос любому работоспособному `vmauth`: каждый из них получает полную таблицу адресных маршрутов и направляет запрос на `victoriametrics_cluster_node_address`, `ansible_host` или inventory hostname выбранного узла. Для маршрута задан ровно один backend, поэтому недоступность выбранного экземпляра возвращает ошибку и не приводит к переключению на соседний узел.

При включении функции роль задаёт backend-компонентам соответствующие `-http.pathPrefix=/diag/<компонент>/<inventory_hostname>`, обновляет встроенные scrape jobs и штатные балансируемые маршруты. Соединение `браузер → vmauth` защищается существующим TLS, а протокол `vmauth → backend` задаёт `victoriametrics_cluster_internal_http_tls_enabled`. Диагностическая учётная запись получает только явно разрешённые операции чтения. Храните её пароль в Ansible Vault/HashiCorp Vault и используйте HTTPS. Inventory hostnames для этой функции ограничены символами `A-Z`, `a-z`, `0-9`, `.`, `_` и `-`.

## Пользователи vmauth с ограничением чтения

`victoriametrics_cluster_vmauth_read_users` — полный управляемый список дополнительных пользователей. Удаление пользователя из списка удаляет его из vmauth. Штатные учётные записи сохраняются; их имена и имя backend-пользователя зарезервированы. Для каждого нового пользователя обязательны уникальный `username`, пароль длиной от 12 символов и `access`.

```yaml
victoriametrics_cluster_vmauth_read_users:
  - username: grafana-team
    password: "{{ vault_vm_grafana_team_password }}"
    allow_metadata: false
    # Вариант HashiCorp Vault:
    # password: "{{ lookup('hashi_vault', victoriametrics_cluster_hashi_vault_path_password + ':grafana-team') }}"
    access:
      mode: include
      include:
        match: any
        rules:
          - match: all
            jobs: [node-exporter]
            metric_prefixes: [node_cpu_, node_memory_]
          - match: all
            jobs: [payments-api]
            metrics: [http_requests_total]
      exclude:
        match: any
        rules:
          - match: all
            metrics: [node_cpu_guest_seconds_total]
```

Разрешены `(node-exporter AND (node_cpu_* OR node_memory_*)) OR (payments-api AND http_requests_total)`. Затем из всего результата исключается `node_cpu_guest_seconds_total`. В `rules` оператор `match` связывает jobs и группу имён; в include/exclude он связывает правила. `all` означает AND, `any` — OR. Элементы jobs, metrics и metric_prefixes внутри своей группы объединяются OR; metrics и metric_prefixes образуют общую группу имён. Префиксы буквальные, без `*` и regex.

Режимы: `all` — полное чтение без include/exclude; `include` — непустой include и необязательный exclude; `exclude` — всё, кроме непустого exclude, без include. Исключения имеют приоритет над всеми разрешениями. Неизвестные поля, пустые условия и неверные типы приводят к ошибке до замены конфига. `victoriametrics_cluster_vmauth_max_policy_branches: 64` ограничивает развёртку AND/OR; противоречие сохраняет пустой результат и не превращается в полный доступ.

По умолчанию дополнительные пользователи получают только `/api/v1/query`, `/api/v1/query_range`, `/api/v1/series`, `/api/v1/labels`, `/api/v1/label/<label>/values` в настроенном tenant. GUI, диагностика, запись, export и произвольные пути не разрешены. В Grafana укажите **HTTP method: GET**. Для этих аккаунтов роль закрепляет `Content-Type: application/octet-stream`: vmselect игнорирует параметры тела, чтобы фильтры из form POST не могли через OR расширить серверное ограничение. POST поддерживается только с параметрами в URL. Штатные аккаунты сохраняют свою обработку POST.

Необязательный логический флаг `allow_metadata` задаётся у пользователя рядом с `access`. По умолчанию он равен `false`. Значение `true` добавляет `/api/v1/metadata` в общий список `src_paths` пользователя. API возвращает доступные в тенанте имена семейств метрик, типы, описания и единицы измерения без применения правил `access`. Фильтры продолжают действовать на запросы рядов и меток. Изменение флага можно применить тегом `vmauth`.

Оба URL-параметра `extra_filters` и `extra_filters[]` закреплены за серверными фильтрами, `merge_query_args: []` запрещает их слияние с клиентскими значениями. `extra_label` не добавляется: в 1.130.0 он пересекается с фильтрами через AND и может только сузить доступ; пустое значение приводит к ошибке API. Нельзя включать `search.ignoreExtraFiltersAtLabelsAPI`. Backend Basic Auth и сетевое ограничение прямого доступа нужны для защиты от обхода vmauth. Ограничения относятся к labels сохранённых рядов; происхождение результатов recording rules не отслеживается.

[Подробные правила и 14 примеров с генерируемыми выражениями](../../vmauth-access-policy-proposal.md).

## Настройка только vmauth и dry-отчёт

На уже установленном кластере:

```bash
ansible-playbook -i inventory.yml cluster.yml --tags vmauth
ansible-playbook -i inventory.yml cluster.yml --tags vmauth -e victoriametrics_cluster_vmauth_dry=true
```

Тег `vmauth` проверяет права и секреты, управляет `vmauth.yml`, `vmauth.env`, unit-файлом и необходимыми TLS-файлами; перезапускает только vmauth при изменении. Пакеты, backend, vmagent, vmalert, scrape-файлы и правила этим тегом не настраиваются. Запуск предполагает существующие пользователя, каталоги, бинарник и backend-аутентификацию. Кандидат авторизации проверяется `vmauth -dryRun` до атомарной замены рабочего файла.

`victoriametrics_cluster_vmauth_dry: true` — отдельный режим роли, доступный также без тега и совместно с `--check`. Он пропускает установку, изменение файлов узлов, запуск и перезапуск служб. Читает текущие файлы, проверяет inventory, рендерит желаемый результат и создаёт на **Ansible-контроллере** JSON с операциями `add`, `remove`, `change`, путём поля и значениями до/после. Пароли, токены, заголовки авторизации и содержимое сертификатов скрываются; смена секрета остаётся видна как изменение. `--check` сам по себе не включает этот режим и не создаёт отчёт.

| Переменная | Значение по умолчанию | Назначение |
| --- | --- | --- |
| `victoriametrics_cluster_vmauth_dry` | `false` | Только формирование отчёта |
| `victoriametrics_cluster_vmauth_dry_report` | `{{ playbook_dir }}/vmauth-dry/{{ inventory_hostname }}.json` | Абсолютный путь отдельного отчёта для каждого узла |
| `victoriametrics_cluster_vmauth_read_users` | `[]` | Управляемые дополнительные аккаунты чтения |
| `victoriametrics_cluster_vmauth_max_policy_branches` | `64` | Максимальное число развёрнутых ветвей |

Пример фрагмента отчёта:

```json
{
  "host": "vm01",
  "applied": false,
  "changed": true,
  "changes": [
    {"operation": "add", "path": ["vmauth.yml", "users", "new-team"], "after": {"username": "new-team", "password": "<redacted>"}},
    {"operation": "remove", "path": ["vmauth.yml", "users", "old-team"], "before": {"username": "old-team", "password": "<redacted>"}},
    {"operation": "change", "path": ["vmauth.yml", "users", "grafana", "password"], "before": "<redacted>", "after": "<redacted>"}
  ]
}
```

Новый каталог отчётов создаётся с `0700`, файлы — `0600`; права уже существующего каталога не меняются. При параллельном запуске путь должен оставаться уникальным для узла. Сравниваются авторизация, env, unit и устанавливаемые TLS-файлы. Отключение TLS не удаляет оставшиеся сертификаты. Изменения backend-файлов и чужих ролей в отчёт не входят. Режим проверяет структуру и рендеринг; запуск кандидата через установленный бинарник и работоспособность TLS выполняются при применении, поэтому отчёт не является подтверждением совместимости с произвольной версией бинарника.

## TLS

Вход vmauth и HTTP-соединения к backend настраиваются независимо:

| Переменная | По умолчанию | Что включает |
| --- | --- | --- |
| `victoriametrics_cluster_vmauth_tls_enabled` | `{{ victoriametrics_cluster_https }}` | HTTPS на входе vmauth :8427 и его внутреннем listener :8426; TLS-клиенты vmagent/vmalert и локальный scrape vmauth |
| `victoriametrics_cluster_internal_http_tls_enabled` | `false` | HTTPS на HTTP-портах vmstorage/vminsert/vmselect/vmagent/vmalert, проверку CA в vmauth и встроенных scrape jobs |
| `victoriametrics_cluster_https` | `false` | Совместимое значение по умолчанию для vmauth_tls_enabled |
| `victoriametrics_cluster_internal_http_scheme` | вычисляется | http/https для backend URL и проверки здоровья |
| `victoriametrics_cluster_tls_required` | вычисляется | Требуются сертификаты, если включён любой из двух видов TLS |

```yaml
# HTTPS на входе и внутри:
victoriametrics_cluster_vmauth_tls_enabled: true
victoriametrics_cluster_internal_http_tls_enabled: true
```

Все четыре сочетания поддерживаются. Переключатель входа vmauth относится и к подключениям vmagent/vmalert к тому же :8427. Нативные TCP-соединения vminsert/vmselect ↔ vmstorage на **8400/8401 остаются без TLS**; internal_http_tls_enabled их не изменяет. Нативный mTLS требует Enterprise и не настраивается ролью.

При любом включённом TLS роль устанавливает CA, сертификат и ключ в `/etc/victoriametrics/ssl`. Источник выбирается переменными: пустой `victoriametrics_cluster_hashi_vault_path` — файлы Ansible controller из `victoriametrics_cluster_local_certs_path`; непустой — lookup hashi_vault. Имена файлов: cacertfile, certfile, cerkeyfile с префиксом роли. Список `victoriametrics_cluster_certificates` возвращает `[]`, только если оба переключателя выключены; lookup тогда не выполняется. Одни и те же сертификат/ключ узла используются его HTTP-серверами.

Сертификат должен содержать inventory hostname в SAN. При внутреннем HTTPS backend URL и scrape targets по умолчанию используют inventory hostname; он должен разрешаться со всех узлов. Если задан `victoriametrics_cluster_node_address`, используется он, и SAN должен соответствовать этому адресу. Для нативных 8400/8401 выбор адреса остаётся прежним. Проверка сертификатов в реальных клиентах включена; имена проверки локальных клиентов vmauth задаются переменными vmagent_remote_write_tls_server_name, vmalert_tls_server_name и vmauth_scrape_tls_server_name с префиксом роли.

Меняйте TLS-переключатели **полным запуском роли**: тег vmauth не обновляет клиентов и backend-серверы. Переход HTTP↔HTTPS требует согласованного изменения серверов и клиентов; доступность на всём переходе не гарантируется. Обычные обновления выполняйте с `serial: 1`.

## Теги

- `pre-req` — проверки ОС, размера кластера, секретов и сертификатов;
- `user` — системные пользователь и группа;
- `install` — пакеты, versionlock, каталоги и проверка бинарников;
- `ssl`, `certs` — TLS-файлы компонентов;
- `vmauth` — только авторизация, env/unit и TLS-файлы vmauth либо dry-отчёт;
- `config` — конфигурация, systemd, logrotate и запуск;
- `clean` — полное удаление роли; запускается только вместе с тегом `never`, например `--tags clean`.

## Molecule

Сценарий `molecule/default` проверяет режим `ha` на трёх systemd-контейнерах: идемпотентность, отдельное имя кластера, шесть сервисов, защиту прямых GUI, одинаковую адресную маршрутизацию к выбранному backend через каждый `vmauth`, обработку `victoriametrics_*` переменных и controller-файлов, запись через `vmauth`/`vminsert`, recording rule через `vmalert` и чтение после остановки одного `vmstorage` и `vmselect`. Сценарий `molecule/single_host` проверяет запуск всех компонентов с RF=1, TLS на `vmauth`, HTTPS-сбор его метрик, диагностический доступ через HTTPS, запись и чтение на одном узле.

```bash
cd roles/victoriametrics_cluster
molecule test
molecule test -s single_host
```

Для внутреннего образа RedOS 7: `MOLECULE_IMAGE=registry.example.net/redos7-systemd-ansible:latest molecule test`.

## HA сбора и разрешение данных

Каждый агент опрашивает пять backend-компонентов на всех узлах inventory. Общие jobs называются по компоненту; labels node и instance определяют цель, а не сборщик. Применяются HTTP Basic Auth и диагностические префиксы. Только внутренний listener vmauth на loopback :8426 опрашивается локально: при остановке локального агента его метрики перестают собираться. Роль не открывает этот listener соседям. Внешние цели также необходимо одинаково настроить у всех агентов.

Значения по умолчанию: scrape_interval=15s, `victoriametrics_cluster_vmalert_evaluation_interval: "15s"` (флаг vmalert `-evaluationInterval`), dedup.minScrapeInterval=15s на vmselect/vmstorage. Группы правил и дополнительные scrape jobs должны соответствовать этой политике 15 секунд. Сохраняется одна точка ряда за дискретное 15-секундное окно; более частые входящие потоки теряют исходное разрешение. Перед изменением интервалов нужно согласовать все потоки данных. Пользовательские правила и scrape-файлы автоматически не переписываются. Диагностика требует отдельного пароля, если явно не отключена через `victoriametrics_cluster_diagnostics_enabled: false`. HTTPS остаётся отдельной настройкой; для административного доступа через недоверенную сеть его необходимо включить.

## Проверки пользователей и dry-режима

```bash
# Из корня проекта:
python3 -m unittest discover -s roles/victoriametrics_cluster/tests -v
python3 roles/victoriametrics_cluster/tests/integration_vmauth_dry.py
VM_TEST_VERSION=1.130.0 VM_TEST_BIN_DIR=/path/to/1.130/binaries python3 roles/victoriametrics_cluster/tests/integration_vmauth.py
python3 roles/victoriametrics_cluster/tests/integration_vmauth_tag.py
```

Для теста тегированного применения нужен доступ к Docker, systemd-образ из `MOLECULE_IMAGE` и тестовый vmauth в `.checks/vm-1.130/bin/vmauth-prod`. Он проверяет `--tags vmauth`, повторное применение без изменений, сохранность файлов и InvocationID остальных пяти служб, а также сохранение рабочего auth-конфига при невалидном кандидате. Остальные пять служб в этом тесте — контрольные процессы; настоящий путь записи/чтения проверяется Molecule.

`integration_vmauth.py` использует бинарники vmstorage-prod, vminsert-prod, vmselect-prod и vmauth-prod, временные локальные порты и каталог данных в `.checks`. Переменные `VM_TEST_EXTERNAL_TLS=true/false` и `VM_TEST_INTERNAL_TLS=true/false` выбирают сочетание TLS. Проверяются все 14 политик, пять API чтения, повторяющиеся фильтры, попытки обхода через тело POST и запрещённые маршруты. При TLS нужен openssl для временного тестового сертификата.

Dry-тест запускает настоящий ansible-playbook с тегом, без тега и вместе с `--check`, проверяет JSON add/remove/change, скрытие секретов и контрольные суммы файлов, включая сертификаты. Примеры политик для truth-table и интеграционных проверок читаются из `vmauth-access-policy-proposal.md` в корне проекта.


## Выбор версии VictoriaMetrics

```yaml
# group_vars/victoriametrics_cluster.yml
victoriametrics_cluster_version: "1.146.0"  # либо "1.130.0" (по умолчанию)
```

Версия выбирается в inventory независимо от ОС. Имена пакетов одинаковы;
роль запрашивает `<имя-пакета>-<версия>`, номер сборки RPM выбирает пакетный менеджер.
Нужная версия должна присутствовать в настроенных репозиториях. Переменная
`victoriametrics_cluster_package_version` заменена на `victoriametrics_cluster_version`;
при наличии старой переменной роль выдаёт ошибку с инструкцией по замене.

После установки проверяются версии всех шести OSS-бинарников. При `--tags vmauth`
проверяется только vmauth; этот тег не устанавливает и не обновляет пакеты.
Dry проверяет указанную версию, но не требует установленного бинарника.
`--check` не заменяет проверку версии после реальной установки.
При смене версии снимаются устаревшие versionlock только пакетов роли;
после установки версии фиксируются снова, а службы перезапускаются при изменении пакетов.
Смена версии на существующем HA-кластере должна выполняться последовательно по узлам
(например, playbook с `serial: 1` и проверкой здоровья между узлами).
Автоматическое понижение версии не предусмотрено.

Обе версии используют текущую конфигурацию Basic Auth, фильтры чтения и независимые
переключатели TLS. Access log для 1.146.0 включается явно для выбранных аккаунтов.
JWT/OIDC Discovery не включаются; параметров их настройки в роли пока нет. Защита фильтров от form-body
остаётся включённой на обеих версиях; для дополнительных аккаунтов Grafana использует GET.
Нативные соединения 8400/8401 остаются без TLS в OSS.

Оба Molecule-сценария принимают одну версию для загрузки бинарников и настройки роли:

```bash
VM_TEST_VERSION=1.130.0 molecule test
VM_TEST_VERSION=1.146.0 molecule test
VM_TEST_VERSION=1.130.0 molecule test -s single_host
VM_TEST_VERSION=1.146.0 molecule test -s single_host
```

Для API-, dry- и tag-тестов версии 1.146.0 задайте `VM_TEST_VERSION=1.146.0`; для API- и tag-тестов также задайте `VM_TEST_BIN_DIR` с бинарниками этой версии.


## Разделение доступа и наблюдение за аутентификацией

Аккаунт `grafana` обслуживает datasource: query, query_range, series, labels,
label values, metadata, status/buildinfo и query_exemplars. Последний endpoint
VictoriaMetrics возвращает как заглушку совместимости. Все пути перечислены явно.
GUI, export, запись, прочие status API и служебные операции этому аккаунту не разрешены.
Дополнительные `vmauth_read_users` получают пять API с фильтрацией данных. Параметр
`allow_metadata: true` отдельно разрешает метаданные всего настроенного тенанта. Основные запросы Grafana проверяются по API; отдельные
плагины и дополнительные функции могут требовать самостоятельной проверки.

Для браузерного доступа задайте пароль отдельного аккаунта:

```yaml
victoriametrics_cluster_vmauth_gui_enabled: true
victoriametrics_cluster_vmauth_gui_username: gui
victoriametrics_cluster_password_gui: "{{ vault_vm_gui_password }}"
# Вариант HashiCorp Vault задаётся через переменную пароля в defaults.
```

GUI включён по умолчанию. Задайте отдельный пароль от 12 символов через
`victoriametrics_cluster_password_gui` в inventory, group_vars или Vault.
Для отключения задайте `victoriametrics_cluster_vmauth_gui_enabled: false`.
Адреса: `/vmui/`, `/vmagent/`, `/vmalert/`. Разрешены базовые запросы VMUI,
страницы targets/service-discovery vmagent, группы/правила/alerts/notifiers vmalert
и их CSS/JS. Для абсолютных ссылок приложений разрешены соответствующие страницы
`/diag/vmagent/<узел>/...` и `/diag/vmalert/<узел>/...`. GUI-пользователь видит данные
всего настроенного tenant; фильтры дополнительных аккаунтов к нему не применяются.
Кардинальность и другие диагностические экраны VMUI не включены в базовый GUI-доступ.
Ссылки приложений на config, flags, reload и profiling не предоставляют GUI-пользователю
права на эти операции. Для нового GUI используйте отдельные браузерные учётные данные.

Диагностический аккаунт получает только явно перечисленные URL выбранного процесса:
metrics, health/readiness и flags; дополнительно — состояние целей vmagent,
API чтения правил/alerts/notifiers vmalert, tenant-scoped status/tsdb vmselect.
Корень диагностического URL не является разрешением всего HTTP API.
`flags` раскрывает настройки процесса и предназначен для доверенной диагностики.
Snapshot, force_flush/force_merge, reset cache, reload, config, pprof, запись и
удаление рядов через диагностический аккаунт запрещены.

| Параметр | По умолчанию | Назначение |
|---|---|---|
| `victoriametrics_cluster_vmauth_gui_enabled` | `true` | Включить отдельный GUI-аккаунт |
| `victoriametrics_cluster_vmauth_gui_username` | `gui` | Имя GUI-пользователя |
| `victoriametrics_cluster_password_gui` | `CHANGE_ME` | Отдельный секрет GUI |
| `victoriametrics_cluster_vmauth_access_log_users` | `[]` | Имена активных аккаунтов для журналирования запросов; только 1.146.0 |
| `victoriametrics_cluster_vmauth_access_log_skip_status_codes` | `[]` | Не журналировать эти HTTP-коды у выбранных пользователей |
| `victoriametrics_cluster_vmauth_log_invalid_auth_tokens` | `false` | Диагностический флаг upstream, записывающий предъявленные токены |
| `victoriametrics_cluster_vmauth_auth_errors_alert_enabled` | `false` | Создать правило ошибок аутентификации |
| `victoriametrics_cluster_vmauth_auth_errors_alert_window` | `5m` | Окно increase; положительная длительность с одной единицей |
| `victoriametrics_cluster_vmauth_auth_errors_alert_threshold` | `0` | Порог количества ошибок; срабатывание при превышении |
| `victoriametrics_cluster_vmauth_auth_errors_alert_for` | `0s` | Продолжительность условия перед срабатыванием |

Пример для 1.146.0:

```yaml
victoriametrics_cluster_version: "1.146.0"
victoriametrics_cluster_vmauth_access_log_users: [diagnostics, gui]
victoriametrics_cluster_vmauth_access_log_skip_status_codes: []
victoriametrics_cluster_vmauth_auth_errors_alert_enabled: true
victoriametrics_cluster_vmauth_auth_errors_alert_threshold: 5
victoriametrics_cluster_vmauth_auth_errors_alert_window: "5m"
```

В этом примере GUI нужно включить и задать его пароль, как показано выше.
Можно выбрать штатных пользователей и дополнительные аккаунты чтения. Неизвестные,
выключенные и повторяющиеся имена отвергаются. Access log на 1.130.0 отвергается
до изменения файлов, в том числе в dry. Формат журнала формирует vmauth;
записи доступны через `journalctl -u vmauth` на уровне INFO. Уровень loggerLevel
должен разрешать INFO для работы access log. Записи могут содержать URL и выражения
запросов. У общего аккаунта Grafana журнал показывает сервисный аккаунт datasource.
По умолчанию журналирование запросов выключено для всех аккаунтов.

**`logInvalidAuthTokens` не является безопасным журналом аудита:** обе поддерживаемые
версии включают предъявленные токены в сообщения об ошибках (в том числе в HTTP-ответ).
Basic-токен декодируется в логин/пароль. Оставляйте переключатель выключенным для
постоянной эксплуатации. Счётчик ошибок и правило vmalert работают без него.
`dump_request_on_errors` роль не включает.

Правило сохраняется в `vmalert/rules/alerts/vmauth-auth-errors.rules`. Оно вычисляет
`sum by (cluster) (increase(vmauth_http_request_errors_total{cluster="<имя кластера>",reason="invalid_auth_token"}[5m])) > <порог>`.
Отсутствующие учётные данные первоначального Basic Auth challenge не включаются
в этот счётчик. При выключении правила его файл удаляется. Для уведомлений нужны
настроенные notifier URL; иначе остаётся штатный режим blackhole.

Тег `vmauth` применяет аккаунты, разрешённые маршруты и настройки журналирования
только vmauth. Правило применяется полным запуском или тегом `alerts` и затрагивает
vmalert. Dry остаётся просмотром конфигурации vmauth и не планирует файлы правил.
При миграции перенесите браузерные подключения с `grafana` на отдельный GUI-аккаунт;
диагностические учётные данные больше не дают прав на обслуживание.

Molecule может использовать готовые официальные бинарники с контроллера:
`VM_TEST_BIN_DIR=/path/to/binaries VM_TEST_VERSION=1.146.0 molecule test`.
Версии бинарников проверяются ролью; без переменной используются загрузки из GitHub.

## Персональный административный доступ

По умолчанию `victoriametrics_cluster_vmauth_admin_users` содержит `admin-vim`
со всеми десятью разрешениями из таблицы ниже. Это отдельный аккаунт обслуживания.
Для одного администратора достаточно задать два новых секрета:

```yaml
victoriametrics_cluster_password_admin_vim: "{{ vault_vm_admin_vim_password }}"
victoriametrics_cluster_password_admin_api: "{{ vault_vm_admin_api_seed }}"
```

Пароль пользователя и seed должны отличаться друг от друга и от остальных паролей.
Минимум — 12 символов; для seed используйте случайный длинный секрет, например 32 символа.
`CHANGE_ME` не принимается. Production-секреты задавайте в inventory/group_vars,
Ansible Vault или через переменные с lookup HashiCorp Vault из defaults.
Роль не создаёт одинаковый готовый пароль для всех установок.

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `victoriametrics_cluster_vmauth_admin_users` | `[admin-vim]` со всеми перечисленными правами | Список администраторов |
| `victoriametrics_cluster_password_admin_vim` | `CHANGE_ME` | Пароль встроенного примера |
| `victoriametrics_cluster_password_admin_api` | `CHANGE_ME` | Отдельный seed ключей операций backend |
| `victoriametrics_cluster_admin_keys` | Семь различных SHA-256 значений от `seed:имя_операции` | Ключи `snapshot`, `delete_series`, `force_merge`, `force_flush`, `reset_cache`, `reload`, `profiling` |

Для нескольких персональных аккаунтов замените весь список:

```yaml
victoriametrics_cluster_password_admin_api: "{{ vault_vm_admin_api_seed }}"
victoriametrics_cluster_vmauth_admin_users:
  - username: admin-ivanov
    password: "{{ vault_vm_admin_ivanov_password }}"
    permissions: [snapshots_read, snapshots_create, snapshots_delete]
    nodes: [vm01, vm02, vm03]
  - username: admin-petrov
    password: "{{ vault_vm_admin_petrov_password }}"
    permissions: [cache_reset, reload_vmagent, reload_vmalert]
    nodes: [vm01]
```

Замена списка удаляет `admin-vim` из vmauth. Отсутствующее `nodes` означает все узлы
inventory-группы кластера. `permissions` и явно заданное `nodes` должны быть непустыми
списками без повторов. Неизвестные поля, операции, узлы, повторяющиеся имена и пароли
отклоняются. Имена аккаунтов чтения и встроенных сервисных аккаунтов зарезервированы.

Чтобы удалить все административные аккаунты:

```yaml
victoriametrics_cluster_vmauth_admin_users: []
```

Защита backend ключами сохраняется и при пустом списке. Seed по-прежнему необходим;
пароль `password_admin_vim` нужен только когда на него ссылается активный аккаунт.
Вместо производных ключей можно задать всю карту `admin_keys` семью самостоятельными
секретами. Они должны быть уникальны и отличаться от seed и паролей пользователей.

| Разрешение | Компонент | Суффикс административного URL |
|---|---|---|
| `snapshots_read` | vmstorage | `/snapshot/list` |
| `snapshots_create` | vmstorage | `/snapshot/create` |
| `snapshots_delete` | vmstorage | `/snapshot/delete?snapshot=NAME` |
| `series_delete` | vmselect | `/delete/0/prometheus/api/v1/admin/tsdb/delete_series?match[]=SELECTOR` |
| `cache_reset` | vmselect | `/internal/resetRollupResultCache` |
| `force_merge` | vmstorage | `/internal/force_merge?partition_prefix=YYYY_MM` |
| `force_flush` | vmstorage | `/internal/force_flush` |
| `reload_vmagent` | vmagent | `/-/reload` |
| `reload_vmalert` | vmalert | `/-/reload` |
| `profiling_read` | vmstorage, vminsert, vmselect, vmagent, vmalert | `/debug/pprof/`, `cmdline`, `profile`, `symbol`, `trace`, `allocs`, `block`, `goroutine`, `heap`, `mutex`, `threadcreate` |

Общий формат: `/admin/<компонент>/<inventory_hostname><суффикс>` на внешнем порту
vmauth. Tenant `0` в таблице заменяется значением `account_id`. `snapshots_delete`
разрешает удаление любого указанного снимка выбранного узла. Весь набор прав означает
перечисленные операции: `snapshot/delete_all`, просмотр конфигураций, сброс статистики
имён метрик и reload самого vmauth не публикуются. GUI и обычные query API автоматически
администраторам не добавляются. Для просмотра используйте аккаунты GUI/диагностики.

Примеры запросов; curl запросит пароль пользователя:

```bash
curl --cacert root.cer --user admin-vim \
  'https://vm01:8427/admin/vmstorage/vm02/snapshot/list'
curl --cacert root.cer --user admin-vim --request POST \
  'https://vm01:8427/admin/vmstorage/vm02/snapshot/create'
curl --cacert root.cer --user admin-vim --request POST \
  'https://vm01:8427/admin/vmselect/vm01/delete/0/prometheus/api/v1/admin/tsdb/delete_series?match%5B%5D=obsolete_metric'
```

Все параметры передаются в URL, в том числе `match[]`, `snapshot`, `seconds` и
`partition_prefix`. Form/multipart-тело игнорируется: роль фиксирует Content-Type,
чтобы параметр `authKey` из тела не заменил серверный ключ. Ключ в URL клиента тоже
заменяется ключом настроенного маршрута; пользователю знать его не требуется.
Неизвестные пути запрещены; проверка HTTP-метода остаётся за обработчиком компонента.
Некоторые изменяющие API поддерживаемых версий принимают и GET, поэтому не открывайте
административные ссылки из недоверенных источников в браузере с сохранённой Basic Auth.

Снимок/flush/merge затрагивает конкретный vmstorage, сброс кэша — конкретный vmselect.
Удаление рядов через выбранный vmselect действует на tenant по всему кластеру;
`nodes` не ограничивает его данными одного узла. Каждый маршрут имеет один backend,
DNS-размножение backend отключено, `retry_status_codes: []` отменяет повторы по HTTP-кодам.
Upstream vmauth обеих версий может повторить запрос при отдельных сетевых сбоях;
гарантии однократного выполнения нет. После неопределённого результата проверяйте
состояние перед повторным запуском.

Backend использует защищённые файлы `admin-<операция>-authkey` с режимом `0600`.
Роль настраивает snapshotAuthKey, deleteAuthKey, forceMergeAuthKey, forceFlushAuthKey,
search.resetCacheAuthKey, reloadAuthKey и pprofAuthKey там, где они поддерживаются.
Для этих обработчиков одного внутреннего Basic Auth недостаточно. Другие служебные
API по-прежнему требуют сетевой изоляции и защиты внутреннего пароля. Нельзя
переопределять управляемые ключи, httpAuth, HTTP-listener и pathPrefix через extra_args.

Первое включение и изменение seed/ключей выполняйте **полным запуском роли**.
При обновлении существующей установки задайте новые секреты до запуска.
Для HA меняйте узлы последовательно с проверкой состояния между узлами; во время
ротации общих ключей административные запросы к ещё не обновлённым узлам могут не пройти.
После полной настройки пользователей и права можно менять через `--tags vmauth`.
Этот тег проверяет ключевые файлы и параметры backend на узлах; при отличиях требует
полный запуск и не перезапускает backend. Проверка читает файлы и не доказывает,
что процесс перечитал параметры после ручного изменения вне роли.

Режим `vmauth_dry` показывает добавление/удаление аккаунтов и изменения маршрутов,
узлов, паролей и ключей с редактированием секретов, без применения. Он не выполняет
проверку готовности backend и не является планом изменения файлов всех компонентов.

На `1.146.0` access log автоматически включён для каждого администратора, включая
отклонённые маршруты; успешные коды не исключаются глобальным skip_status_codes.
Оставляйте уровень журнала INFO. На `1.130.0` встроенного access log этой модели нет.
Журнал фиксирует запрос, пользователя и HTTP-ответ, а не завершение фоновой операции.
Ошибки проксирования upstream могут включать backend URL с `authKey`: защищайте
доступ к journal и выгрузкам логов. Dry-отчёт и вывод задач скрывают ключи.
