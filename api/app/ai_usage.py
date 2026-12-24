"""App-local OpenAI usage ledger. Integer tenths of a micro-dollar."""
import json
import math
import os
import sqlite3
from contextlib import closing
from contextvars import ContextVar

import httpx

from .tracking import _today_in_configured_timezone

# Standard input, output and cached input rates, USD per million multiplied by ten.
RATES = {"gpt-6.3-astra": (80, 400, 4), "gpt-6.2-sol": (20, 100, 1), "gpt-6-luna": (1, 5, 0.05)}
UNITS = 10_000_000
# Standard web search cost per call plus a conservative allowance for search content.
SEARCH_FEE = UNITS // 100
SEARCH_TOKENS = 128_000
current = ContextVar("ai_settings", default=None)
job = ContextVar("usage_job", default=None)


class BudgetError(ValueError):
    pass


def month():
    return _today_in_configured_timezone().isoformat()[:7]


def connect(store):
    store.path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(store.path.with_name("ai-usage.sqlite"))
    db.execute("CREATE TABLE IF NOT EXISTS budget(id INTEGER PRIMARY KEY, cents INTEGER)")
    db.execute("INSERT OR IGNORE INTO budget VALUES(1,500)")
    db.execute("""CREATE TABLE IF NOT EXISTS calls(
        month TEXT, task TEXT, model TEXT, job INTEGER, cost INTEGER,
        input INTEGER DEFAULT 0, output INTEGER DEFAULT 0, held INTEGER DEFAULT 1)""")
    db.commit()
    return db


def set_limit(store, cents):
    with closing(connect(store)) as db, db:
        db.execute("UPDATE budget SET cents=? WHERE id=1", (cents,))


def summary(store):
    period = month()
    with closing(connect(store)) as db:
        limit = db.execute("SELECT cents FROM budget WHERE id=1").fetchone()[0]
        rows = db.execute("""SELECT task,model,job,sum(input),sum(output),sum(cost),sum(held),count(*)
            FROM calls WHERE month=? GROUP BY task,model,job ORDER BY max(rowid) DESC""", (period,))
        items = [dict(task=t, model=m, job=j, input=i, output=o, cost=c/UNITS, held=h, calls=n)
                 for t,m,j,i,o,c,h,n in rows]
    return dict(month=period, cents=limit, rows=items, rates={k:[a/10,b/10] for k,(a,b,_) in RATES.items()})


def reservation(payload):
    a, b, _ = RATES[payload["model"]]
    size = len(json.dumps(payload).encode()) + 1024
    if size > 250000:
        raise BudgetError("Request too large for short-context pricing.")
    searches = payload.get("max_tool_calls",0) if any(t["type"]=="web_search" for t in payload.get("tools",[])) else 0
    return size*a + payload["max_output_tokens"]*b + searches*(SEARCH_FEE + SEARCH_TOKENS*a)


def post(task, url, **kwargs):
    store = current.get()
    if store is None:
        raise BudgetError("Usage tracking unavailable.")
    payload = kwargs["json"]
    model = payload["model"]
    if model not in RATES:
        raise BudgetError("Select a model with known pricing.")
    a, b, cached_rate = RATES[model]
    payload.setdefault("max_output_tokens", 512)
    payload["service_tier"] = "default"
    # Reserve conservatively for UTF-8 input, schema framing and all output.
    reserve = reservation(payload)
    period = month()
    with closing(connect(store)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        limit = db.execute("SELECT cents FROM budget WHERE id=1").fetchone()[0]
        spent = db.execute("SELECT coalesce(sum(cost),0) FROM calls WHERE month=?", (period,)).fetchone()[0]
        if spent + reserve > limit * 100000:
            raise BudgetError("Insufficient monthly budget for this request. Check AI settings.")
        row = db.execute("INSERT INTO calls(month,task,model,job,cost) VALUES(?,?,?,?,?)",
                         (period,task,model,job.get(),reserve)).lastrowid
    # Keep the hold on ambiguous transport failures or missing usage.
    response = httpx.post(url, **kwargs)
    if response.status_code in (400,401,403,404,429):
        tokens_in = tokens_out = cost = 0
    else:
        try:
            data = response.json()
            usage = data["usage"]
            tokens_in, tokens_out = usage["input_tokens"], usage["output_tokens"]
            cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
            if any(type(x) is not int or x < 0 for x in (tokens_in,tokens_out,cached)) or cached > tokens_in:
                return response
            cost = math.ceil((tokens_in-cached)*a + cached*cached_rate + tokens_out*b)
            if task == "research":
                cost += SEARCH_FEE * sum(item.get("type") == "web_search_call" for item in data["output"])
        except (KeyError, TypeError, ValueError, AttributeError):
            return response
    with closing(connect(store)) as db, db:
        db.execute("UPDATE calls SET input=?,output=?,cost=?,held=0 WHERE rowid=?",
                   (tokens_in,tokens_out,cost,row))
    return response


def credentials(task):
    store = current.get()
    if store:
        return store.for_task(task)
    model = os.getenv("AIJA_V2_DETAILS_MODEL") if task == "field" else None
    return os.getenv("OPENAI_API_KEY", ""), model or os.getenv("AIJA_V2_CHECKLIST_MODEL")
