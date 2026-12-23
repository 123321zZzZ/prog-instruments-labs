"""Разбор сохранённой страницы выдачи Avito регулярными выражениями."""

import argparse
import csv
import html
import re
from pathlib import Path

from omegaconf import DictConfig, OmegaConf
from omegaconf.errors import OmegaConfBaseException

BASE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = BASE_DIR / "configs"

ITEM_START_RE = re.compile(r'(?=<div[^>]*data-marker="item"[\s>])')
ITEM_ID_RE = re.compile(r'data-item-id="(\d+)"')
TITLE_RE = re.compile(r'data-marker="item-title"[^>]*>([^<]+)</a>')
URL_RE = re.compile(r'data-marker="item-title"[^>]*href="([^"?]+)')
PRICE_RE = re.compile(r'itemprop="price"[^>]*content="(\d+)"')
CITY_RE = re.compile(r'data-marker="item-location".*?<span[^>]*>([^<]+)', re.DOTALL)
# Заголовок вида «ВАЗ (LADA) Vesta 1.6 MT, 2017, 76 000 км»; пробега может не быть.
TITLE_PARTS_RE = re.compile(r"^(.+?),\s*((?:19|20)\d{2})(?:,\s*(\d[\d\s]*?)\s*км)?")

COLUMNS = ["id", "model", "year", "mileage_km", "price_rub", "city", "url"]


def find(pattern: re.Pattern[str], text: str) -> str:
    """Возвращает первую группу первого совпадения или пустую строку."""
    match = pattern.search(text)
    return html.unescape(match[1]).strip() if match else ""


def parse_item(block: str) -> dict[str, str]:
    """Извлекает поля одного объявления из его HTML."""
    title = TITLE_PARTS_RE.match(find(TITLE_RE, block))
    model, year, mileage = title.groups(default="") if title else ("", "", "")
    return {
        "id": find(ITEM_ID_RE, block),
        "model": model,
        "year": year,
        "mileage_km": re.sub(r"\s", "", mileage),
        "price_rub": find(PRICE_RE, block),
        "city": find(CITY_RE, block),
        "url": find(URL_RE, block),
    }


def load_config(profile: str) -> DictConfig:
    """Загружает общие настройки и применяет выбранный профиль."""
    base = OmegaConf.load(CONFIG_DIR / "base.yaml")
    OmegaConf.set_struct(base, True)
    config = OmegaConf.merge(base, OmegaConf.load(CONFIG_DIR / f"{profile}.yaml"))
    if config.limit is not None and (type(config.limit) is not int or config.limit < 1):
        raise ValueError("limit должен быть положительным целым числом или null")
    delimiter = config.output.delimiter
    if not isinstance(delimiter, str) or len(delimiter) != 1:
        raise ValueError("Разделитель CSV должен состоять из одного символа")
    return config


def main() -> None:
    """Разбирает HTML с учётом настроек профиля и аргументов запуска."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_file", nargs="?", type=Path)
    parser.add_argument("--profile", choices=("dev", "prod"), default="prod")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        config = load_config(args.profile)
        source = args.input_file or BASE_DIR / config.input
        output = args.output or BASE_DIR / config.output.path
        if source.resolve() == output.resolve():
            parser.error("Для CSV нужен отдельный файл")
        page = source.read_text(encoding="utf-8")
    except (OSError, ValueError, OmegaConfBaseException) as error:
        parser.error(str(error))

    blocks = ITEM_START_RE.split(page)[1:]
    items = [parse_item(block) for block in blocks[: config.limit]]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding=config.output.encoding, newline="") as file:
        writer = csv.DictWriter(
            file, fieldnames=COLUMNS, delimiter=config.output.delimiter
        )
        writer.writeheader()
        writer.writerows(items)
    print(f"Сохранено объявлений: {len(items)}. Результат в {output}")


if __name__ == "__main__":
    main()
