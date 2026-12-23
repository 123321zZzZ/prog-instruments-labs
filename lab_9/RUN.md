# Настройки парсера Avito

Команды для запуска из корня ветки `lab9`

```bash
python -m pip install -r lab_9/requirements.txt
python lab_9/avito_parser.py --profile dev
python lab_9/avito_parser.py --profile prod
```

OmegaConf загружает общие настройки из `configs/base.yaml`, затем накладывает выбранный профиль. В профиле задаются обязательные поля `limit` и `output.path`.

| Профиль | Объявления | Файл в lab_9 | Разделитель |
|---|---|---|---|
| dev | Первые 5 | results/preview.csv | Точка с запятой |
| prod (по умолчанию) | Все | results/listings.csv | Запятая |

Пути из YAML отсчитываются от каталога скрипта. Аргументы командной строки имеют приоритет и задаются относительно текущего каталога.

```bash
python lab_9/avito_parser.py lab_9/data/avito_sample.html --profile dev --output lab_9/results/custom.csv
```
