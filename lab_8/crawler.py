"""Сбор метаданных главных страниц по HTTP и HTTPS."""

import argparse
import asyncio
import csv
import json
from pathlib import Path

import aiohttp

BASE_DIR = Path(__file__).resolve().parent
MAX_CONNECTIONS = 1000


def read_domains(path: Path) -> list[str]:
    """Поддерживает CSV с доменами и строки вида «номер,домен»."""
    domains = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.reader(file):
            if not row:
                continue
            domain = row[-1].strip().lower()
            if domain and domain not in {"domain", "domain_name"}:
                domains.append(domain)
    return domains


async def fetch(session: aiohttp.ClientSession, url: str) -> dict:
    """Возвращает данные первого ответа, включая перенаправления."""
    result = {
        "status": None,
        "server": None,
        "content_length": None,
        "content_language": [],
        "cookies": [],
        "error": None,
    }
    try:
        async with session.get(url, allow_redirects=False) as response:
            result["status"] = response.status
            result["server"] = response.headers.get("Server")
            result["content_language"] = [
                lang.strip()
                for header in response.headers.getall("Content-Language", [])
                for lang in header.split(",")
                if lang.strip()
            ]
            result["cookies"] = response.headers.getall("Set-Cookie", [])
            size = 0
            async for chunk in response.content.iter_chunked(65536):
                size += len(chunk)
            result["content_length"] = size
    except TimeoutError:
        result["error"] = "Истекло время ожидания"
    except (aiohttp.ClientError, ValueError) as error:
        result["error"] = str(error)
    return result


async def collect_domain(session: aiohttp.ClientSession, domain: str) -> dict:
    """Для одного домена сначала проверяет HTTP, затем HTTPS."""
    row = {"domain": domain}
    for scheme in ("http", "https"):
        data = await fetch(session, f"{scheme}://{domain}/")
        row.update({f"{scheme}_{key}": value for key, value in data.items()})
    row["tls_status"] = "Ok" if row["https_status"] is not None else row["https_error"]
    return row


async def collect_all(domains: list[str], limit: int) -> list[dict]:
    """Обрабатывает не более limit доменов одновременно, сохраняя порядок CSV."""
    pending = iter(enumerate(domains))
    results = [{} for _ in domains]
    connector = aiohttp.TCPConnector(limit=limit, resolver=aiohttp.ThreadedResolver())
    async with aiohttp.ClientSession(
        connector=connector,
        timeout=aiohttp.ClientTimeout(total=15),
        headers={"Accept-Language": "ru-RU"},
        cookie_jar=aiohttp.DummyCookieJar(),
    ) as session:

        async def worker() -> None:
            for index, domain in pending:
                results[index] = await collect_domain(session, domain)

        await asyncio.gather(*(worker() for _ in range(min(limit, len(domains)))))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path, default=BASE_DIR / "domains.csv")
    parser.add_argument("--output", type=Path, default=BASE_DIR / "domain_status.json")
    parser.add_argument("--limit", type=int, default=MAX_CONNECTIONS)
    args = parser.parse_args()
    if not 1 <= args.limit <= MAX_CONNECTIONS:
        parser.error(f"--limit должен быть от 1 до {MAX_CONNECTIONS}")
    if args.csv.resolve() == args.output.resolve():
        parser.error("Для JSON нужен отдельный файл")

    domains = read_domains(args.csv)
    results = asyncio.run(collect_all(domains, args.limit))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as file:
        json.dump(results, file, ensure_ascii=False, indent=2)
    print(f"Обработано доменов: {len(results)}. Результаты в {args.output}")


if __name__ == "__main__":
    main()
