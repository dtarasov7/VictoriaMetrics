# Внешний Prometheus с записью в vmauth

Установщик предназначен для отдельной машины Linux amd64 с systemd и свободным портом `9090` на loopback. Prometheus опрашивает собственный `/metrics` каждые 15 с, хранит данные локально в `/var/lib/prometheus-self` и передаёт их в `https://redos7:8427/api/v1/write`. Метка `source="external-prometheus"` добавляется при отправке.

## Установка

1. Разверните [кластер](../README.md) и проверьте, что имя `redos7` разрешается с этой машины. Скопируйте сюда каталог `example/prometheus` и публичный CA `root.cer`.
2. Сохраните пароль выбранной учётной записи в читаемый root файл с режимом `0600`. В примере путь к нему — `/root/prometheus-thinned.password`. Содержимое файла должно совпадать с соответствующим паролем из `group_vars/victoriametrics_cluster/secrets.yml` на Ansible-контроллере.
3. Скачайте официальный Linux amd64 архив и возьмите SHA256 со страницы загрузок. Для воспроизводимого примера ниже использован архив 3.13.5 LTS. [Загрузки Prometheus](https://prometheus.io/download/)

```bash
cd /path/to/prometheus-example
curl -fLO https://github.com/prometheus/prometheus/releases/download/v3.13.5/prometheus-3.13.5.linux-amd64.tar.gz
sudo ./install.sh prometheus-3.13.5.linux-amd64.tar.gz \
  0388822ace519c5a3a8ef556a541ce1b536e21d872f82deded465bd27a5a0699 \
  thinned /root/prometheus-thinned.password ./root.cer
```

Установщик проверяет SHA256 и конфигурацию через `promtool`, устанавливает `prometheus-self.service` и запускает его. Для прямого маршрута передайте `direct` и файл с паролем аккаунта `prometheus`. Хранение и опрос на этой машине продолжаются каждые 15 с в обоих режимах. В конфигурации используется один маршрут записи на процесс.

Для собственного DNS-имени или VIP задайте `VMAUTH_URL`, например `sudo VMAUTH_URL=https://vm.example.org:8427/api/v1/write ./install.sh …`. Имя в URL должно быть указано в SAN сертификата. Для публичного CA, которому доверяет ОС, последний аргумент можно опустить. При запуске кластера с профилем `lab-http.yml` задайте `sudo VMAUTH_URL=http://redos7:8427/api/v1/write ./install.sh …` и опустите аргумент CA.

## Проверка

На машине Prometheus проверьте запуск, локальный опрос и ошибки записи.

```bash
systemctl status prometheus-self.service
curl -fsS http://127.0.0.1:9090/-/ready
curl -fsSG http://127.0.0.1:9090/api/v1/query \
  --data-urlencode 'query=up{job="prometheus-self"}'
sudo journalctl -u prometheus-self.service -n 50 --no-pager
```

После нескольких окон убедитесь, что VictoriaMetrics видит серию. `curl` запросит пароль аккаунта `prometheus-reader`. Запрос с `count_over_time` показывает число сохранённых точек за 5 минут. Для непрерывной серии после прогрева это около 20 точек при прямой записи, 10 при окне 30 с и 5 при минутном окне.

```bash
curl -fsSG --cacert ./root.cer --user prometheus-reader \
  https://redos7:8427/api/v1/query \
  --data-urlencode 'query=count_over_time(up{job="prometheus-self",source="external-prometheus"}[5m])'
```

Для сравнения частоты используйте отдельные метки источника или дождитесь, пока точки предыдущего режима выйдут из окна запроса. С профилем `thinning-max-avg.yml` проверяйте `process_resident_memory_bytes` и `go_goroutines`. Ряд `up` при этом сохраняется с исходной частотой.
