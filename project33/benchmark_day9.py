
import sqlite3
import time
import statistics
import csv
from pathlib import Path

DB = Path("data/shop_large.db")

queries = {
    "Общий период": """
        SELECT category, SUM(price * quantity) AS revenue
        FROM sales_large
        WHERE status = 'paid'
          AND date >= '2025-07-01'
        GROUP BY category
        ORDER BY revenue DESC
    """,

    "7 дней": """
        SELECT category, SUM(price * quantity) AS revenue
        FROM sales_large
        WHERE status = 'paid'
          AND date >= '2025-10-01'
          AND date < '2025-10-08'
        GROUP BY category
        ORDER BY revenue DESC
    """
}

results = []
plans = []
saved_results = {}

def measure(con, query):
    times = []
    answer = None

    for i in range(5):
        start = time.perf_counter()
        answer = con.execute(query).fetchall()
        elapsed = (time.perf_counter() - start) * 1000

        times.append(elapsed)
        print(f"  Запуск {i + 1}: {elapsed:.2f} мс", flush=True)

    return times, answer


with sqlite3.connect(DB, timeout=60) as con:

    # Удаляем старый индекс для честного сравнения
    con.execute("DROP INDEX IF EXISTS idx_sales_status_date")
    con.commit()

    print("=== ДО ИНДЕКСА ===", flush=True)

    for name, query in queries.items():
        print("\nЗапрос:", name, flush=True)

        times, answer = measure(con, query)
        saved_results[name] = answer

        median = statistics.median(times)

        print("Медиана:", round(median, 2), "мс")

        results.append({
            "query": name,
            "phase": "before",
            "run": "median",
            "time_ms": median
        })

        for i, value in enumerate(times, 1):
            results.append({
                "query": name,
                "phase": "before",
                "run": i,
                "time_ms": value
            })

        plan = con.execute(
            "EXPLAIN QUERY PLAN " + query
        ).fetchall()

        plans.append((name, "ДО ИНДЕКСА", plan))

    # Создаём индекс
    print("\n=== СОЗДАЁМ ИНДЕКС ===", flush=True)

    con.execute("""
        CREATE INDEX idx_sales_status_date
        ON sales_large(status, date)
    """)

    con.execute("ANALYZE")
    con.commit()

    print("Индекс создан!", flush=True)

    print("\n=== ПОСЛЕ ИНДЕКСА ===", flush=True)

    for name, query in queries.items():
        print("\nЗапрос:", name, flush=True)

        times, answer = measure(con, query)

        # Проверяем совпадение результатов
        assert answer == saved_results[name]

        print("Результаты совпадают!")

        median = statistics.median(times)

        print("Медиана:", round(median, 2), "мс")

        results.append({
            "query": name,
            "phase": "after",
            "run": "median",
            "time_ms": median
        })

        for i, value in enumerate(times, 1):
            results.append({
                "query": name,
                "phase": "after",
                "run": i,
                "time_ms": value
            })

        plan = con.execute(
            "EXPLAIN QUERY PLAN " + query
        ).fetchall()

        plans.append((name, "ПОСЛЕ ИНДЕКСА", plan))

# Сохраняем измерения
with open(
    "benchmark_results.csv",
    "w",
    newline="",
    encoding="utf-8-sig"
) as file:

    writer = csv.DictWriter(
        file,
        fieldnames=["query", "phase", "run", "time_ms"]
    )

    writer.writeheader()
    writer.writerows(results)

# Сохраняем планы запросов
with open(
    "query_plans.txt",
    "w",
    encoding="utf-8"
) as file:

    for name, phase, plan in plans:
        file.write(f"\n{name} — {phase}\n")

        for row in plan:
            file.write(str(row) + "\n")

# Размер базы
size = DB.stat().st_size / (1024 * 1024)

print("\nРазмер базы:", round(size, 2), "МБ")

# Итоговое сравнение
print("\n=== ИТОГ ===")

for name in queries:
    before = [
        r["time_ms"] for r in results
        if r["query"] == name
        and r["phase"] == "before"
        and r["run"] != "median"
    ]

    after = [
        r["time_ms"] for r in results
        if r["query"] == name
        and r["phase"] == "after"
        and r["run"] != "median"
    ]

    b = statistics.median(before)
    a = statistics.median(after)

    print(name)
    print("До:", round(b, 2), "мс")
    print("После:", round(a, 2), "мс")

    if a > 0:
        print("Ускорение:", round(b / a, 2), "раз")

print("\nВсе результаты сохранены!")
