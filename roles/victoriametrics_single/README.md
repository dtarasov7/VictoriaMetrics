# Ansible-роль `victoriametrics_single`

Роль разворачивает single-node VictoriaMetrics вместе с `vmagent`, `vmalert` и `vmauth` на RedOS 7 или совместимой EL7+ системе. Все клиентские запросы проходят через `vmauth`; прямые GUI/API компонентов закрыты отдельной внутренней Basic Auth учётной записью.

Служебный `/health` у компонентов остаётся без авторизации согласно поведению VictoriaMetrics; он возвращает только состояние готовности и не предоставляет GUI, метрики или конфигурацию.

Учётные записи `vmauth` разделены по назначению:

- `grafana` — VMUI, query API и GUI `vmagent`/`vmalert`;
- `prometheus` — endpoints записи;
- `vmalert` — query, remote read и remote write.

Внешне следует публиковать только `vmauth` на TCP 8427. Внутренний endpoint `vmauth` с метриками и health слушает только `127.0.0.1:8426`.

## Требования

- Ansible Core 2.14 или новее;
- RedOS 7 или совместимая EL7+ система с systemd;
- RPM-репозиторий с single-node VictoriaMetrics и `vmutils`;
- четыре разных пароля длиной не менее 12 символов.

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

`vmagent.yml` автоматически подключает `scrape.d/*.yml`, `scrape.d/*.yaml` и file SD-файлы форматов YAML/JSON. `vmalert` читает `*.yml` и `*.yaml` из обоих каталогов правил.

## Переменные

| Переменная | По умолчанию | Назначение |
|---|---:|---|
| `victoriametrics_single_bind_address` | `0.0.0.0` | Адрес HTTP-компонентов |
| `victoriametrics_single_supported_distributions` | `RED`, `REDOS` | Разрешённые дистрибутивы |
| `victoriametrics_single_minimum_os_major_version` | `7` | Минимальная major-версия ОС |
| `victoriametrics_single_manage_package` | `true` | Управлять RPM-пакетами |
| `victoriametrics_single_packages` | `victoria-metrics`, `victoria-metrics-utils` | Пакеты роли |
| `victoriametrics_single_package_version` | пусто | Точная версия пакетов |
| `victoriametrics_single_versionlock_enabled` | `true` | Включить yum versionlock |
| `victoriametrics_single_versionlock_package` | `yum-plugin-versionlock` | Плагин, устанавливаемый отдельной задачей при управлении пакетами независимо от `versionlock_enabled` |
| `victoriametrics_single_prerequisite_packages` | `ca-certificates`, `xz` | Остальные зависимости |
| `victoriametrics_single_user`, `victoriametrics_single_group_name` | `victoriametrics` | Системные пользователь и группа |
| `victoriametrics_single_config_dir` | `/etc/victoriametrics` | Корень конфигурации |
| `victoriametrics_single_data_dir` | `/srv/victoriametrics` | Данные VictoriaMetrics и очередь vmagent |
| `victoriametrics_single_log_dir`, `victoriametrics_single_log_archive_dir` | `/var/log/victoriametrics`, `archive` | Логи и архив logrotate |
| `victoriametrics_single_systemd_dir` | `/etc/systemd/system` | Каталог unit-файлов |
| `victoriametrics_single_logrotate_file` | `/etc/logrotate.d/victoriametrics-single` | Конфигурация logrotate |
| `victoriametrics_single_vmagent_config_dir`, `victoriametrics_single_vmagent_config_file` | `vmagent/`, `vmagent/vmagent.yml` | Конфигурация vmagent |
| `victoriametrics_single_vmagent_scrape_config_dir`, `victoriametrics_single_vmagent_file_sd_dir` | `scrape.d`, `file-sd` | Дополнительные scrape jobs и file SD |
| `victoriametrics_single_vmalert_config_dir`, `victoriametrics_single_vmalert_rules_dir` | `vmalert`, `vmalert/rules` | Конфигурация правил |
| `victoriametrics_single_vmalert_recording_rules_dir`, `victoriametrics_single_vmalert_alert_rules_dir` | `recording`, `alerts` | Recording и alerting rules |
| `victoriametrics_single_*_binary` | `/usr/bin/...` | Пути `victoria-metrics`, `vmauth`, `vmagent`, `vmalert` |
| `victoriametrics_single_components` | четыре сервиса | Управляемый порядок сервисов |
| `victoriametrics_single_http_port` | `8428` | Порт VictoriaMetrics |
| `victoriametrics_single_vmauth_http_port`, `victoriametrics_single_vmauth_internal_http_port` | `8427`, `8426` | Внешний и локальный порты vmauth |
| `victoriametrics_single_vmagent_http_port`, `victoriametrics_single_vmalert_http_port` | `8429`, `8880` | Порты vmagent и vmalert |
| `victoriametrics_single_retention_period` | `12` | Срок хранения |
| `victoriametrics_single_dedup_min_scrape_interval` | `1ms` | Интервал дедупликации |
| `victoriametrics_single_<component>_extra_args` | `[]` | Дополнительные CLI-флаги компонента |
| `victoriametrics_single_vmagent_scrape_interval` | `15s` | Интервал scrape |
| `victoriametrics_single_vmagent_config_check_interval` | `30s` | Перезагрузка scrape-конфигурации |
| `victoriametrics_single_vmagent_file_sd_check_interval` | `30s` | Перезагрузка file SD |
| `victoriametrics_single_vmauth_url` | локальный vmauth | Базовый URL для внутренних клиентов |
| `victoriametrics_single_vmagent_remote_write_url` | `vmauth/api/v1/write` | Remote write vmagent |
| `victoriametrics_single_vmalert_datasource_url` | локальный vmauth | Чтение выражений vmalert |
| `victoriametrics_single_vmalert_remote_read_url` | локальный vmauth | Восстановление состояния alerts |
| `victoriametrics_single_vmalert_remote_write_url` | локальный vmauth | Запись recording rules и состояния |
| `victoriametrics_single_vmalert_rule_patterns` | оба каталога правил | Glob-пути правил |
| `victoriametrics_single_vmalert_notifier_urls` | `[]` | URL Alertmanager; каждый становится `-notifier.url` |
| `victoriametrics_single_vmalert_config_check_interval` | `30s` | Перезагрузка правил |
| `victoriametrics_single_vmauth_grafana_username` | `grafana` | Пользователь чтения/GUI |
| `victoriametrics_single_vmauth_prometheus_username` | `prometheus` | Пользователь записи |
| `victoriametrics_single_vmauth_vmalert_username` | `vmalert` | Внутренний пользователь vmalert |
| `victoriametrics_single_backend_username` | `victoriametrics-internal` | Basic Auth прямых backend-портов |
| `victoriametrics_single_password_grafana`, `victoriametrics_single_password_prometheus` | `CHANGE_ME` | Клиентские пароли |
| `victoriametrics_single_password_vmalert`, `victoriametrics_single_password_backend` | `CHANGE_ME` | Внутренние пароли |
| `victoriametrics_single_*_password_file` | файлы в config root | Пути файлов паролей процессов |
| `victoriametrics_single_hashi_vault_path_password` | project/host path | Базовый Vault path паролей |
| `victoriametrics_single_no_log` | `true` | Скрывать задачи с секретами |
| `victoriametrics_single_https` | `false` | TLS termination на vmauth |
| `victoriametrics_single_ssl_dir` | `config/ssl` | Каталог TLS-файлов |
| `victoriametrics_single_hashi_vault_path`, `victoriametrics_single_hashi_vault_path_root` | пусто | Vault paths сертификата и CA |
| `victoriametrics_single_hashi_vault_path_certificates` | основной path | Выбранный источник сертификатов |
| `victoriametrics_single_certfile`, `victoriametrics_single_cerkeyfile`, `victoriametrics_single_cacertfile` | hostname cert/key, `root.cer` | Имена TLS-файлов |
| `victoriametrics_single_local_certs_path` | `./certs/` | Локальный источник TLS-файлов |
| `victoriametrics_single_certificate_items`, `victoriametrics_single_certificates` | вычисляются | Подготовленное содержимое сертификатов |
| `victoriametrics_single_*_tls_server_name` | inventory hostname | TLS ServerName для vmagent/vmalert |

## Совместимость с inventory роли Prometheus

Совместимость включена по умолчанию (`victoriametrics_single_prometheus_compatibility_enabled: true`). Роль читает прежние переменные `prometheus_*`, поэтому переносить scrape targets и rules в новый формат inventory не требуется:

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

Ссылки на старые `{{ prometheus_config_dir }}/file_sd` и `{{ prometheus_config_dir }}/ssl` в scrape-конфигурации автоматически заменяются путями роли. Если задан непустой `victoriametrics_single_vmalert_notifier_urls`, он имеет приоритет над совместимой Alertmanager-конфигурацией.

`prometheus_remote_write`, `prometheus_remote_read`, `prometheus_web_config` и пользовательский `prometheus_config_file` намеренно не переносятся: запись/чтение и авторизация в этой архитектуре задаются через `vmauth` и флаги процессов. Конфигурация `vmagent` и каждый файл правил проверяются соответствующим бинарником до перезапуска сервисов.

## Inventory и playbook

```yaml
all:
  children:
    victoriametrics_single:
      hosts:
        vm01:
          ansible_host: 10.20.30.11
      vars:
        victoriametrics_single_package_version: "1.148.0-1"
        victoriametrics_single_password_grafana: "{{ vault_vm_grafana_password }}"
        victoriametrics_single_password_prometheus: "{{ vault_vm_prometheus_password }}"
        victoriametrics_single_password_vmalert: "{{ vault_vm_vmalert_password }}"
        victoriametrics_single_password_backend: "{{ vault_vm_backend_password }}"
        victoriametrics_single_vmalert_notifier_urls:
          - "http://alertmanager.example.net:9093"
```

```yaml
---
- name: Deploy single-node VictoriaMetrics
  hosts: victoriametrics_single
  become: true
  roles:
    - role: victoriametrics_single
```

Для HashiCorp Vault используйте lookup-примеры в `defaults/main.yml`. Переключение между inventory/Ansible Vault и HashiCorp Vault выполняется только переменными.

## Доступ

- VMUI: `https://vm.example.net/vmui/`;
- vmagent: `https://vm.example.net/vmagent/`;
- vmalert: `https://vm.example.net/vmalert/`.

Все три URL используют Basic Auth пользователя `grafana`. Prometheus пишет в `https://vm.example.net/api/v1/write` с пользователем `prometheus`.

## Теги и Molecule

Теги: `pre-req`, `user`, `install`, `ssl`/`certs`, `config`, а также opt-in `never,clean`. Clean удаляет сервисы, пакеты и все управляемые данные роли.

Molecule поднимает systemd-контейнер, проверяет идемпотентность, четыре сервиса, запрет прямого GUI-доступа, генерацию file SD и rules из прежних `prometheus_*` переменных и controller-файлов, запись/чтение через `vmauth` и полный цикл recording rule `vmalert`.

```bash
cd roles/victoriametrics_single
molecule test
```
