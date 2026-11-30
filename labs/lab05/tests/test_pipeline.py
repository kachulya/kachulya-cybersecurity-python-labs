import csv
import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from labs.lab05.analysis import build_summary, clean_records, summarize_groups
from labs.lab05.main import main
from labs.lab05.parsing import parse_page, read_pages


def _card(record_id, x, y, *, group="group-1", observed_at="2026-10-19"):
    y_field = f'<span class="y">{y}</span>' if y is not None else ""
    return f"""
        <article class="measurement featured" data-id="{record_id}">
          <h2>Запис <span>1</span></h2>
          <time datetime="{observed_at}">Дата</time>
          <span class="group"> {group} </span>
          <span class="x"> {x} </span>
          {y_field}
        </article>
    """


def _page(*cards):
    return '<main id="measurements">' + "".join(cards) + "</main>"


def _raw_table(*cards):
    return pd.DataFrame(parse_page(_page(*cards), "page_1.html"))


def _run(input_dir, output_dir):
    return main(["--input-dir", str(input_dir), "--output-dir", str(output_dir)])


def _read_csv(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def test_parse_within_container():
    html = _card("outside", "1", "999999") + _page(
        _card("inside", " 0 ", " 12,5 "), _card("missing", "2", None)
    )

    assert parse_page(html, "page_1.html") == [
        {
            "source_file": "page_1.html",
            "card_index": 1,
            "record_id": "inside",
            "observed_at": "2026-10-19",
            "group": "group-1",
            "x": "0",
            "y": "12,5",
        },
        {
            "source_file": "page_1.html",
            "card_index": 2,
            "record_id": "missing",
            "observed_at": "2026-10-19",
            "group": "group-1",
            "x": "2",
            "y": "",
        },
    ]


def test_clean_valid_zero_missing_and_bad_numbers():
    raw = _raw_table(
        _card("comma", "1,5", " 12,5 "),
        _card("zero", "0", "0"),
        _card("missing", "10", "—"),
        _card("bad-y", "3", "помилка"),
        _card("bad-x", "-1", "6"),
        _card("nan", "3", "NaN"),
        _card("inf", "3", "inf"),
        _card("bad-date", "3", "1", observed_at="2026-02-30"),
        _card("bad-format", "3", "1", observed_at="20261019"),
        _card("bad-group", "3", "1", group="group-5"),
    )

    clean, rejected, quality = clean_records(raw)

    assert clean["record_id"].tolist() == ["comma", "zero", "missing"]
    assert clean["observed_at"].tolist() == [date(2026, 10, 19)] * 3
    assert clean["x"].tolist() == [1.5, 0.0, 10.0]
    assert clean["y"].iloc[:2].tolist() == [12.5, 0.0]
    assert pd.isna(clean["y"].iloc[2])
    assert rejected["record_id"].tolist() == [
        "bad-y",
        "bad-x",
        "nan",
        "inf",
        "bad-date",
        "bad-format",
        "bad-group",
    ]
    assert rejected.drop(columns="reason").equals(raw.iloc[3:])
    assert rejected["reason"].str.strip().ne("").all()
    assert quality == {
        "raw_count": 10,
        "rejected_count": 7,
        "duplicate_count": 0,
        "clean_count": 3,
        "missing_y_count": 1,
    }


def test_duplicates_keep_first_valid_card_across_pages(tmp_path):
    (tmp_path / "page_1.html").write_text(
        _page(_card("A", "1", "bad"), _card("A", "2", "5")), encoding="utf-8"
    )
    (tmp_path / "page_2.html").write_text(_page(_card("A", "3", "9")), encoding="utf-8")

    clean, rejected, quality = clean_records(pd.DataFrame(read_pages(tmp_path)))

    assert clean[["source_file", "card_index", "x", "y"]].values.tolist() == [
        ["page_1.html", 2, 2.0, 5.0]
    ]
    assert rejected["card_index"].tolist() == [1]
    assert quality == {
        "raw_count": 3,
        "rejected_count": 1,
        "duplicate_count": 1,
        "clean_count": 1,
        "missing_y_count": 0,
    }


def test_reference_example():
    raw = _raw_table(
        _card("A", "1", "10"), _card("B", "2", None), _card("C", "3", "30")
    )
    clean, _, quality = clean_records(raw)

    assert summarize_groups(clean, threshold=30).to_dict("records") == [
        {
            "group": "group-1",
            "rows": 3,
            "known_y": 2,
            "missing_y": 1,
            "mean_y": 20.0,
            "median_y": 20.0,
            "above_count": 1,
        }
    ]
    summary = build_summary(clean, quality, variant=9, threshold=30)
    assert summary["numpy_summary"] == {"mean_y": 20.0, "std_y": 10.0}
    insufficient = {"pairs": 2, "r": None, "status": "insufficient_data"}
    assert summary["correlation"] == {
        "overall": insufficient,
        "by_group": {"group-1": insufficient},
    }


def test_pearson_uses_matched_pairs():
    raw = _raw_table(
        _card("A", "1", "3"),
        _card("B", "100", None),
        _card("C", "2", "2"),
        _card("D", "3", "1"),
    )
    clean, _, quality = clean_records(raw)
    summary = build_summary(clean, quality, variant=9, threshold=15)

    expected = {"pairs": 3, "r": pytest.approx(-1.0), "status": "ok"}
    assert summary["correlation"]["overall"] == expected
    assert summary["correlation"]["by_group"]["group-1"] == expected


def test_variant_09_end_to_end(tmp_path, capsys):
    source = Path(__file__).resolve().parents[1] / "data" / "variant_09"
    output = tmp_path / "run"

    assert _run(source, output) == 0
    assert {file.name for file in output.iterdir()} == {
        "clean.csv",
        "rejected.csv",
        "group_summary.csv",
        "summary.json",
    }
    summary_path = output / "summary.json"
    original_summary = summary_path.read_text(encoding="utf-8")
    summary = json.loads(original_summary)
    assert summary["variant"] == 9
    assert summary["threshold"] == 15
    assert summary["quality"] == {
        "raw_count": 40,
        "rejected_count": 4,
        "duplicate_count": 2,
        "clean_count": 34,
        "missing_y_count": 2,
    }
    groups = _read_csv(output / "group_summary.csv")
    assert [(row["group"], int(row["rows"])) for row in groups] == [
        ("group-1", 9),
        ("group-2", 9),
        ("group-3", 8),
        ("group-4", 8),
    ]
    assert [int(row["known_y"]) for row in groups] == [8, 8, 8, 8]
    assert [int(row["above_count"]) for row in groups] == [4, 4, 4, 5]
    assert summary["correlation"]["overall"]["pairs"] == 32
    assert summary["correlation"]["by_group"]["group-4"] == {
        "pairs": 8,
        "r": None,
        "status": "constant_input",
    }
    assert {row["record_id"] for row in _read_csv(output / "rejected.csv")} == {
        "",
        "V09-038",
        "V09-039",
        "V09-040",
    }
    assert _read_csv(output / "clean.csv")[0]["observed_at"] == "2026-10-19"

    capsys.readouterr()
    assert _run(source, output) != 0
    captured = capsys.readouterr()
    assert str(output) in captured.err
    assert captured.out == ""
    assert summary_path.read_text(encoding="utf-8") == original_summary


def test_all_y_missing(tmp_path):
    (tmp_path / "page_1.html").write_text(_page(_card("A", "0", "")), encoding="utf-8")
    (tmp_path / "page_2.html").write_text(_page(_card("B", "1", "—")), encoding="utf-8")
    output = tmp_path / "results"

    assert _run(tmp_path, output) == 0

    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert summary["numpy_summary"] == {"mean_y": None, "std_y": None}
    assert summary["correlation"]["overall"] == {
        "pairs": 0,
        "r": None,
        "status": "insufficient_data",
    }
    assert _read_csv(output / "group_summary.csv") == [
        {
            "group": "group-1",
            "rows": "2",
            "known_y": "0",
            "missing_y": "2",
            "mean_y": "",
            "median_y": "",
            "above_count": "0",
        }
    ]
    assert [row["y"] for row in _read_csv(output / "clean.csv")] == ["", ""]
    assert (output / "rejected.csv").read_text(encoding="utf-8") == (
        "source_file,card_index,record_id,observed_at,group,x,y,reason\n"
    )


@pytest.mark.parametrize(
    ("page_2", "message"),
    [
        (None, "відсутній"),
        (b"\xff", "UTF-8"),
        (b"<p>No container</p>", "main#measurements"),
        (b'<main id="measurements"></main>', "article.measurement"),
    ],
)
def test_bad_input_leaves_no_output(tmp_path, capsys, page_2, message):
    (tmp_path / "page_1.html").write_text(
        _page(_card("A", "1", "10")), encoding="utf-8"
    )
    if page_2 is not None:
        (tmp_path / "page_2.html").write_bytes(page_2)
    output = tmp_path / "results"

    assert _run(tmp_path, output) != 0

    assert not output.exists()
    captured = capsys.readouterr()
    assert str(tmp_path / "page_2.html") in captured.err
    assert message in captured.err
    assert captured.out == ""


@pytest.mark.parametrize(
    ("y", "message"), [("bad", "придатних рядків"), ("1e308", "NumPy")]
)
def test_invalid_analysis_leaves_no_output(tmp_path, capsys, y, message):
    for index in (1, 2):
        (tmp_path / f"page_{index}.html").write_text(
            _page(_card(str(index), "1", y)), encoding="utf-8"
        )
    output = tmp_path / "results"

    assert _run(tmp_path, output) != 0

    assert not output.exists()
    captured = capsys.readouterr()
    assert message in captured.err
    assert captured.out == ""
