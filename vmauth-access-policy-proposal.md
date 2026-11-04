# Предложение: пользователи vmauth и ограничения чтения через inventory

Статус: интерфейс реализован в роли `roles/victoriametrics_cluster`. Целевой вариант — tenant 0, VictoriaMetrics 1.130.0, Grafana OSS. Для дополнительных аккаунтов используйте в Grafana HTTP method GET; параметры тела POST игнорируются.

## 1. Пользователи в inventory

Список размещается в `group_vars/victoriametrics_cluster.yml`, чтобы все экземпляры vmauth получили одинаковые права:

```yaml
victoriametrics_cluster_vmauth_read_users:
  - username: grafana-team
    password: "{{ vault_vm_grafana_team_password }}"
    access:
      mode: include
      include:
        match: any
        rules:
          - match: all
            jobs: [node-exporter]
            metric_prefixes: [node_cpu_]
          - match: all
            jobs: [payments-api]
            metrics: [http_requests_total]
      exclude:
        match: any
        rules:
          - match: all
            metrics: [node_cpu_guest_seconds_total]
```

Здесь разрешены две пары: CPU-метрики из node-exporter **ИЛИ** http_requests_total из payments-api. Из всего результата исключена node_cpu_guest_seconds_total. Сгенерированные значения `extra_filters[]`:

```text
{job="node-exporter",__name__=~"node_cpu_.*",__name__!="node_cpu_guest_seconds_total"}
{job="payments-api",__name__="http_requests_total",__name__!="node_cpu_guest_seconds_total"}
```

`username` и `password` обязательны. Пароль — отдельная переменная Ansible Vault или значение из HashiCorp Vault. Адреса backend, tenant, Basic Auth backend и диагностические префиксы формирует роль. Пароль не выводится в сообщениях проверки.

## 2. Однозначные правила AND/OR

| Уровень | `match: all` | `match: any` |
| --- | --- | --- |
| Внутри одного правила | Job **AND** имя метрики | Job **OR** имя метрики |
| В блоке `include` | Все правила должны совпасть | Достаточно одного правила |
| В блоке `exclude` | Исключить при совпадении всех правил | Исключить при совпадении любого правила |

Таким образом, «пара» — элемент `rules`, который может содержать job и имя/префикс метрики. Для одного пользователя допускается несколько пар с разными операторами внутри; оператор блока задаёт связь между парами. Правило может содержать только jobs или только условия имени. Вложенные `rules` внутри отдельного правила не поддерживаются: два явных уровня покрывают приведённые варианты и упрощают проверку.

`match` обязателен в каждом блоке и правиле, даже если условие одно. Это исключает скрытый выбор AND/OR.

| Поле правила | Смысл |
| --- | --- |
| `jobs` | Список точных значений сохранённой метки `job`; элементы объединяются OR |
| `metrics` | Список точных имён метрик |
| `metric_prefixes` | Список буквальных начал имён; без regex и без `*` |

`metrics` и `metric_prefixes` образуют **одну** группу выбора имени: точное совпадение с любым именем **ИЛИ** совпадение с любым префиксом. `match` правила объединяет эту группу с jobs. Например, `jobs: [a, b]` и `metrics: [x, y]` с `match: all` означают `(job=a OR job=b) AND (name=x OR name=y)`, а не четыре обязательных совпадения одновременно.

### Режимы доступа

- `mode: all` — все ряды tenant 0. Блоки include/exclude запрещены; для полного набора с исключениями используется mode: exclude.
- `mode: include` — обязателен непустой include; exclude необязателен.
- `mode: exclude` — обязателен непустой exclude; include запрещён. Исходно разрешены все ряды tenant 0.

Итог для include: **Разрешено = Include AND NOT Exclude**. Для exclude: **Разрешено = NOT Exclude**. Отсутствующий необязательный блок exclude означает отсутствие исключений.

Исключения глобальны для пользователя и применяются ко всем разрешающим ветвям. Нет правила «последняя запись побеждает»; перестановка правил не меняет результат. Исключённый ряд нельзя разрешить другой парой include.

Имена jobs и метрик чувствительны к регистру. Если job отсутствует, его значение при сопоставлении считается пустым: `job="node-exporter"` не совпадает, а `job!="node-exporter"` совпадает. Роль не определяет тип экспортера по имени процесса или порту.

## 3. Как читать сгенерированные выражения

В примерах приведены значения параметра **`extra_filters[]`**, а не самостоятельные запросы пользователя и не новые поля схемы vmauth. Один селектор `{...}` содержит AND условий. Несколько селекторов передаются повторяющимся `extra_filters[]` и образуют OR разрешённых ветвей. Поле `filters` в inventory не требуется.

В vmauth нет предлагаемого поля `access`: роль преобразует его в поддерживаемые `url_map` и `url_prefix`. Для каждого селектора F в URL записываются оба варианта имени параметра: `extra_filters=F` и `extra_filters[]=F`. Повторение одинаковой ветви не меняет OR-результат. `extra_label` не добавляется: на 1.130.0 его условия пересекаются с extra_filters через AND и могут только сузить доступ. Пустой extra_label недопустим. `merge_query_args: []` задаётся явно. Для дополнительных аккаунтов закреплён заголовок `Content-Type: application/octet-stream`, чтобы vmselect не принимал клиентские фильтры из form-body через OR. Параметры чтения передавайте в URL; в Grafana выберите GET. Значения URL кодируются автоматически.

Для mode: all обязательного ограничивающего выражения нет. Для ошибочного inventory конфигурация вообще не генерируется: задача Ansible завершается до замены действующего файла.

## 4. Примеры

Во всех примерах ниже показан блок `access` одного пользователя. Его нужно поместить рядом с `username` и `password`, как в разделе 1.

### Пример 1. Все метрики

```yaml
access:
  mode: all
```

Пользователь читает все ряды tenant 0. Дополнительный ограничивающий фильтр не добавляется. Это явное разрешение полного чтения; права записи и диагностики из него не следуют.

Логика:

```text
TRUE
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
Ограничивающий фильтр не добавляется: разрешены все ряды tenant 0.
```

### Пример 2. Исключить все метрики Node Exporter

```yaml
access:
  mode: exclude
  exclude:
    match: any
    rules:
    - match: all
      jobs:
      - node-exporter
```

Запрещены все ряды с job="node-exporter", включая node_*, go_*, process_* и up. Ряды других jobs разрешены. Ряды без job также разрешены: они не совпадают с исключением. Имя job должно соответствовать реально сохранённой метке.

Логика:

```text
NOT (job = node-exporter)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job!="node-exporter"}
```

### Пример 3. Разрешить точные имена и префикс

```yaml
access:
  mode: include
  include:
    match: any
    rules:
    - match: all
      metrics:
      - up
      - http_requests_total
      metric_prefixes:
      - http_request_duration_seconds_
```

Разрешены up, http_requests_total и любые имена, начинающиеся с http_request_duration_seconds_. Источник job любой. metrics и metric_prefixes вместе образуют одну группу выбора имени и всегда объединяются через OR.

Логика:

```text
name = up OR name = http_requests_total OR name starts with http_request_duration_seconds_
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{__name__=~"up|http_requests_total|http_request_duration_seconds_.*"}
```

### Пример 4. Job AND метрика внутри одной пары

```yaml
access:
  mode: include
  include:
    match: any
    rules:
    - match: all
      jobs:
      - node-exporter
      metric_prefixes:
      - node_cpu_
      - node_memory_
```

Разрешены только CPU- и memory-метрики из job node-exporter. up из этого job запрещён; node_cpu_seconds_total из другого job тоже запрещён.

Логика:

```text
(job = node-exporter) AND (name starts with node_cpu_ OR node_memory_)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job="node-exporter",__name__=~"node_cpu_.*|node_memory_.*"}
```

### Пример 5. Job OR метрика внутри одной пары

```yaml
access:
  mode: include
  include:
    match: any
    rules:
    - match: any
      jobs:
      - node-exporter
      metric_prefixes:
      - node_cpu_
      - node_memory_
```

Разрешены все метрики job node-exporter, а также CPU- и memory-метрики из любых других jobs. Поэтому up из node-exporter разрешён. Это более широкое разрешение, чем в примере 4.

Логика:

```text
(job = node-exporter) OR (name starts with node_cpu_ OR node_memory_)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job="node-exporter"}
{__name__=~"node_cpu_.*|node_memory_.*"}
```

### Пример 6. Несколько пар, объединённых через OR

```yaml
access:
  mode: include
  include:
    match: any
    rules:
    - match: all
      jobs:
      - node-exporter
      metric_prefixes:
      - node_cpu_
    - match: all
      jobs:
      - payments-api
      metrics:
      - http_requests_total
```

Пользователю доступны CPU-метрики из node-exporter и http_requests_total из payments-api. http_requests_total из node-exporter и CPU-метрики из payments-api запрещены: пары не перемешиваются.

Логика:

```text
(job = node-exporter AND name starts with node_cpu_) OR (job = payments-api AND name = http_requests_total)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job="node-exporter",__name__=~"node_cpu_.*"}
{job="payments-api",__name__="http_requests_total"}
```

### Пример 7. Несколько правил, объединённых через AND

```yaml
access:
  mode: include
  include:
    match: all
    rules:
    - match: all
      jobs:
      - node-exporter
      - payments-api
    - match: all
      metric_prefixes:
      - node_
      - http_
```

Нужно одновременно попасть в разрешённый набор jobs и в разрешённый набор префиксов. Например, node_cpu_seconds_total из node-exporter разрешён, up из node-exporter запрещён, http_requests_total из другого job запрещён.

Логика:

```text
(job in [node-exporter, payments-api]) AND (name starts with node_ OR http_)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job=~"node-exporter|payments-api",__name__=~"node_.*|http_.*"}
```

### Пример 8. Префикс разрешён, часть префикса исключена

```yaml
access:
  mode: include
  include:
    match: any
    rules:
    - match: all
      metric_prefixes:
      - node_
  exclude:
    match: any
    rules:
    - match: all
      metric_prefixes:
      - node_network_
```

node_cpu_seconds_total разрешён. node_network_receive_bytes_total запрещён, хотя подходит под включающий префикс node_. up запрещён, потому что не подходит под include. Порядок записей не изменяет результат.

Логика:

```text
(name starts with node_) AND NOT (name starts with node_network_)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{__name__=~"node_.*",__name__!~"node_network_.*"}
```

### Пример 9. Исключённый job перекрывает явное разрешение

```yaml
access:
  mode: include
  include:
    match: any
    rules:
    - match: all
      jobs:
      - node-exporter
    - match: all
      metrics:
      - up
  exclude:
    match: any
    rules:
    - match: all
      jobs:
      - node-exporter
```

Все данные node-exporter запрещены, включая явно разрешённый up. Разрешён только up из остальных jobs. Первая ветвь фильтра противоречива и не выбирает ни одного ряда; компилятор может удалить её без изменения результата.

Логика:

```text
((job = node-exporter) OR (name = up)) AND NOT (job = node-exporter)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job="node-exporter",job!="node-exporter"}
{__name__="up",job!="node-exporter"}
```

### Пример 10. Исключить только сочетание job AND метрика

```yaml
access:
  mode: exclude
  exclude:
    match: any
    rules:
    - match: all
      jobs:
      - node-exporter
      metric_prefixes:
      - node_network_
```

Запрещены сетевые метрики именно из node-exporter. node_cpu_seconds_total из node-exporter разрешён; node_network_receive_bytes_total из другого job тоже разрешён. По закону де Моргана отрицание AND превращается в OR двух отрицаний.

Логика:

```text
NOT (job = node-exporter AND name starts with node_network_) = (job != node-exporter) OR (name does not start with node_network_)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job!="node-exporter"}
{__name__!~"node_network_.*"}
```

### Пример 11. Исключить job OR метрику

```yaml
access:
  mode: exclude
  exclude:
    match: any
    rules:
    - match: any
      jobs:
      - node-exporter
      metric_prefixes:
      - node_network_
```

Запрещены все метрики node-exporter и сетевые node_network_* из любых jobs. Разрешены лишь ряды, не совпадающие ни с одним исключением. Это строже примера 10.

Логика:

```text
NOT (job = node-exporter OR name starts with node_network_) = (job != node-exporter) AND (name does not start with node_network_)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job!="node-exporter",__name__!~"node_network_.*"}
```

### Пример 12. Несколько пар и несколько глобальных исключений

```yaml
access:
  mode: include
  include:
    match: any
    rules:
    - match: all
      jobs:
      - node-exporter
      metric_prefixes:
      - node_
    - match: all
      jobs:
      - payments-api
      metric_prefixes:
      - http_
  exclude:
    match: any
    rules:
    - match: all
      metrics:
      - node_cpu_seconds_total
    - match: all
      metric_prefixes:
      - http_debug_
```

Разрешены node_* из node-exporter и http_* из payments-api. Из всех разрешённых ветвей удаляются node_cpu_seconds_total и http_debug_*. Например, node_memory_MemAvailable_bytes разрешён, node_cpu_seconds_total запрещён; http_requests_total разрешён, http_debug_requests_total запрещён.

Логика:

```text
((job = node-exporter AND name starts with node_) OR (job = payments-api AND name starts with http_)) AND NOT (name = node_cpu_seconds_total OR name starts with http_debug_)
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job="node-exporter",__name__=~"node_.*",__name__!="node_cpu_seconds_total",__name__!~"http_debug_.*"}
{job="payments-api",__name__=~"http_.*",__name__!="node_cpu_seconds_total",__name__!~"http_debug_.*"}
```

### Пример 13. AND между отдельными правилами исключения

```yaml
access:
  mode: exclude
  exclude:
    match: all
    rules:
    - match: all
      jobs:
      - node-exporter
    - match: all
      metric_prefixes:
      - node_network_
```

Отдельные правила exclude объединены через AND: исключается только их пересечение. Результат совпадает с примером 10. Замена exclude.match на any дала бы результат примера 11.

Логика:

```text
NOT ((job = node-exporter) AND (name starts with node_network_))
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{job!="node-exporter"}
{__name__!~"node_network_.*"}
```

### Пример 14. Полный конфликт разрешения и исключения

```yaml
access:
  mode: include
  include:
    match: any
    rules:
    - match: all
      metrics:
      - up
  exclude:
    match: any
    rules:
    - match: all
      metrics:
      - up
```

Ни одного разрешённого ряда. Нельзя удалять последний противоречивый фильтр и отправлять запрос без ограничения: это открыло бы все метрики. Допустимо сохранить противоречивый селектор или запретить такой профиль при проверке, но не превращать его в mode: all.

Логика:

```text
(name = up) AND NOT (name = up) = FALSE
```

Сгенерированное выражение для vmauth — значения `extra_filters[]`:

```text
{__name__="up",__name__!="up"}
```

## 5. Фрагмент vmauth, который роль получает для примера 4

Ниже место добавления пользователя в общий файл. Пароль и backend Authorization показаны заполнителями; роль подставляет секреты из переменных. Все три backend получают один и тот же фильтр.

```yaml
users:
  - username: grafana-node-cpu-memory
    password: "<пароль_пользователя_из_переменной>"
    url_map:
      - src_paths:
          - "/api/v1/query"
          - "/api/v1/query_range"
          - "/api/v1/series"
          - "/api/v1/labels"
          - "/api/v1/label/[^/]+/values"
        merge_query_args: []
        url_prefix:
          - 'http://10.0.0.11:8481/diag/vmselect/vm-node-1/select/0/prometheus/?extra_filters=%7Bjob%3D%22node-exporter%22%2C__name__%3D~%22node_cpu_.%2A%7Cnode_memory_.%2A%22%7D&extra_filters%5B%5D=%7Bjob%3D%22node-exporter%22%2C__name__%3D~%22node_cpu_.%2A%7Cnode_memory_.%2A%22%7D'
          - 'http://10.0.0.12:8481/diag/vmselect/vm-node-2/select/0/prometheus/?extra_filters=%7Bjob%3D%22node-exporter%22%2C__name__%3D~%22node_cpu_.%2A%7Cnode_memory_.%2A%22%7D&extra_filters%5B%5D=%7Bjob%3D%22node-exporter%22%2C__name__%3D~%22node_cpu_.%2A%7Cnode_memory_.%2A%22%7D'
          - 'http://10.0.0.13:8481/diag/vmselect/vm-node-3/select/0/prometheus/?extra_filters=%7Bjob%3D%22node-exporter%22%2C__name__%3D~%22node_cpu_.%2A%7Cnode_memory_.%2A%22%7D&extra_filters%5B%5D=%7Bjob%3D%22node-exporter%22%2C__name__%3D~%22node_cpu_.%2A%7Cnode_memory_.%2A%22%7D'
        headers:
          - "Content-Type: application/octet-stream"
          - "Authorization: Basic <base64_внутренней_учётной_записи>"
        load_balancing_policy: least_loaded
        retry_status_codes: [500, 502, 503]
```

Для двух ветвей F1 и F2 из примера 6 декодированное содержимое query string имеет вид:

```text
extra_filters={job="node-exporter",__name__=~"node_cpu_.*"}
extra_filters[]={job="node-exporter",__name__=~"node_cpu_.*"}
extra_filters={job="payments-api",__name__="http_requests_total"}
extra_filters[]={job="payments-api",__name__="http_requests_total"}
```

В URL строки соединяются через `&`, ключи и значения URL-кодируются. Это две разрешающие ветви, а не два независимых запрета. Исключения должны заранее входить в каждую итоговую разрешающую ветвь, как в примере 12. Добавление отдельного «запрещающего» селектора ещё одним extra_filters[] не реализует запрет: он присоединяется через OR и может расширить доступ.

## 6. Что означает «опечатка в названии поля»

Роль проверяет структуру по списку допустимых ключей. Она не должна молча игнорировать неизвестный ключ и продолжать генерацию более широкого доступа.

| Где | Допустимые ключи |
| --- | --- |
| Пользователь | `username`, `password`, `access` |
| `access` | `mode`, `include`, `exclude` |
| Блок include/exclude | `match`, `rules` |
| Элемент rules | `match`, `jobs`, `metrics`, `metric_prefixes` |

### Ошибка A: `metrcs` вместо `metrics`

```yaml
access:
  mode: include
  include:
    match: any
    rules:
      - match: all
        jobs: [node-exporter]
        metrcs: [node_cpu_seconds_total]
```

Ошибка: `read_users[0].access.include.rules[0]: неизвестное поле 'metrcs'; допустимы match, jobs, metrics, metric_prefixes`.

**Выражение vmauth не генерируется.** Если проигнорировать metrcs, останется только jobs и пользователь получит все метрики node-exporter вместо одной.

### Ошибка B: `exlude` вместо `exclude`

```yaml
access:
  mode: include
  include:
    match: any
    rules:
      - match: all
        metric_prefixes: [node_]
  exlude:
    match: any
    rules:
      - match: all
        metric_prefixes: [node_network_]
```

Ошибка: `read_users[0].access: неизвестное поле 'exlude'; допустимы mode, include, exclude`.

**Выражение vmauth не генерируется.** Игнорирование опечатки открыло бы node_network_*.

### Ошибка C: неверное значение оператора

```yaml
access:
  mode: include
  include:
    match: and
    rules:
      - match: all
        jobs: [node-exporter]
```

Поле match написано правильно, но значение and не входит в интерфейс: используются `all` для AND и `any` для OR. **Выражение не генерируется.** Сообщение: `access.include.match: ожидается all или any, получено and`.

### Ошибка D: строка вместо списка

```yaml
access:
  mode: exclude
  exclude:
    match: any
    rules:
      - match: all
        jobs: node-exporter
```

Нужно `jobs: [node-exporter]`. **Выражение не генерируется:** `access.exclude.rules[0].jobs: ожидается непустой список непустых строк`.

### Ошибка E: пустое правило или пустой список

```yaml
access:
  mode: include
  include:
    match: any
    rules:
      - match: all
        jobs: []
```

**Выражение не генерируется.** Пустые rules, пустые списки, пустые строки и правила без jobs/metrics/metric_prefixes недопустимы. Иначе all по пустому набору мог бы случайно означать полный доступ.

### Ошибка F: звёздочка в буквальном префиксе

```yaml
access:
  mode: include
  include:
    match: any
    rules:
      - match: all
        metric_prefixes: [node_cpu_*]
```

Нужно `metric_prefixes: [node_cpu_]`. В этом интерфейсе не принимаются wildcard/regex-шаблоны. **Выражение не генерируется:** `metric_prefixes[0]: укажите буквальный префикс без '*'`.

### Ошибка G: опечатка в значении job

```yaml
access:
  mode: exclude
  exclude:
    match: any
    rules:
      - match: all
        jobs: [node-exproter]
```

Это **не ошибка названия поля**. Структура корректна, поэтому будет сгенерировано:

```text
{job!="node-exproter"}
```

Если фактический job называется node-exporter, он не будет исключён. Статическая проверка роли не может гарантированно обнаружить такую опечатку: данные и jobs могут появиться позже. Проверка соответствия значений реальным меткам — отдельная интеграционная проверка. Не следует обещать, что Ansible автоматически исправит или распознает все ошибки в именах данных.

## 7. Преобразование и проверки

1. Проверить схему inventory, обязательные поля, типы и допустимые значения. Проверять неизвестные поля на всех уровнях; уникальность username — также относительно штатных учётных записей.
2. Превратить jobs и имена метрик в точные сравнения или экранированные regex-альтернативы. Для префиксов добавлять `.*` после экранирования. Экранировать отдельно regex, строку селектора и URL; не вставлять пользовательскую строку в regex без обработки.
3. Собрать логическое дерево include/exclude. Вычислить `Include AND NOT Exclude`, затем привести его к OR ветвей, каждая из которых содержит только AND сравнений. При отрицании использовать законы де Моргана: `NOT(A AND B) = NOT A OR NOT B`, `NOT(A OR B) = NOT A AND NOT B`.
4. Сериализовать каждую ветвь в селектор и параметры url_prefix. Не подменять этот шаг PromQL-выражением `selector1 or selector2` внутри одного extra_filters[]: параметр ожидает селектор, а не произвольный запрос.
5. Зафиксировать оба варианта extra_filters и запретить их слияние с клиентскими значениями; исключить обработку form-body для дополнительных аккаунтов. Разрешить только проверенные API чтения; для таких пользователей не формировать маршруты записи, диагностики, GUI или универсальный маршрут `.*`.
6. Ограничить размер результата развёртки, например максимум 64 итоговые ветви на пользователя. При превышении — явная ошибка с указанием пользователя; нельзя отбросить часть ограничений или молча заменить политику. В роли лимит по умолчанию — 64, переменная `victoriametrics_cluster_vmauth_max_policy_branches`.
7. Проверить конфигурацию через vmauth -dryRun до замены рабочего файла. Эта проверка не заменяет проверки логики фильтров и фактической авторизации.

Исключения с AND могут давать несколько разрешающих ветвей, как в примере 10. Это не ошибка: формат inventory проще внутреннего представления. Комбинации многих AND/OR могут разрастаться, поэтому нужен предел количества ветвей.

Матрица интеграционных проверок на версии 1.130.0 (параметры чтения в URL): разрешённые и запрещённые данные для всех примеров; GET и POST; query/query_range, series, labels и label values; попытки передать собственные фильтры через URL, повторяющиеся параметры и тело запроса; неизменность результата при выборе любого vmauth/backend. При обнаружении обхода вариант нельзя считать готовой границей доступа — сначала устраняется обход или явно ограничивается поддерживаемый способ запросов.

Для API labels не должна включаться настройка игнорирования extra filters. Прямой обход vmauth через backend закрывается сетью и backend-аутентификацией. Эти условия относятся к реально выдаваемому доступу, а не только к внешнему виду datasource Grafana.

Ограничения применяются к сохранённым рядам и их labels. Если recording rule создала новый ряд на основе запрещённых данных под другим именем/job, доступ к этому новому ряду определяется его собственными именем и labels: происхождение данных автоматически не отслеживается.

## 8. Источники

- [VictoriaMetrics: принудительные фильтры запросов](https://docs.victoriametrics.com/victoriametrics/single-server-victoriametrics/#prometheus-querying-api-enhancements).
- [vmauth: защита параметров фильтрации](https://docs.victoriametrics.com/victoriametrics/vmauth/#security).
- [vmauth: обработка query args](https://docs.victoriametrics.com/victoriametrics/vmauth/#query-args-handling).
- [Обработка extra_label и extra_filters в vmselect 1.130.0](https://github.com/VictoriaMetrics/VictoriaMetrics/blob/v1.130.0/app/vmselect/searchutil/searchutil.go).
- [Документация vmauth для версии 1.130.0](https://github.com/VictoriaMetrics/VictoriaMetrics/blob/v1.130.0/docs/victoriametrics/vmauth.md).

Проверка логики примеров: 14 политик × 55 сочетаний имени метрики и job, включая отсутствующий job. Сопоставлены непосредственно правила inventory и приведённые итоговые селекторы. Это проверка логики предложения, а не проверка бинарников vmauth/vmselect.

## 9. Применение и предварительный отчёт

```bash
ansible-playbook -i inventory.yml cluster.yml --tags vmauth
ansible-playbook -i inventory.yml cluster.yml --tags vmauth -e victoriametrics_cluster_vmauth_dry=true
```

Dry-режим сохраняет `{{ playbook_dir }}/vmauth-dry/{{ inventory_hostname }}.json` на контроллере, не меняя конфигурацию и службы узлов. Путь переопределяется `victoriametrics_cluster_vmauth_dry_report` и должен быть абсолютным и уникальным для узла. Отчёт содержит add/remove/change, пути и значения до/после со скрытыми секретами. Это отдельный режим, а не замена `--check`. [Описание переменных, TLS и границ тегированного запуска](roles/victoriametrics_cluster/README.md).
