"""Сравнивает две версии парсера на одной сохранённой HTML-странице."""

import argparse
import cProfile
import csv
import hashlib
import importlib.util
import os
import platform
import pstats
import sys
import timeit
from contextlib import redirect_stdout
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from unittest.mock import patch

LAB_DIR = Path(__file__).resolve().parent
SAMPLE = LAB_DIR / "data" / "avito_sample.html"
REPEATS = 7


def load_parser(source: Path, output: Path):
    """Возвращает точку входа парсера с общим входом и временным выходом."""
    spec = importlib.util.spec_from_file_location(source.stem, source)
    if spec is None or spec.loader is None:
        raise ValueError(f"Не удалось загрузить {source}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.INPUT_FILE = SAMPLE
    module.OUTPUT_FILE = output
    return module.main


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Путь к исходному avito_parser.py")
    parser.add_argument("--runs", type=int, default=200, help="Запусков в одном замере")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs должен быть положительным")

    current = LAB_DIR / "avito_parser.py"
    with TemporaryDirectory(prefix="lab7-profile-") as temp_dir:
        baseline_csv = Path(temp_dir) / "before.csv"
        current_csv = Path(temp_dir) / "after.csv"
        versions = [
            ("До", load_parser(args.baseline.resolve(), baseline_csv)),
            ("После", load_parser(current, current_csv)),
        ]
        times = {label: [] for label, _ in versions}
        profiles = {}

        with (
            open(os.devnull, "w", encoding="utf-8") as quiet,
            redirect_stdout(quiet),
            patch.object(sys, "argv", [str(current)]),
        ):
            # Меняем порядок, чтобы обе версии работали в одинаковых условиях.
            for repeat in range(REPEATS):
                ordered = versions if repeat % 2 == 0 else reversed(versions)
                for label, run in ordered:
                    elapsed = timeit.timeit(run, number=args.runs)
                    times[label].append(elapsed / args.runs)

            for label, run in versions:
                profile = cProfile.Profile()
                with profile:
                    for _ in range(args.runs):
                        run()
                profiles[label] = profile

        result = current_csv.read_bytes()
        if baseline_csv.read_bytes() != result:
            raise RuntimeError("CSV до и после оптимизации различаются")
        with current_csv.open(encoding="utf-8-sig", newline="") as csv_file:
            count = sum(1 for _ in csv.DictReader(csv_file))

        before_ms = median(times["До"]) * 1000
        after_ms = median(times["После"]) * 1000
        print(f"Python {platform.python_version()}, {platform.system()}")
        print(f"Вход: {SAMPLE.name}, {SAMPLE.stat().st_size} байт, {count} объявлений")
        print(f"Медиана {REPEATS} серий по {args.runs} запусков на версию")
        print("Каждый запуск читает HTML, разбирает объявления и записывает CSV")
        print(f"До: {before_ms:.3f} мс/страницу")
        print(f"После: {after_ms:.3f} мс/страницу")
        print(f"Время сократилось на {100 * (1 - after_ms / before_ms):.1f}%")
        print(f"CSV совпадают побайтно. SHA-256: {hashlib.sha256(result).hexdigest()}")
        for label, profile in profiles.items():
            print(f"\ncProfile — {label.lower()}")
            pstats.Stats(profile).strip_dirs().sort_stats("tottime").print_stats(10)


if __name__ == "__main__":
    main()
