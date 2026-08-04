# Ansible-роль `victoriametrics_cluster`

Роль разворачивает отказоустойчивый кластер VictoriaMetrics на трёх RedOS 7-совместимых хостах. На каждом узле запускаются `vmagent`, `vmstorage`, `vmselect`, `vminsert`, `vmauth` и `vmalert`. По умолчанию данные записываются с `replicationFactor=2`, поэтому кластер продолжает записывать и полностью читать данные при отказе одного `vmstorage`.

`vmauth` на каждом узле балансирует запросы по всем трём backend-узлам и разделяет права:

- пользователь Grafana направляется только в `vmselect` (`/select/0/prometheus/`);
- пользователь Prometheus направляется только в `vminsert` (`/insert/0/prometheus/`).
- пользователь `vmalert` направляет query/remote read в балансируемый пул `vmselect`, а remote write — в пул `vminsert`.

У всех backend-компонентов включена отдельная внутренняя Basic Auth, поэтому прямое подключение к их GUI/API не обходит `vmauth`. GUI `vmagent` и `vmalert` доступны через `vmauth` по `/vmagent/` и `/vmalert/`. Внутренние endpoints самого `vmauth` слушают только `127.0.0.1:8426`.

Служебный `/health` у компонентов остаётся без авторизации согласно поведению VictoriaMetrics; он возвращает только состояние готовности и не предоставляет GUI, метрики или конфигурацию.

Для единой отказоустойчивой внешней точки входа нужен внешний L4/L7-балансировщик или DNS над портом `8427` всех трёх узлов. Внутренние порты `8400`, `8401`, `8480`–`8482` не следует публиковать за пределами доверенной сети.

## Требования

- Ansible Core 2.14 или новее;
- ровно три хоста в inventory-группе `victoriametrics_cluster`;
- RedOS 7 или совместимая EL7+ система с systemd;
- RPM-репозиторий, содержащий пакеты со всеми шестью бинарниками (имена пакетов переопределяются);
- сетевой доступ между узлами по TCP 8400, 8401, 8480, 8481 и 8482;
- внешний доступ к TCP 8427 (`vmauth`); TCP 8880 (`vmalert`) наружу публиковать не нужно.

## Каталоги конфигурации

```text
/etc/victoriametrics/
├── vmagent/
│   ├── vmagent.yml
│   ├── scrape.d/
│   └── file-sd/
└── vmalert/
    └── rules/
        ├── recording/
        └── alerts/
```

`vmagent.yml` подключает YAML-файлы дополнительных scrape jobs из `scrape.d` и YAML/JSON targets из `file-sd`. `vmalert` читает YAML-файлы из обоих каталогов правил.

## Основные переменные

| Переменная | По умолчанию | Назначение |
|---|---:|---|
| `victoriametrics_cluster_group` | `victoriametrics_cluster` | Inventory-группа кластера |
| `victoriametrics_cluster_required_nodes` | `3` | Обязательное число узлов |
| `victoriametrics_cluster_replication_factor` | `2` | Число копий данных |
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
| `victoriametrics_cluster_vmauth_grafana_username` | `grafana` | Read-only пользователь Grafana |
| `victoriametrics_cluster_vmauth_prometheus_username` | `prometheus` | Write-only пользователь Prometheus/vmagent |
| `victoriametrics_cluster_vmauth_vmalert_username` | `vmalert` | Внутренний пользователь vmalert |
| `victoriametrics_cluster_backend_username` | `victoriametrics-internal` | Пользователь прямых backend-портов |
| `victoriametrics_cluster_password_grafana` | `CHANGE_ME` | Пароль Grafana, минимум 12 символов |
| `victoriametrics_cluster_password_prometheus` | `CHANGE_ME` | Отдельный пароль Prometheus, минимум 12 символов |
| `victoriametrics_cluster_password_vmalert` | `CHANGE_ME` | Отдельный пароль vmalert |
| `victoriametrics_cluster_password_backend` | `CHANGE_ME` | Внутренний пароль backend-компонентов |
| `victoriametrics_cluster_https` | `false` | TLS termination на vmauth |
| `victoriametrics_cluster_local_certs_path` | `./certs/` | Локальный источник сертификатов |
| `victoriametrics_cluster_hashi_vault_path` | пусто | HashiCorp Vault path; пусто выбирает локальные файлы |
| `victoriametrics_cluster_no_log` | `true` | Скрывать задачи с секретами |

Пути бинарников задаются переменными `victoriametrics_cluster_<component>_binary`. Дополнительные флаги задаются списками `victoriametrics_cluster_<component>_extra_args` для каждого из шести компонентов. Адрес отдельного узла можно переопределить через host variable `victoriametrics_cluster_node_address`.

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
| `victoriametrics_cluster_vmagent_remote_write_tls_server_name`, `victoriametrics_cluster_vmalert_tls_server_name` | TLS ServerName внутренних клиентов |
| `victoriametrics_cluster_backend_password_file`, `victoriametrics_cluster_vmagent_remote_write_password_file`, `victoriametrics_cluster_vmalert_password_file` | Файлы паролей процессов |
| `victoriametrics_cluster_hashi_vault_path_password` | Базовый Vault path для паролей |
| `victoriametrics_cluster_hashi_vault_path_root`, `victoriametrics_cluster_hashi_vault_path_certificates` | Vault paths корневого и узлового сертификатов |
| `victoriametrics_cluster_certfile`, `victoriametrics_cluster_cerkeyfile`, `victoriametrics_cluster_cacertfile` | Имена сертификата, ключа и CA |
| `victoriametrics_cluster_certificate_items`, `victoriametrics_cluster_certificates` | Подготовленный список TLS-файлов; обычно не переопределяется |

## Совместимость с inventory роли Prometheus

Совместимость включена по умолчанию (`victoriametrics_cluster_prometheus_compatibility_enabled: true`). Роль читает прежние переменные `prometheus_*`, поэтому переносить scrape targets и rules в новый формат inventory не требуется:

| Переменная прежней роли | Результат в VictoriaMetrics |
|---|---|
| `prometheus_global` | секция `global` в `vmagent.yml`; `evaluation_interval` преобразуется во флаг `vmalert` |
| `prometheus_external_labels` | external labels для `vmagent` и `vmalert` |
| `prometheus_scrape_configs` | scrape jobs в `vmagent.yml` |
| `prometheus_targets` | файлы `<имя>.yml` в `vmagent/file-sd` |
| `prometheus_static_targets_files` | шаблоны с Ansible controller, отрисованные в `vmagent/file-sd` |
| `prometheus_auto_remove_config` | резервное копирование в `.bkp` и удаление неуправляемых `*.yml` из file SD |
| `prometheus_alert_rules` | `vmalert/rules/alerts/ansible_managed.rules` |
| `prometheus_records` | `vmalert/rules/recording/ansible_managed.records` |
| `prometheus_alert_rules_files` | готовые alert rules с controller в каталог alerts |
| `prometheus_record_rules_files` или `prometheus_records_files` | готовые recording rules с controller в каталог recording |
| `prometheus_alertmanager_config`, `prometheus_alert_relabel_configs` | notifier-конфигурация `vmalert` |

Ссылки на старые `{{ prometheus_config_dir }}/file_sd` и `{{ prometheus_config_dir }}/ssl` в scrape-конфигурации автоматически заменяются путями роли. Если задан непустой `victoriametrics_cluster_vmalert_notifier_urls`, он имеет приоритет над совместимой Alertmanager-конфигурацией.

`prometheus_remote_write`, `prometheus_remote_read`, `prometheus_web_config` и пользовательский `prometheus_config_file` намеренно не переносятся: запись/чтение и авторизация в этой архитектуре задаются через `vmauth` и флаги процессов. Конфигурация `vmagent` и каждый файл правил проверяются соответствующим бинарником до перезапуска сервисов.

## Inventory

```yaml
all:
  children:
    victoriametrics_cluster:
      hosts:
        vm01:
          ansible_host: 10.20.30.11
          victoriametrics_cluster_node_address: 10.20.30.11
        vm02:
          ansible_host: 10.20.30.12
          victoriametrics_cluster_node_address: 10.20.30.12
        vm03:
          ansible_host: 10.20.30.13
          victoriametrics_cluster_node_address: 10.20.30.13
      vars:
        victoriametrics_cluster_packages:
          - victoria-metrics-cluster-redos7
        victoriametrics_cluster_package_version: "1.148.0-1"
        victoriametrics_cluster_password_grafana: !vault |
          $ANSIBLE_VAULT;1.1;AES256
          ...
        victoriametrics_cluster_password_prometheus: !vault |
          $ANSIBLE_VAULT;1.1;AES256
          ...
        victoriametrics_cluster_password_vmalert: "{{ vault_vm_vmalert_password }}"
        victoriametrics_cluster_password_backend: "{{ vault_vm_backend_password }}"
```

Вместо Ansible Vault можно раскомментировать lookup-примеры `victoriametrics_cluster_hashi_vault_path_password` в `defaults/main.yml` и задать корректный Vault path/token.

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

## TLS

При `victoriametrics_cluster_https: true` роль устанавливает CA, сертификат и ключ в `/etc/victoriametrics/ssl` и включает TLS на `vmauth`. Источник выбирается только переменными:

- пустой `victoriametrics_cluster_hashi_vault_path` — файлы читаются с Ansible controller из `victoriametrics_cluster_local_certs_path`;
- непустой path — содержимое читается lookup-плагином `hashi_vault`.

Имена файлов задаются `victoriametrics_cluster_cacertfile`, `victoriametrics_cluster_certfile` и `victoriametrics_cluster_cerkeyfile`.
Сертификат каждого узла должен содержать его inventory hostname в SAN; при необходимости имя проверки для локального `vmagent` задаётся `victoriametrics_cluster_vmagent_remote_write_tls_server_name`.

`serial: 1` в playbook обязателен для последовательного обновления узлов без одновременного перезапуска всех экземпляров одного компонента.

## Теги

- `pre-req` — проверки ОС, размера кластера и секретов;
- `user` — системные пользователь и группа;
- `install` — пакеты, versionlock, каталоги и проверка бинарников;
- `ssl`, `certs` — TLS-файлы `vmauth`;
- `config` — конфигурация, systemd, logrotate и запуск;
- `clean` — полное удаление роли; запускается только вместе с тегом `never`, например `--tags clean`.

## Molecule

Сценарий `molecule/default` создаёт три systemd-контейнера, устанавливает официальные тестовые бинарники, проверяет идемпотентность, шесть сервисов, защиту прямых GUI, генерацию file SD и rules из прежних `prometheus_*` переменных и controller-файлов, запись через `vmauth`/`vminsert`, recording rule через `vmalert` и чтение после остановки одного `vmstorage` и `vmselect`.

```bash
cd roles/victoriametrics_cluster
molecule test
```

Для внутреннего образа RedOS 7: `MOLECULE_IMAGE=registry.example.net/redos7-systemd-ansible:latest molecule test`.
