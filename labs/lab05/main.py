import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from labs.lab05.analysis import build_summary, clean_records, summarize_groups
from labs.lab05.parsing import read_pages
from shared.student import VARIANT_NUMBER

# поріг швидкості вітру для варіанта 09 становить 15 м/с
THRESHOLDS = {9: 15}


def _write_results(
    output_dir: Path, tables: dict[str, pd.DataFrame], summary_json: str
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    # порожня папка захищає результати попередніх запусків від перезапису
    if any(output_dir.iterdir()):
        raise ValueError("Каталог результатів має бути порожнім.")

    for filename, table in tables.items():
        with (output_dir / filename).open("x", encoding="utf-8", newline="") as output:
            table.to_csv(output, index=False, lineterminator="\n")
    with (output_dir / "summary.json").open(
        "x", encoding="utf-8", newline=""
    ) as output:
        output.write(summary_json)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Аналіз погодних спостережень з HTML.")
    parser.add_argument("--input-dir", required=True, type=Path, help="Каталог з HTML")
    parser.add_argument(
        "--output-dir", required=True, type=Path, help="Каталог результатів"
    )
    args = parser.parse_args(argv)

    threshold = THRESHOLDS.get(VARIANT_NUMBER)
    if threshold is None:
        print(f"Для варіанта {VARIANT_NUMBER} відсутні налаштування.", file=sys.stderr)
        return 1

    try:
        raw = pd.DataFrame(read_pages(args.input_dir))
        clean, rejected, quality = clean_records(raw)
        if clean.empty:
            raise ValueError("Після очищення не залишилося придатних рядків.")
        summary = build_summary(clean, quality, VARIANT_NUMBER, threshold)
        summary_json = json.dumps(
            summary, ensure_ascii=False, indent=2, allow_nan=False
        )
        tables = {
            "clean.csv": clean,
            "rejected.csv": rejected,
            "group_summary.csv": summarize_groups(clean, threshold),
        }
    except ValueError as exc:
        print(f"Помилка обробки даних із «{args.input_dir}». {exc}", file=sys.stderr)
        return 1

    try:
        _write_results(args.output_dir, tables, summary_json + "\n")
    except (OSError, UnicodeError) as exc:
        print(
            f"Не вдалося записати файли в «{args.output_dir}». Результат неповний. {exc}",
            file=sys.stderr,
        )
        return 1
    except ValueError as exc:
        print(f"Помилка для каталогу «{args.output_dir}». {exc}", file=sys.stderr)
        return 1

    print(f"Результати збережено в «{args.output_dir}».")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
