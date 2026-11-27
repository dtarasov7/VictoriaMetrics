# VictoriaMetrics на трёх узлах RedOS 7

В [inventory.yml](inventory.yml) заданы `redos7`, `redos7-02` и `redos7-03`. На каждом узле разворачиваются компоненты кластера с RF=2. Внешний Prometheus в этом примере подключается к `vmauth` на `redos7:8427`. Доступность этого адреса зависит от `redos7`. Если для входа уже есть VIP или балансировщик, его URL можно задать в [установщике Prometheus](prometheus/README.md).

## Подготовка

1. Проверьте разрешение имён узлов с Ansible-контроллера и из кластера. Если SSH использует отдельные адреса, задайте `ansible_host` в inventory. На узлах нужны доступные через пакетный менеджер RPM выбранной версии VictoriaMetrics. Проверьте имена пакетов в вашем репозитории и при необходимости задайте `victoriametrics_cluster_packages` в [group_vars](group_vars/victoriametrics_cluster/cluster.yml). Пользователю Ansible нужен доступ по SSH с повышением прав.
2. Разрешите внешнему Prometheus подключение к `redos7:8427`. Backend HTTP-порты и порты хранения `8400/8401` оставьте в сети кластера. Дополнительный `vmagent` принимает трафик от `vmauth` на `8430`.
3. Положите в `example/certs/` PEM-файлы `root.cer`, `redos7.cer`, `redos7-02.cer`, `redos7-03.cer` и соответствующие `.key`. SAN каждого сертификата должен содержать имя узла. Передайте внешнему Prometheus только публичный CA `root.cer`.
4. Скопируйте [шаблон](group_vars/victoriametrics_cluster/secrets.yml.example) в локальный `secrets.yml` и замените значения на отдельные случайные строки от 12 символов. Ansible подхватит файл из `group_vars` автоматически. Файл хранится открытым текстом с правами `0600` и исключён из Git. Пароль учётной записи `prometheus-thinned` передайте внешнему Prometheus через защищённый файл.

```bash
cd example
umask 077
cp -i group_vars/victoriametrics_cluster/secrets.yml.example group_vars/victoriametrics_cluster/secrets.yml
chmod 0600 group_vars/victoriametrics_cluster/secrets.yml
```

Выполняйте `python3.8 generate_password.py` для каждого поля в `secrets.yml`. Скрипт печатает пароль из 32 шестнадцатеричных символов. Вставляйте его в кавычки, как в шаблоне.

## Развёртывание

```bash
ansible-inventory --graph
ansible-playbook cluster.yml --syntax-check
ansible-playbook cluster.yml
```

При необходимости добавьте `-u SSH_USER` и `--ask-become-pass`. Для обычного последовательного обновления работающего кластера добавьте `-e vm_example_serial=1`.

Если установка пакетов или другой шаг завершится ошибкой на любом узле, playbook остановит развёртывание всех узлов после текущей задачи. Успешная RPM-транзакция на другом узле сохранится. После устранения ошибки повторите полный запуск на всей группе.

Чтобы предварительно посмотреть маршруты и изменения `vmauth`, создайте отчёты с замаскированными секретами в `example/vmauth-dry/`.

```bash
ansible-playbook cluster.yml --tags vmauth -e victoriametrics_cluster_vmauth_dry=true
```

## Варианты vmauth

| Учётная запись | Доступ |
| --- | --- |
| `prometheus` | Стандартный `/api/v1/write` напрямую в `vminsert` |
| `prometheus-thinned` | Тот же путь, выделенный `vmagent` с окном 30 с и переключением между тремя узлами |
| `grafana` | Чтение через API Grafana datasource |
| `grafana-metrics-reader` | Чтение серий job `grafana-redos1` и метаданных всего тенанта |
| `gui` | Интерфейсы `/vmui/`, `/vmagent/` и `/vmalert/` |
| `diagnostics` | Адресная диагностика, например `/diag/vmstorage/redos7-02/metrics` |
| `prometheus-reader` | Только выбранные метрики job `prometheus-self` |
| `platform-reader` | Чтение API с исключением job `prometheus-self` |
| `snapshots-reader` | Список снимков, например `/admin/vmstorage/redos7/snapshot/list` |
| `redos7-reloader` | Перезагрузка конфигурации штатного `vmagent` и `vmalert` на `redos7` |
| `vmalert` | Служебное чтение и запись для вычисления правил |

Для дополнительных аккаунтов чтения укажите в Grafana метод GET. Настройки хранятся в [group_vars](group_vars/victoriametrics_cluster/cluster.yml).

### Метрики Grafana на redos1

Штатные `vmagent` опрашивают `http://redos1:3000/metrics` каждые 15 с. Имя `redos1` должно разрешаться с каждого узла кластера, а Grafana должна отдавать метрики на этом пути. [Настройка метрик Grafana](https://grafana.com/docs/grafana/latest/setup-grafana/set-up-grafana-monitoring/#view-grafana-internal-metrics)

Для datasource типа **Prometheus** укажите базовый URL `https://redos7:8427` (`http://redos7:8427` с профилем `lab-http.yml`), включите Basic Auth с пользователем `grafana-metrics-reader` и выберите **GET** в поле **Advanced settings → HTTP method**. При стандартном POST Grafana отправляет выражение в теле запроса, а этот маршрут читает параметры запроса из URL. В таком случае **Save & test** может вернуть `422 missing query arg`. [Настройка datasource Prometheus](https://grafana.com/docs/grafana/latest/datasources/prometheus/configure/)

Metrics Drilldown 3.0.0 отдельно запрашивает `/api/v1/metadata` для типов и описаний метрик. В примере у `grafana-metrics-reader` задано `allow_metadata: true`. Метаданные относятся ко всему тенанту, а ряды по-прежнему ограничены `job="grafana-redos1"`. Если установить `allow_metadata: false` или убрать поле, маршрут закроется и Drilldown может показывать предупреждения `missing route`. [Запросы метаданных в Drilldown](https://github.com/grafana/metrics-drilldown/blob/v3.0.0/src/AppDataTrail/MetricDatasourceHelper/MetricDatasourceHelper.ts) · [Обработчик VictoriaMetrics 1.130.0 Cluster](https://github.com/VictoriaMetrics/VictoriaMetrics/blob/v1.130.0-cluster/app/vmselect/prometheus/prometheus.go)

Если `secrets.yml` уже создан, добавьте отдельный пароль `vm_example_grafana_metrics_reader_password`. Примените пример полным запуском `ansible-playbook cluster.yml`, чтобы обновились и scrape job, и маршрут `vmauth`. Проверка через API вернёт `1` при успешном опросе Grafana. `curl` запросит пароль пользователя.

```bash
curl -fsSG --cacert certs/root.cer --user grafana-metrics-reader \
  https://redos7:8427/api/v1/query \
  --data-urlencode 'query=up{job="grafana-redos1",instance="redos1:3000"}'
```

### Профили

Базовый вариант использует HTTPS на входе в `vmauth` и HTTP между компонентами. Любой из следующих вариантов задаётся дополнительным аргументом полного запуска `ansible-playbook cluster.yml`.

| Аргумент | Результат |
| --- | --- |
| `-e @profiles/direct-only.yml` | Только прямой маршрут Prometheus |
| `-e victoriametrics_cluster_vmagent_thinning_interval=1m` | Последняя точка каждой серии за минуту |
| `-e @profiles/thinning-max-avg.yml` | Минутный максимум `process_resident_memory_bytes` и среднее `go_goroutines`, оба под исходными именами. Остальные серии проходят с исходной частотой |
| `-e @profiles/internal-https.yml` | HTTPS также для внутреннего HTTP-трафика |
| `-e @profiles/access-log.yml` | Версия 1.146.0 и журнал запросов для выбранных аккаунтов. Требуются её RPM |
| `-e @profiles/lab-http.yml` | HTTP на входе и внутри, для изолированного стенда. Basic Auth передаётся без шифрования |

Профиль access log перечисляет `prometheus-thinned` и предполагает включённое прореживание. Для профиля HTTP используйте соответствующий URL при [установке внешнего Prometheus](prometheus/README.md).
