# Ansible-роль `victoriametrics_cluster`

Role version **1.11.0**. [Changelog](CHANGELOG-en.md)

Роль разворачивает кластер VictoriaMetrics на RedOS 7-совместимых хостах. На каждом узле запускаются `vmagent`, `vmstorage`, `vmselect`, `vminsert`, `vmauth` и `vmalert`. По умолчанию используются три узла и `replicationFactor=2`, поэтому кластер продолжает записывать и полностью читать данные при отказе одного `vmstorage`. Для тестовых и небольших установок роль также поддерживает кластер на одном узле без отказоустойчивости.

`vmauth` на каждом узле балансирует запросы по всем backend-узлам inventory-группы и разделяет права:

- пользователь Grafana направляется только в `vmselect` (`/select/0/prometheus/`);
- пользователь Prometheus направляется только в `vminsert` (`/insert/0/prometheus/`).
- пользователь `vmalert` направляет query/remote read в балансируемый пул `vmselect`, а remote write — в пул `vminsert`.

У всех backend-компонентов включена отдельная внутренняя Basic Auth, поэтому прямое подключение к их GUI/API не обходит `vmauth`. GUI `vmagent` и `vmalert` доступны через `vmauth` по `/vmagent/` и `/vmalert/`. Внутренние endpoints самого `vmauth` слушают только `127.0.0.1:8426`.

Включённый по умолчанию диагностический контур позволяет через любой экземпляр `vmauth` обратиться к строго заданному backend-процессу. Выбор выполняется по пути `/diag/<компонент>/<inventory_hostname>/`, а не экземпляром keepalived/IPVS, поэтому все `vmauth` используют одинаковую таблицу маршрутов из inventory. Диагностический запрос не балансируется и не переключается на другой backend.

Служебный `/health` у компонентов остаётся без авторизации согласно поведению VictoriaMetrics; он возвращает только состояние готовности и не предоставляет GUI, метрики или конфигурацию.

Для единой отказоустойчивой внешней точки входа в трёхузловой кластер нужен внешний L4/L7-балансировщик или DNS над портом `8427` всех узлов. Внутренние порты `8400`, `8401`, `8480`–`8482` не следует публиковать за пределами доверенной сети.

## Thinning external Remote Write traffic

This feature is disabled by default. Enable it in the cluster's shared `group_vars` and run the full role. On each node the role starts `vmagent-thinning.service` using the same binary as the regular `vmagent`, with a separate port, configuration, and persistent queue at `<data_dir>/vmagent-thinning`. The service sends results through the local `vmauth` using the regular write account and the same TLS settings as the regular agent.

| Variable (`victoriametrics_cluster_` + name) | Default | Purpose |
| --- | --- | --- |
| `vmagent_thinning_enabled` | `false` | Thinning service and route |
| `vmagent_thinning_http_port` | `8430` | Internal HTTP(S) listener |
| `vmagent_thinning_interval` | `30s` | Last-sample selection window for each series, for example `30s` or `1m` |
| `vmagent_thinning_rules` | `[]` | vmagent stream aggregation rules. A non-empty list replaces last-sample selection |
| `vmauth_thinning_username` | `prometheus-thinned` | Thinning write account |
| `password_thinning` | `CHANGE_ME` | Separate password of at least 12 characters from inventory, Ansible Vault, or HashiCorp Vault |

Keep the external Prometheus at `scrape_interval: 15s`. Configure `remote_write` to use the existing `vmauth` URL with `/api/v1/write` and authenticate as `prometheus-thinned`. The existing `prometheus` account continues to send traffic directly to `vminsert`, without additional thinning.

By default the dedicated agent sends the last sample in each window and preserves metric names and labels. Use a rule to compute a maximum over all samples in the window. Use `outputs: [avg]` for an average.

```yaml
victoriametrics_cluster_vmagent_thinning_enabled: true
victoriametrics_cluster_password_thinning: "{{ vault_prometheus_thinned_password }}"
victoriametrics_cluster_vmagent_thinning_rules:
  - match: cpu_usage_percent
    interval: 1m
    outputs: [max]
    keep_metric_names: true
```

With rules in use, unmatched series pass through. Use one route per series in a tenant, or give the raw and aggregated data distinct names or labels.

Every `vmauth` uses `first_available` with the same order by inventory hostname. Aggregation state lives in the selected agent, so a failover can leave the current window incomplete. Restrict the agent's internal port to the cluster network. A full role run with `vmagent_thinning_enabled: false` removes the route and service and retains its persistent queue.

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
| `victoriametrics_cluster_version` | `1.130.0` | VictoriaMetrics OSS version: `1.130.0` or `1.146.0`, selected in inventory |
| `victoriametrics_cluster_manage_package` | `true` | Устанавливать и удалять пакеты |
| `victoriametrics_cluster_versionlock_enabled` | `true` | Install the versionlock plugin and pin the installed version |
| `victoriametrics_cluster_versionlock_command` | `dnf` or `yum` | Command selected from Ansible's `pkg_mgr` fact |
| `victoriametrics_cluster_versionlock_package` | `python3-dnf-plugin-versionlock` for DNF, `yum-plugin-versionlock` for YUM | Plugin package |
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

## Access policy and preview tests

From the project root:

```bash
python3 -m unittest discover -s roles/victoriametrics_cluster/tests -v
python3 roles/victoriametrics_cluster/tests/integration_vmauth_dry.py
VM_TEST_VERSION=1.130.0 VM_TEST_BIN_DIR=/path/to/1.130/binaries python3 roles/victoriametrics_cluster/tests/integration_vmauth.py
python3 roles/victoriametrics_cluster/tests/integration_vmauth_tag.py
```

The tag test requires Docker, a systemd-capable MOLECULE_IMAGE and `.checks/vm-1.130/bin/vmauth-prod`. Five sentinel services verify that their files and InvocationIDs stay unchanged; Molecule covers actual cluster traffic. The test also checks idempotence and preservation of the live auth config when candidate validation fails.

The API test needs vmstorage-prod, vminsert-prod, vmselect-prod and vmauth-prod in VM_TEST_BIN_DIR. It uses temporary local ports/data under `.checks`; VM_TEST_EXTERNAL_TLS and VM_TEST_INTERNAL_TLS choose the TLS combination. TLS tests require openssl. It covers all 14 policies, five read APIs, both filter aliases, repeated query args, form-body bypass attempts and denied routes. Examples are loaded from the project-root vmauth-access-policy-proposal.md.

The preview test runs real Ansible with/without the vmauth tag and with --check, then verifies add/remove/change reports, secret redaction, certificate comparisons and unchanged managed files.


## VictoriaMetrics version selection

```yaml
# group_vars/victoriametrics_cluster.yml
victoriametrics_cluster_version: "1.146.0"  # or "1.130.0" (default)
```

Inventory selects the OSS product version independently of the OS. Package names
stay the same: the role requests `<package-name>-<version>`; the package manager
selects the RPM release. Configured repositories must contain the requested version.
Replace the obsolete `victoriametrics_cluster_package_version` variable with
`victoriametrics_cluster_version`; the role rejects the old variable explicitly.

All six OSS binaries are checked after installation. With `--tags vmauth`, only
vmauth is checked; this tag does not install or upgrade packages. Dry validates
the requested version without requiring installed binaries. Ansible `--check`
does not replace version verification after an actual installation.
Outdated locks for this role's packages are removed before installation and
recreated afterwards. Package changes notify service restart handlers. Upgrade
an existing HA cluster one host at a time, e.g. using `serial: 1` and health checks
between hosts. Automatic downgrades are not provided.

Both versions retain the existing Basic Auth, read policies and independent TLS
settings. Access logging on 1.146.0 is explicitly selected per account.
JWT/OIDC Discovery have no dedicated role settings yet. Form-body filter protection
stays enabled for both versions; additional Grafana read accounts use GET.
Native ports 8400/8401 remain unencrypted in OSS.

Both Molecule scenarios use the same version for downloaded binaries and the role:

```bash
VM_TEST_VERSION=1.130.0 molecule test
VM_TEST_VERSION=1.146.0 molecule test
VM_TEST_VERSION=1.130.0 molecule test -s single_host
VM_TEST_VERSION=1.146.0 molecule test -s single_host
```

For 1.146.0 API, dry and tag tests, set `VM_TEST_VERSION=1.146.0`; API and tag tests also need `VM_TEST_BIN_DIR` pointing to that version's binaries.


## Access separation and authentication monitoring

The `grafana` datasource account has explicit routes for query, query_range,
series, labels, label values, metadata, status/buildinfo and query_exemplars.
VictoriaMetrics implements the latter as a compatibility placeholder. GUI,
export, ingestion, other status APIs and service operations are denied. Additional
filtered read users retain their five filtered APIs. Set the optional Boolean
`allow_metadata: true` next to `access` to also allow metadata for the configured
tenant. Metadata lookup ignores the series access policy. The default is `false`.
Core datasource requests are covered by API tests; individual Grafana plugins
and additional features may need separate verification.

Configure the browser account with a distinct password of at least 12 characters:

```yaml
victoriametrics_cluster_vmauth_gui_enabled: true
victoriametrics_cluster_vmauth_gui_username: gui
victoriametrics_cluster_password_gui: "{{ vault_vm_gui_password }}"
```

GUI is enabled by default. Set `victoriametrics_cluster_password_gui` in inventory,
group_vars or Vault. To disable GUI, set `victoriametrics_cluster_vmauth_gui_enabled: false`.
Available entry points are `/vmui/`, `/vmagent/` and
`/vmalert/`. Allowed routes cover basic VMUI queries, vmagent targets/service discovery,
vmalert groups/rules/alerts/notifiers and required CSS/JS. Backend-prefixed links
under `/diag/vmagent/<host>/...` and `/diag/vmalert/<host>/...` are also permitted for
these specific pages. This account can query the entire configured tenant;
additional read-user metric filters do not apply to it. Cardinality and other
VMUI diagnostic screens are outside basic GUI permissions. Application links to
config, flags, reload or profiling do not grant access to those operations.

Diagnostics permits explicit metrics, health/readiness and flags URLs, plus
vmagent target status, vmalert read APIs and tenant-scoped vmselect status/tsdb.
The diagnostic root is not a wildcard permission. Flags expose process settings
and are intended for trusted operators. Snapshots, flush/merge, cache reset,
reload, config, pprof, ingestion and series deletion are denied.

| Setting | Default | Purpose |
|---|---|---|
| `victoriametrics_cluster_vmauth_gui_enabled` | `true` | Enable browser account |
| `victoriametrics_cluster_vmauth_gui_username` | `gui` | Browser username |
| `victoriametrics_cluster_password_gui` | `CHANGE_ME` | Separate GUI secret; local/Vault variable examples in defaults |
| `victoriametrics_cluster_vmauth_access_log_users` | `[]` | Active usernames to log; requires 1.146.0 |
| `victoriametrics_cluster_vmauth_access_log_skip_status_codes` | `[]` | Skip these HTTP status codes for selected users |
| `victoriametrics_cluster_vmauth_log_invalid_auth_tokens` | `false` | Upstream diagnostic flag that exposes submitted tokens |
| `victoriametrics_cluster_vmauth_auth_errors_alert_enabled` | `false` | Deploy authentication error alert |
| `victoriametrics_cluster_vmauth_auth_errors_alert_window` | `5m` | Positive single-unit increase window |
| `victoriametrics_cluster_vmauth_auth_errors_alert_threshold` | `0` | Alert when the number of errors exceeds this threshold |
| `victoriametrics_cluster_vmauth_auth_errors_alert_for` | `0s` | Required duration before firing |

Example for 1.146.0, with GUI enabled and its password configured as above:

```yaml
victoriametrics_cluster_version: "1.146.0"
victoriametrics_cluster_vmauth_access_log_users: [diagnostics, gui]
victoriametrics_cluster_vmauth_access_log_skip_status_codes: []
victoriametrics_cluster_vmauth_auth_errors_alert_enabled: true
victoriametrics_cluster_vmauth_auth_errors_alert_threshold: 5
victoriametrics_cluster_vmauth_auth_errors_alert_window: "5m"
```

Unknown, disabled or duplicate access-log usernames are rejected. Existing read
users can also be selected. Access logging on 1.130.0 fails before file changes,
including dry mode. Logs go to the existing journal (`journalctl -u vmauth`) at INFO level; loggerLevel
must permit INFO for access logs to appear. Entries may contain query URLs/expressions. A shared Grafana datasource appears as its
service account. All access logs are disabled by default.

**The upstream `logInvalidAuthTokens` flag is not a safe audit log:** both versions
include submitted tokens in error messages and HTTP responses. Basic tokens reveal
the password when decoded. Keep it disabled during normal operation; counters and
alerting work independently. The role does not enable request dumps on errors.

The alert file is `vmalert/rules/alerts/vmauth-auth-errors.rules`. It uses
`sum by (cluster) (increase(vmauth_http_request_errors_total{cluster="<cluster>",reason="invalid_auth_token"}[5m])) > <threshold>`.
Missing credentials during an initial Basic Auth challenge are excluded. Disabling
the alert removes its file. Notification delivery requires configured notifier URLs;
otherwise the existing blackhole mode applies.

The `vmauth` tag updates only vmauth accounts/routes/logging. Deploy the alert with
a full run or `--tags alerts`, which updates vmalert. Dry previews vmauth configuration
and does not plan rule files. Browser clients migrating from the grafana account
must use the separate GUI credentials. Diagnostics no longer grants maintenance access.

Molecule can reuse official controller binaries:
`VM_TEST_BIN_DIR=/path/to/binaries VM_TEST_VERSION=1.146.0 molecule test`.
Without this optional cache, prepare downloads releases from GitHub.

## Personal administrative access

`victoriametrics_cluster_vmauth_admin_users` defaults to an `admin-vim` account with
all ten permissions below. Set two independent secrets in inventory/group_vars or Vault:

```yaml
victoriametrics_cluster_password_admin_vim: "{{ vault_vm_admin_vim_password }}"
victoriametrics_cluster_password_admin_api: "{{ vault_vm_admin_api_seed }}"
```

The password and API seed default to `CHANGE_ME`, which validation rejects. Use at
least 12 characters, distinct from every other credential; use a long random seed
(e.g. 32 characters). HashiCorp Vault lookup examples are provided in defaults.

| Variable | Default | Meaning |
|---|---|---|
| `victoriametrics_cluster_vmauth_admin_users` | `admin-vim` with all listed permissions | Personal administrative accounts |
| `victoriametrics_cluster_password_admin_vim` | `CHANGE_ME` | Default example account password |
| `victoriametrics_cluster_password_admin_api` | `CHANGE_ME` | Dedicated operation key seed |
| `victoriametrics_cluster_admin_keys` | SHA-256 of `seed:operation` for seven operations | Keys: snapshot, delete_series, force_merge, force_flush, reset_cache, reload, profiling |

Replace the entire list to create personal accounts and remove `admin-vim`:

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

Omitting `nodes` allows every cluster inventory node. Explicit node and permission
lists must be nonempty and unique. Unknown fields, permissions, nodes, duplicate
usernames, reserved service/read usernames and shared passwords fail validation.
Set `victoriametrics_cluster_vmauth_admin_users: []` to remove all administrators.
Backend key protection remains enabled and still requires the seed. The default
admin password is only required if referenced by an active account.
Override the entire `admin_keys` mapping to use seven independently stored secrets;
keys must differ from one another, the seed and account passwords.

| Permission | Component | URL suffix |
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
| `profiling_read` | All five backend components | `/debug/pprof/`, cmdline, profile, symbol, trace, allocs, block, goroutine, heap, mutex, threadcreate |

Routes use `/admin/<component>/<inventory_hostname><suffix>` on the external vmauth
listener. Tenant 0 in the table follows `account_id`. The snapshot delete permission
can delete any named snapshot on an allowed node. The full permission set covers
this table; snapshot/delete_all, configuration pages, metric-name statistics reset,
and vmauth's own reload are not published. GUI/query access is separate.

```bash
curl --cacert root.cer --user admin-vim \
  'https://vm01:8427/admin/vmstorage/vm02/snapshot/list'
curl --cacert root.cer --user admin-vim --request POST \
  'https://vm01:8427/admin/vmstorage/vm02/snapshot/create'
```

Pass all parameters in the URL, including match[], snapshot, seconds and
partition_prefix. Content-Type is pinned to application/octet-stream, so form and
multipart bodies cannot override the operation key. Client URL authKey values are
replaced by the backend route's key. HTTP method checks are performed by each
backend handler; some mutating endpoints accept GET in these versions. Avoid
untrusted administrative browser links when Basic Auth credentials are cached.

Snapshots/merge/flush affect the selected storage node; cache reset affects the
selected vmselect. Series deletion affects the tenant across the cluster, regardless
of the vmselect node restriction. Routes have one backend, DNS backend discovery is
disabled and retry_status_codes is empty. Upstream can still retry certain network
errors; this is not an exactly-once execution guarantee.

Backend operation keys are stored in private 0600 files, with snapshotAuthKey,
deleteAuthKey, forceMergeAuthKey, forceFlushAuthKey, search.resetCacheAuthKey,
reloadAuthKey and pprofAuthKey configured on relevant components. Backend Basic
Auth alone cannot authorize those handlers. Other service APIs still require
network isolation and protection of the internal password. Managed keys, httpAuth,
HTTP listeners and path prefixes cannot be overridden through extra_args.

Use a **full role run** for initial deployment and seed/key rotation. For HA, update
nodes sequentially with health checks; administrative requests can fail against
nodes awaiting key rotation. Later account/permission updates support `--tags vmauth`.
The tag checks backend key files and environment flags before publishing admin
routes; missing/different protection requires a full run. File inspection cannot
prove a process reloaded manually changed settings outside Ansible.

`vmauth_dry` previews account and route changes, including secret-only updates with
secret values redacted. It skips backend readiness checks and does not plan all
backend files. On 1.146.0, every administrator automatically gets an access log
without skipped HTTP status codes; keep INFO logging enabled. Version 1.130.0 lacks
this built-in access log. Logs show requests and HTTP outcomes, not completion of
background operations. Upstream proxy error logs may contain backend URLs with
operation keys; restrict journal/log access. Task output and dry reports redact keys.
