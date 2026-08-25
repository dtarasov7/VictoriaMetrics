# Ansible-роль `victoriametrics_cluster`

Роль разворачивает кластер VictoriaMetrics на RedOS 7-совместимых хостах. На каждом узле запускаются `vmagent`, `vmstorage`, `vmselect`, `vminsert`, `vmauth` и `vmalert`. По умолчанию используются три узла и `replicationFactor=2`, поэтому кластер продолжает записывать и полностью читать данные при отказе одного `vmstorage`. Для тестовых и небольших установок роль также поддерживает кластер на одном узле без отказоустойчивости.

`vmauth` на каждом узле балансирует запросы по всем backend-узлам inventory-группы и разделяет права:

- пользователь Grafana направляется только в `vmselect` (`/select/0/prometheus/`);
- пользователь Prometheus направляется только в `vminsert` (`/insert/0/prometheus/`).
- пользователь `vmalert` направляет query/remote read в балансируемый пул `vmselect`, а remote write — в пул `vminsert`.

У всех backend-компонентов включена отдельная внутренняя Basic Auth, поэтому прямое подключение к их GUI/API не обходит `vmauth`. GUI `vmagent` и `vmalert` доступны через `vmauth` по `/vmagent/` и `/vmalert/`. Внутренние endpoints самого `vmauth` слушают только `127.0.0.1:8426`.

Опциональный диагностический контур позволяет через любой экземпляр `vmauth` обратиться к строго заданному backend-процессу. Выбор выполняется по пути `/diag/<компонент>/<inventory_hostname>/`, а не экземпляром keepalived/IPVS, поэтому все `vmauth` используют одинаковую таблицу маршрутов из inventory. Диагностический запрос не балансируется и не переключается на другой backend.

Служебный `/health` у компонентов остаётся без авторизации согласно поведению VictoriaMetrics; он возвращает только состояние готовности и не предоставляет GUI, метрики или конфигурацию.

Для единой отказоустойчивой внешней точки входа в трёхузловой кластер нужен внешний L4/L7-балансировщик или DNS над портом `8427` всех узлов. Внутренние порты `8400`, `8401`, `8480`–`8482` не следует публиковать за пределами доверенной сети.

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
| `victoriametrics_cluster_package_version` | пусто | Точная версия пакетов; пусто — версия репозитория |
| `victoriametrics_cluster_manage_package` | `true` | Устанавливать и удалять пакеты |
| `victoriametrics_cluster_versionlock_enabled` | `true` | Фиксировать установленную версию через yum versionlock |
| `victoriametrics_cluster_versionlock_package` | `yum-plugin-versionlock` | Плагин, устанавливаемый отдельной задачей при управлении пакетами независимо от `versionlock_enabled` |
| `victoriametrics_cluster_user` | `victoriametrics` | Системный пользователь |
| `victoriametrics_cluster_config_dir` | `/etc/victoriametrics` | Конфигурация |
| `victoriametrics_cluster_data_dir` | `/srv/victoriametrics` | Данные, кеш и очередь vmagent |
| `victoriametrics_cluster_log_dir` | `/var/log/victoriametrics` | Каталог логов и logrotate |
| `victoriametrics_cluster_retention_period` | `12` | Retention для vmstorage |
| `victoriametrics_cluster_dedup_min_scrape_interval` | `1ms` | Дедупликация при RF > 1 |
| `victoriametrics_cluster_vmagent_scrape_interval` | `15s` | Интервал сбора метрик локальных компонентов |
| `victoriametrics_cluster_vmalert_http_port` | `8880` | HTTP-порт vmalert |
| `victoriametrics_cluster_vmalert_notifier_urls` | `[]` | URL Alertmanager |
| `victoriametrics_cluster_diagnostics_enabled` | `false` | Включить адресные диагностические маршруты через `vmauth` |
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

Пути бинарников задаются переменными `victoriametrics_cluster_<component>_binary`. Дополнительные флаги задаются списками `victoriametrics_cluster_<component>_extra_args` для каждого из шести компонентов. Для межузловых соединений роль использует `ansible_host`, а если он не задан — имя хоста из inventory. Необязательная host variable `victoriametrics_cluster_node_address` нужна только для отдельного адреса межузлового трафика, когда он отличается от management-адреса `ansible_host`, например на узле с несколькими сетевыми интерфейсами.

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
victoriametrics_cluster_package_version=1.148.0-1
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
victoriametrics_cluster_package_version=1.148.0-1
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

Для Grafana создайте datasource типа Prometheus с URL `https://victoriametrics.example.net`, Basic Auth username `grafana` и соответствующим паролем. Дописывать `/select/0/prometheus` не нужно: это делает `vmauth`. С той же учётной записью GUI доступны по `/vmagent/` и `/vmalert/`.

## Адресная диагностика компонентов

Для маршрутизации через HTTPS VIP к конкретному экземпляру задайте отдельный секрет и включите диагностический контур:

```yaml
victoriametrics_cluster_https: true
victoriametrics_cluster_diagnostics_enabled: true
victoriametrics_cluster_vmauth_diagnostics_username: diagnostics
victoriametrics_cluster_password_diagnostics: "{{ vault_vm_diagnostics_password }}"
```

Роль создаёт маршруты для `vmagent`, `vmalert`, `vmstorage`, `vminsert` и `vmselect` на каждом узле. Идентификатор узла в URL совпадает с `inventory_hostname`:

```text
https://vmauth-vip.local/diag/vmagent/vm01/
https://vmauth-vip.local/diag/vmalert/vm02/
https://vmauth-vip.local/diag/vmstorage/vm03/
https://vmauth-vip.local/diag/vminsert/vm01/
https://vmauth-vip.local/diag/vmselect/vm02/
```

Keepalived/IPVS может передать HTTPS-запрос любому работоспособному `vmauth`: каждый из них получает полную таблицу адресных маршрутов и направляет запрос на `victoriametrics_cluster_node_address`, `ansible_host` или inventory hostname выбранного узла. Для маршрута задан ровно один backend, поэтому недоступность выбранного экземпляра возвращает ошибку и не приводит к переключению на соседний узел.

При включении функции роль задаёт backend-компонентам соответствующие `-http.pathPrefix=/diag/<компонент>/<inventory_hostname>`, обновляет встроенные scrape jobs и штатные балансируемые маршруты. Соединение `браузер → vmauth` защищается существующим TLS, а `vmauth → backend` остаётся HTTP. Диагностическая учётная запись получает доступ ко всему HTTP-интерфейсу перечисленных компонентов, поэтому её пароль должен храниться в Ansible Vault/HashiCorp Vault и использоваться только через HTTPS. Inventory hostnames для этой функции ограничены символами `A-Z`, `a-z`, `0-9`, `.`, `_` и `-`.

## TLS

При `victoriametrics_cluster_https: true` роль устанавливает CA, сертификат и ключ в `/etc/victoriametrics/ssl` и включает TLS на `vmauth`. Источник выбирается только переменными:

- пустой `victoriametrics_cluster_hashi_vault_path` — файлы читаются с Ansible controller из `victoriametrics_cluster_local_certs_path`;
- непустой path — содержимое читается lookup-плагином `hashi_vault`.

Имена файлов задаются `victoriametrics_cluster_cacertfile`, `victoriametrics_cluster_certfile` и `victoriametrics_cluster_cerkeyfile`. Встроенный scrape job `vmauth` автоматически переключается на HTTPS, использует установленный CA и проверяет имя из `victoriametrics_cluster_vmauth_scrape_tls_server_name`.

Сертификат каждого узла должен содержать его inventory hostname в SAN; при необходимости имена проверки для локального `vmagent` задаются `victoriametrics_cluster_vmagent_remote_write_tls_server_name` и `victoriametrics_cluster_vmauth_scrape_tls_server_name`.

`victoriametrics_cluster_certificate_items` описывает три подготовленных TLS-файла. `victoriametrics_cluster_certificates` возвращает этот список только при включённом HTTPS, а иначе `[]`, чтобы задачи проверки и установки сертификатов не выполняли lookup и не обрабатывали TLS-файлы. Обычно обе переменные переопределять не требуется.

`serial: 1` в playbook обязателен для последовательного обновления узлов без одновременного перезапуска всех экземпляров одного компонента.

## Теги

- `pre-req` — проверки ОС, размера кластера и секретов;
- `user` — системные пользователь и группа;
- `install` — пакеты, versionlock, каталоги и проверка бинарников;
- `ssl`, `certs` — TLS-файлы `vmauth`;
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
