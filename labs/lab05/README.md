# Лабораторна робота №5. Парсинг та аналіз погодних спостережень

Для варіанта 09 одиницею спостереження є добове спостереження станції. Показник `x` містить кількість опадів у міліметрах, а `y` — швидкість вітру в метрах за секунду. До відбору входять спостереження зі швидкістю вітру від 15 м/с включно (`y >= 15`). Дані синтетичні.

[Репозиторій на GitHub](https://github.com/kachulya/kachulya-cybersecurity-python-labs)

## Встановлення й запуск

Потрібен Python 3.12 або новіший. Якщо `.venv` ще немає, створіть його командою `python -m venv .venv` із кореня репозиторію. У PowerShell виконайте такі команди з кореня репозиторію.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m labs.lab05.main --input-dir labs/lab05/data/variant_09 --output-dir labs/lab05/results/run_02
```

Для кожного запуску вкажіть новий або порожній каталог результатів. Перевірені версії залежностей наведено в [requirements.txt](../../requirements.txt). Для цієї роботи використано Beautiful Soup 4.15.0, NumPy 2.5.5, pandas 3.1.1, SciPy 1.18.1, pytest 9.2.0 і Ruff 0.16.8.

## Структура роботи

```text
labs/lab05/
├── __init__.py
├── main.py
├── parsing.py
├── analysis.py
├── data/variant_09/
│   ├── page_1.html
│   └── page_2.html
├── results/run_01/
│   ├── clean.csv
│   ├── rejected.csv
│   ├── group_summary.csv
│   └── summary.json
├── tests/
│   ├── __init__.py
│   └── test_pipeline.py
└── README.md
```

`main.py` приймає шляхи й запускає обробку. `parsing.py` витягує первинні поля з HTML. `analysis.py` перевіряє рядки, видаляє дублікати та обчислює статистику. Номер варіанта береться з `shared/student.py`.

## Парсинг і контроль якості

Фрагмент першої картки з [page_1.html](data/variant_09/page_1.html).

```html
<article class="measurement featured" data-id="V09-001">
  <h2>Спостереження <span>1</span></h2>
  <time datetime="2026-10-19">Дата: 2026-10-19</time>
  <span class="group"> group-1 </span>
  <span class="x"> 0 </span>
  <span class="y"> 26,25 </span>
</article>
```

Beautiful Soup шукає контейнер `main#measurements`, а в ньому — картки `article.measurement`. Селектори `time`, `.group`, `.x` і `.y` застосовуються всередині кожної картки, тому службове число `999999` поза контейнером пропускається. Ідентифікатор береться з `data-id`, дата — з `datetime`, а числові поля перетворюються під час очищення.

З 40 початкових карток відхилено 4, вилучено 2 дублікати й збережено 34 рядки. Два збережені рядки містять пропуск `y`, тому кореляцію обчислено за 32 повними парами. Наприклад, картку `V09-038` на позиції 18 у `page_2.html` відхилено через неможливу дату `2026-02-30`.

## Вихідні файли

- [clean.csv](results/run_01/clean.csv) містить придатні унікальні записи. Пропущений `y` записано порожньою коміркою.
- [rejected.csv](results/run_01/rejected.csv) містить первинні поля відхилених карток і причини відхилення.
- [group_summary.csv](results/run_01/group_summary.csv) містить групові кількості, середні, медіани та кількість спостережень, що досягли порога.
- [summary.json](results/run_01/summary.json) містить показники якості, статистику NumPy та кореляцію Пірсона.

### `group_summary.csv`

```csv
group,rows,known_y,missing_y,mean_y,median_y,above_count
group-1,9,8,1,15.75,15.75,4
group-2,9,8,1,15.0,15.0,4
group-3,8,8,0,14.25,14.25,4
group-4,8,8,0,13.875,15.0,5
```

### `summary.json`

```json
{
  "variant": 9,
  "threshold": 15,
  "quality": {
    "raw_count": 40,
    "rejected_count": 4,
    "duplicate_count": 2,
    "clean_count": 34,
    "missing_y_count": 2
  },
  "numpy_summary": {
    "mean_y": 14.71875,
    "std_y": 6.908936129209764
  },
  "correlation": {
    "overall": {
      "pairs": 32,
      "r": -0.787755438298385,
      "status": "ok"
    },
    "by_group": {
      "group-1": {
        "pairs": 8,
        "r": -0.9985533518778922,
        "status": "ok"
      },
      "group-2": {
        "pairs": 8,
        "r": -1.0,
        "status": "ok"
      },
      "group-3": {
        "pairs": 8,
        "r": -1.0,
        "status": "ok"
      },
      "group-4": {
        "pairs": 8,
        "r": null,
        "status": "constant_input"
      }
    }
  }
}
```

## Перевірки

```powershell
.\.venv\Scripts\python.exe -m pytest labs/lab05/tests -q
.\.venv\Scripts\ruff.exe check labs/lab05
.\.venv\Scripts\ruff.exe format --check labs/lab05
```

Усі 13 тестів лабораторної пройшли. Ruff підтвердив відповідність коду правилам і формату.

## Висновок

У `group-4` зафіксовано найбільше добових спостережень зі швидкістю вітру від 15 м/с включно — 5 із 8. У кожній іншій групі порога досягли 4 спостереження.

На 32 повних парах загальний коефіцієнт Пірсона становить приблизно `−0,788`. У цих даних дні з більшою кількістю опадів зазвичай мають нижчу швидкість вітру. У `group-2` спадний лінійний зв’язок виражений сильніше (`r = −1` за 8 парами). У `group-4` кількість опадів в усіх восьми спостереженнях становить 100 мм, тому кореляція невизначена (`constant_input`). Такий аналіз описує зв’язок у синтетичних спостереженнях. Для висновку про причинність потрібні інші дані й методи.
