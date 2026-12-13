#!/usr/bin/env python3
"""Sample ETL pipeline: messy CSV -> clean, validate, dedupe -> PostgreSQL + data-quality report.
All data is synthetic (seeded)."""
import io, json, subprocess, time
import numpy as np
import pandas as pd

import os
PSQL = ["psql", "-h", os.getenv("PGHOST", "/tmp"), "-p", os.getenv("PGPORT", "5433"), "-U", os.getenv("PGUSER", "postgres"), "-d", os.getenv("PGDATABASE", "etldemo"), "-X", "-q"]
rng = np.random.default_rng(42)
N = 200_000


def generate():
    ids = np.arange(1, N + 1)
    countries = np.array(["Pakistan", "pakistan ", "PAKISTAN", "USA", "usa", "United States", "UK", "U.K.", "Germany", "germany"])
    df = pd.DataFrame({
        "order_id": ids,
        "customer_email": [f"user{i % 40000}@Example.com " if i % 7 == 0 else f"user{i % 40000}@example.com" for i in ids],
        "country": rng.choice(countries, N),
        "order_date": pd.to_datetime("2025-01-01") + pd.to_timedelta(rng.integers(0, 365, N), unit="D"),
        "amount": rng.gamma(2.0, 40.0, N).round(2).astype(object),
        "qty": rng.integers(1, 6, N).astype(object),
    })
    df["order_date"] = df["order_date"].dt.strftime("%Y-%m-%d")
    # inject problems
    bad_date = rng.choice(N, 3000, replace=False)
    df.loc[bad_date[:1500], "order_date"] = "31/02/2025"
    df.loc[bad_date[1500:], "order_date"] = ""
    df.loc[rng.choice(N, 2500, replace=False), "amount"] = "N/A"
    df.loc[rng.choice(N, 1200, replace=False), "amount"] = -5.0
    df.loc[rng.choice(N, 1800, replace=False), "qty"] = None
    dup = df.sample(4000, random_state=1)
    df = pd.concat([df, dup], ignore_index=True)
    return df


COUNTRY_MAP = {"pakistan": "Pakistan", "usa": "United States", "united states": "United States",
               "uk": "United Kingdom", "u.k.": "United Kingdom", "germany": "Germany"}


def transform(raw):
    rep = {"rows_in": len(raw)}
    df = raw.copy()
    before = len(df)
    df = df.drop_duplicates(subset=["order_id"], keep="first")
    rep["duplicates_removed"] = before - len(df)
    df["customer_email"] = df["customer_email"].str.strip().str.lower()
    df["country"] = df["country"].str.strip().str.lower().map(COUNTRY_MAP)
    df["order_date"] = pd.to_datetime(df["order_date"], format="%Y-%m-%d", errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce")
    reasons = pd.Series("", index=df.index)
    reasons[df["order_date"].isna()] += "bad_date;"
    reasons[df["amount"].isna()] += "bad_amount;"
    reasons[df["amount"] < 0] += "negative_amount;"
    reasons[df["qty"].isna()] += "missing_qty;"
    bad = reasons != ""
    rep["rejected_rows"] = int(bad.sum())
    rep["reject_reasons"] = {k: int(reasons.str.contains(k).sum()) for k in
                             ["bad_date", "bad_amount", "negative_amount", "missing_qty"]}
    rejects = df[bad].assign(reason=reasons[bad])
    clean = df[~bad].copy()
    clean["qty"] = clean["qty"].astype(int)
    rep["rows_loaded"] = len(clean)
    return clean, rejects, rep


def load(clean, rejects):
    def run(cmd, stdin=None):
        subprocess.run(PSQL + ["-c", cmd], input=stdin, text=True, check=True)
    run("DROP TABLE IF EXISTS orders_clean, orders_rejects;"
        "CREATE TABLE orders_clean(order_id int PRIMARY KEY, customer_email text NOT NULL, country text NOT NULL,"
        " order_date date NOT NULL, amount numeric(10,2) NOT NULL CHECK (amount>=0), qty int NOT NULL);"
        "CREATE TABLE orders_rejects(order_id int, customer_email text, country text, order_date text, amount text, qty text, reason text);")
    buf = io.StringIO()
    clean[["order_id", "customer_email", "country", "order_date", "amount", "qty"]].to_csv(buf, index=False, header=False)
    run("COPY orders_clean FROM STDIN WITH CSV", buf.getvalue())
    buf = io.StringIO()
    r = rejects[["order_id", "customer_email", "country", "order_date", "amount", "qty", "reason"]].astype(str)
    r.to_csv(buf, index=False, header=False)
    run("COPY orders_rejects FROM STDIN WITH CSV", buf.getvalue())


def verify(rep):
    q = lambda s: subprocess.run(PSQL + ["-At", "-c", s], capture_output=True, text=True, check=True).stdout.strip()
    rep["db_orders_clean"] = int(q("select count(*) from orders_clean"))
    rep["db_orders_rejects"] = int(q("select count(*) from orders_rejects"))
    rep["reconciled"] = (rep["db_orders_clean"] == rep["rows_loaded"] and rep["db_orders_rejects"] == rep["rejected_rows"]
                         and rep["rows_in"] - rep["duplicates_removed"] == rep["rows_loaded"] + rep["rejected_rows"])
    rep["distinct_countries_after"] = q("select string_agg(distinct country, ', ') from orders_clean")


if __name__ == "__main__":
    t = time.time()
    raw = generate()
    clean, rejects, rep = transform(raw)
    load(clean, rejects)
    verify(rep)
    rep["seconds_total"] = round(time.time() - t, 1)
    print(json.dumps(rep, indent=2))
    json.dump(rep, open("etl_report.json", "w"), indent=2)
