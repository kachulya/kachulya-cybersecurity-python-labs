from datetime import date

import numpy as np
import pandas as pd
from scipy.stats import pearsonr

GROUPS = ("group-1", "group-2", "group-3", "group-4")


def _parse_date(value: str) -> date | None:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def clean_records(
    raw: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Відхилити непридатні рядки, усунути дублікати й порахувати показники якості."""
    record_ids = raw["record_id"].str.strip()
    dates = raw["observed_at"].str.strip().map(_parse_date, na_action="ignore")
    groups = raw["group"].str.strip()
    y_text = raw["y"].str.strip().fillna("")
    # порожнє поле й тире означають пропуск швидкості вітру
    missing_y = y_text.isin(("", "—"))
    x = pd.to_numeric(raw["x"].str.strip().str.replace(",", "."), errors="coerce")
    y = pd.to_numeric(y_text.str.replace(",", "."), errors="coerce")
    invalid_x = ~(np.isfinite(x) & x.ge(0))
    invalid_y = ~missing_y & ~(np.isfinite(y) & y.ge(0))

    # для кожного рядка зберігаємо першу причину відхилення
    reasons = pd.Series("", index=raw.index, dtype="string")
    for invalid, message in (
        (record_ids.eq("") | record_ids.isna(), "Порожній ідентифікатор запису."),
        (dates.isna(), "Очікується календарна дата у форматі YYYY-MM-DD."),
        (~groups.isin(GROUPS), "Очікується група від group-1 до group-4."),
        (invalid_x, "Поле x має містити скінченне невід’ємне число."),
        (invalid_y, "Поле y має містити скінченне невід’ємне число або пропуск."),
    ):
        reasons.loc[reasons.eq("") & invalid] = message

    valid = reasons.eq("")
    rejected = raw.loc[~valid].assign(reason=reasons.loc[~valid])
    candidates = raw.loc[valid].assign(
        record_id=record_ids.loc[valid],
        observed_at=dates.loc[valid],
        group=groups.loc[valid],
        x=x.loc[valid].astype("float64"),
        y=y.loc[valid].astype("float64"),
    )
    # для кожного ідентифікатора залишаємо перший придатний запис
    clean = candidates.drop_duplicates(subset="record_id", keep="first")
    quality = {
        "raw_count": len(raw),
        "rejected_count": len(rejected),
        "duplicate_count": len(candidates) - len(clean),
        "clean_count": len(clean),
        "missing_y_count": int(clean["y"].isna().sum()),
    }
    if len(raw) != len(rejected) + quality["duplicate_count"] + len(clean):
        raise ValueError("Порушено баланс кількості рядків після очищення.")
    return clean, rejected, quality


def summarize_groups(clean: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Звести відомі значення y і кількість досягнень порога за групами."""
    # зараховуємо також значення які дорівнюють порогу
    summary = (
        clean.assign(above_threshold=clean["y"].ge(threshold))
        .groupby("group", as_index=False, sort=True)
        .agg(
            rows=("y", "size"),
            known_y=("y", "count"),
            mean_y=("y", "mean"),
            median_y=("y", "median"),
            above_count=("above_threshold", "sum"),
        )
    )
    summary.insert(3, "missing_y", summary["rows"] - summary["known_y"])
    return summary


def summarize_y(clean: pd.DataFrame) -> dict[str, float | None]:
    """Обчислити загальне середнє і стандартне відхилення відомих y."""
    values = clean["y"].dropna().to_numpy(dtype=float)
    if values.size == 0:
        return {"mean_y": None, "std_y": None}
    if not np.isfinite(values).all():
        raise ValueError("Для обчислень NumPy потрібні скінченні значення y.")

    with np.errstate(over="ignore", invalid="ignore"):
        mean = float(np.mean(values))
        std = float(np.std(values, ddof=0))
    if not np.isfinite([mean, std]).all():
        raise ValueError(
            "NumPy повернув нескінченне або невизначене середнє чи відхилення."
        )
    return {"mean_y": mean, "std_y": std}


def pearson_correlation(clean: pd.DataFrame) -> dict[str, int | float | str | None]:
    """Обчислити коефіцієнт Пірсона для повних пар із тих самих рядків."""
    # для кореляції беремо лише рядки з відомими опадами й швидкістю вітру
    pairs = clean[["x", "y"]].dropna()
    count = len(pairs)
    if count < 3:
        return {"pairs": count, "r": None, "status": "insufficient_data"}
    if pairs["x"].nunique() == 1 or pairs["y"].nunique() == 1:
        return {"pairs": count, "r": None, "status": "constant_input"}

    coefficient = float(pearsonr(pairs["x"], pairs["y"]).statistic)
    if not np.isfinite(coefficient):
        raise ValueError(
            "SciPy повернув нескінченний або невизначений коефіцієнт Пірсона."
        )
    return {"pairs": count, "r": coefficient, "status": "ok"}


def build_summary(
    clean: pd.DataFrame, quality: dict[str, int], variant: int, threshold: float
) -> dict:
    """Скласти зведення у форматі summary.json."""
    return {
        "variant": variant,
        "threshold": threshold,
        "quality": quality,
        "numpy_summary": summarize_y(clean),
        "correlation": {
            "overall": pearson_correlation(clean),
            "by_group": {
                group: pearson_correlation(rows)
                for group, rows in clean.groupby("group", sort=True)
            },
        },
    }
