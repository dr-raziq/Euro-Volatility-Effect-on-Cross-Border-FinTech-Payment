from pathlib import Path
from urllib.request import urlopen
from datetime import datetime, timedelta, timezone
import argparse
import io
import sqlite3
import time
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
URL = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD+GBP+JPY.EUR.SP00.A"
PAIRS = {"USD","GBP","JPY"}

def fetch(start):
    with urlopen(f"{URL}?startPeriod={start}&format=csvdata", timeout=30) as response:
        raw = pd.read_csv(io.BytesIO(response.read()))
    if not raw.CURRENCY_DENOM.eq("EUR").all():
        raise ValueError("Unexpected base currency")
    d = raw[["TIME_PERIOD","CURRENCY","OBS_VALUE"]].copy()
    d.columns = ["date","currency","close"]
    d["date"] = pd.to_datetime(d.date,format="%Y-%m-%d").dt.strftime("%Y-%m-%d")
    d.currency = d.currency.str.upper().str.strip()
    d["close"] = pd.to_numeric(d.close)
    d = d.drop_duplicates()
    if (set(d.currency)!=PAIRS or d.isna().any().any() or d.duplicated(["date","currency"]).any()
            or d.groupby("date").size().ne(3).any() or not (np.isfinite(d.close)&d.close.gt(0)).all()):
        raise ValueError("Invalid reference rate or incomplete publication")
    return d

def run(update=False, full=False):
    with sqlite3.connect(DATA/"ecb.db") as db:
        db.executescript("""CREATE TABLE IF NOT EXISTS rates(
            date TEXT, currency TEXT, close REAL NOT NULL CHECK(close>0), PRIMARY KEY(date,currency));
            CREATE TABLE IF NOT EXISTS refresh_log(utc TEXT PRIMARY KEY, through_date TEXT, rows_received INTEGER);
            CREATE TABLE IF NOT EXISTS stats(month TEXT,currency TEXT,volatility REAL,p95 REAL,
            PRIMARY KEY(month,currency));""")
        db.executescript((ROOT/"report.sql").read_text())
        last = db.execute("SELECT MAX(date) FROM rates").fetchone()[0]
        if update or full:
            start = "2015-01-01" if full or not last else str((pd.Timestamp(last)-pd.Timedelta(days=30)).date())
            try:
                d = fetch(start)
            except OSError:
                time.sleep(3)
                d = fetch("2015-01-01")
            if last and d.date.max()<last:
                raise ValueError("Older API snapshot rejected")
            db.executemany("INSERT INTO rates VALUES(?,?,?) ON CONFLICT(date,currency) DO UPDATE SET close=excluded.close",
                           d.itertuples(index=False,name=None))
            db.execute("INSERT INTO refresh_log VALUES(?,?,?)",(datetime.now(timezone.utc).isoformat(),d.date.max(),len(d)))
        elif not last:
            raise ValueError("Run --update to load the first snapshot")
        daily = pd.read_sql("SELECT * FROM movements ORDER BY currency,date",db,parse_dates=["date"])
        for n in (7,30,90):
            daily[f"vol{n}"] = pd.concat([g.set_index("date").change.rolling(f"{n}D",min_periods=2).std() for _,g in daily.groupby("currency",sort=False)]).to_numpy()
        stats = daily.groupby(["month","currency"]).change.agg(
            volatility="std", p95=lambda s: np.percentile(s.dropna().abs(),95) if s.count() else np.nan)
        db.execute("DELETE FROM stats")
        db.executemany("INSERT INTO stats VALUES(?,?,?,?)",stats.reset_index().itertuples(index=False,name=None))
        m = pd.read_sql("SELECT * FROM monthly ORDER BY month,currency",db)
        print(pd.read_sql("SELECT * FROM exceptions ORDER BY month DESC LIMIT 3",db))
        ends = daily.groupby(["month","currency"]).tail(1)[["month","currency","date","close","vol7","vol30","vol90"]]
        m = m.merge(ends,on=["month","currency"],validate="one_to_one")
        m["return_pct"] = m.groupby("currency").close.pct_change(fill_method=None)
        if m.quotes.sum()!=len(daily) or m.moves.sum()!=daily.change.count() or m.alerts.sum()!=daily.change.abs().ge(.01).sum():
            raise ValueError("Monthly totals failed reconciliation")
        print("Through",daily.date.max().date(),"quotes",len(daily),"moves",int(m.moves.sum()),"alerts",int(m.alerts.sum()))
        print(m.tail(3).to_string(index=False))
    tmp = DATA/"monthly.tmp"
    m.to_csv(tmp,index=False,float_format="%.12g")
    tmp.replace(DATA/"monthly.csv")
    from dashboard import publish
    publish()

if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group()
    for flag in ["update","full","watch"]:
        mode.add_argument("--"+flag,action="store_true")
    args=cli.parse_args()
    if not args.watch:
        run(args.update,args.full)
    else:
        while True:
            try:
                run(True)
            except Exception as exc:
                print("Refresh failed. Retrying in one hour.",exc,flush=True)
                time.sleep(3600)
                continue
            now=datetime.now(timezone.utc)
            target=now.replace(hour=17,minute=0,second=0,microsecond=0)
            if target<=now:
                target+=timedelta(days=1)
            time.sleep((target-now).total_seconds())