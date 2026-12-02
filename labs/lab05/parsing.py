from pathlib import Path

from bs4 import BeautifulSoup, Tag


def parse_page(html: str, source_file: str) -> list[dict[str, str | int]]:
    """Вилучити первинні записи з HTML, зберігаючи числові поля як текст."""
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one("main#measurements")
    if container is None:
        raise ValueError("Відсутній контейнер main#measurements.")

    # шукаємо картки лише всередині контейнера зі спостереженнями
    cards = container.select("article.measurement")
    if not cards:
        raise ValueError("У main#measurements відсутні картки article.measurement.")

    records = []
    # зберігаємо назву файла й номер картки щоб знайти запис у джерелі
    for card_index, card in enumerate(cards, start=1):
        time = card.select_one("time")
        records.append(
            {
                "source_file": source_file,
                "card_index": card_index,
                "record_id": card.get("data-id", "").strip(),
                "observed_at": time.get("datetime", "").strip() if time else "",
                "group": _field_text(card, ".group"),
                "x": _field_text(card, ".x"),
                "y": _field_text(card, ".y"),
            }
        )
    return records


def _field_text(card: Tag, selector: str) -> str:
    field = card.select_one(selector)
    return field.get_text(" ", strip=True) if field is not None else ""


def read_pages(input_dir: Path) -> list[dict[str, str | int]]:
    """Прочитати обидва файли в порядку, який визначає першу появу запису."""
    records = []
    for filename in ("page_1.html", "page_2.html"):
        path = input_dir / filename
        try:
            html = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise ValueError(f"Файл «{path}» відсутній.") from exc
        except UnicodeDecodeError as exc:
            raise ValueError(f"Файл «{path}» має бути закодований у UTF-8.") from exc
        except OSError as exc:
            raise ValueError(f"Не вдалося прочитати файл «{path}». {exc}") from exc

        try:
            records.extend(parse_page(html, filename))
        except ValueError as exc:
            raise ValueError(f"Помилка структури файла «{path}». {exc}") from exc
    return records
