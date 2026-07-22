# Конвертер CSV в Prometheus

`oss_csv_to_prom.py` преобразует CSV-файлы, созданные ролью `oss-inventory` или модулем `collect_oss_version`, в файл формата Prometheus text exposition.

## Назначение

Скрипт нужен для интеграции результатов инвентаризации OSS с `node_exporter` textfile collector или другим сборщиком, который читает `.prom` файлы. Он собирает все `*.csv` из указанного каталога и формирует два набора метрик:

- `oss_version_and_port`: полная метрика со всеми CSV-полями в виде labels, кроме `scandate`;
- `oss_version`: сокращенная метрика без labels `binpath`, `bindip`, `details`, `port` и `tls`.

Значение обеих метрик равно полю `scandate`, преобразованному в Unix epoch seconds, то есть в формат команды `date +%s`.

## Правила labels

- CSV-поле `nodename` становится label `nodename`;
- CSV-поле `os` становится label `os`;
- CSV-поле `appname` становится label `appname`;
- старые CSV-поля `app`, `application` и `software`, если встретятся во входном файле, также становятся label `appname`;
- CSV-поле `informsys` становится label `is`;
- CSV-поле `env` становится label `env`.

## Использование

```bash
./oss_csv_to_prom.py /path/to/csv_dir
```

По умолчанию результат пишется в текущий рабочий каталог:

```text
./<имя_csv_каталога>.prom
```

Путь к результирующему файлу можно задать явно:

```bash
./oss_csv_to_prom.py /path/to/csv_dir --output /var/lib/node_exporter/textfile_collector/oss.prom
```

Имена метрик можно переопределить:

```bash
./oss_csv_to_prom.py /path/to/csv_dir \
  --metric-name oss_version_and_port \
  --short-metric-name oss_version
```

## Пример результата

```text
oss_version_and_port{nodename="redos1",os="RedS",appname="nginx",version="1.28.0",binpath="/usr/sbin/nginx",is="billing",env="prod",group="frontend",bindip="0.0.0.0",port="443",tls="tls",run="yes",details=""} 1777817400
oss_version{nodename="redos1",os="RedS",appname="nginx",version="1.28.0",is="billing",env="prod",group="frontend",run="yes"} 1777817400
```
