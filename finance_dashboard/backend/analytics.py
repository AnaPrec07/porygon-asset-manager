"""Pure functions that turn aggregated Databricks rows into dashboard data.

Input rows (identical for the Databricks and demo data sources):
  monthly:   {month 'YYYY-MM', type, category, total, txn_count, small_total}
  merchants: {month, description, category, total}
  recurring: {description, category, avg_amount, months_seen}
"""

SAVINGS_CAT = "Ahorro"

# Share of income usually recommended for each expense category (percent).
BENCH = {
    "Vivienda": 35, "Alimentación": 15, "Transporte": 10, "Servicios": 8,
    "Entretenimiento": 5, "Ropa": 4, "Salud": 5, "Deudas": 15,
    "Educación": 5, "Otros": 8,
}
EXPENSE_CATEGORIES = list(BENCH) + [SAVINGS_CAT]
INCOME_CATEGORIES = ["Salario", "Freelance", "Inversiones", "Otros ingresos"]

DEFAULT_GOAL_RATE = 20


def money(x):
    return "${:,.0f}".format(x)


def money2(x):
    return "${:,.2f}".format(x)


def _is_spend(r):
    return r["type"] == "expense" and r["category"] != SAVINGS_CAT


def months_of(monthly):
    return sorted({r["month"] for r in monthly})


def totals(rows):
    income = sum(r["total"] for r in rows if r["type"] == "income")
    spent = sum(r["total"] for r in rows if _is_spend(r))
    saved = sum(r["total"] for r in rows if r["type"] == "expense" and r["category"] == SAVINGS_CAT)
    return income, spent, saved


def by_category(rows):
    out = {}
    for r in rows:
        if _is_spend(r):
            out[r["category"]] = out.get(r["category"], 0) + r["total"]
    return sorted(out.items(), key=lambda kv: kv[1], reverse=True)


def summarize(monthly, merchants, period="all"):
    months = months_of(monthly)
    if period != "all" and period not in months:
        raise ValueError("Unknown period")
    selected = months if period == "all" else [period]
    rows = [r for r in monthly if r["month"] in selected]

    income, spent, saved = totals(rows)
    left = income - spent
    rate = (left / income * 100) if income > 0 else 0

    categories = []
    for cat, total in by_category(rows):
        categories.append({
            "category": cat,
            "total": round(total, 2),
            "share_spent": round(total / spent * 100, 1) if spent else 0,
            "share_income": round(total / income * 100, 1) if income else 0,
            "benchmark": BENCH.get(cat),
        })

    merch = {}
    for m in merchants:
        if m["month"] in selected and m["category"] != SAVINGS_CAT:
            merch[m["description"]] = merch.get(m["description"], 0) + m["total"]
    top = sorted(merch.items(), key=lambda kv: kv[1], reverse=True)[:8]

    trend = []
    for m in months:
        i, s, _ = totals([r for r in monthly if r["month"] == m])
        trend.append({"month": m, "income": round(i, 2), "spent": round(s, 2)})

    return {
        "period": period,
        "months": months,
        "n_months": len(selected),
        "kpis": {
            "income": round(income, 2), "spent": round(spent, 2),
            "saved": round(saved, 2), "left": round(left, 2), "rate": round(rate, 1),
        },
        "categories": categories,
        "merchants": [{"name": n, "total": round(v, 2)} for n, v in top],
        "trend": trend,
    }


def build_insights(monthly, recurring, goal_rate=DEFAULT_GOAL_RATE):
    """Rule-based findings. Each has a monthly saving estimate in `gain`."""
    months = months_of(monthly)
    if not months:
        return []
    n = len(months)
    income_total, spent_total, _ = totals(monthly)
    income_avg = income_total / n
    out = []

    # 1. Categories above their benchmark (monthly average).
    for cat, total in by_category(monthly):
        ref = BENCH.get(cat)
        if ref is None or income_avg <= 0:
            continue
        avg = total / n
        ref_amt = ref / 100 * income_avg
        excess = avg - ref_amt
        if excess > 20:
            out.append({
                "kind": "benchmark", "severity": "high" if excess > 80 else "mid",
                "title": f"{cat} está por encima de la referencia",
                "detail": (f"Gastas en promedio {money2(avg)} al mes ({avg / income_avg * 100:.0f}% de tu ingreso). "
                           f"La referencia para {cat.lower()} es {ref}%, unos {money(ref_amt)}."),
                "gain": excess,
            })

    # 2. Categories that grew in the latest month.
    if n > 1:
        last, prev = months[-1], months[:-1]
        last_cats = dict(by_category([r for r in monthly if r["month"] == last]))
        for cat, v in last_cats.items():
            prev_avg = sum(
                dict(by_category([r for r in monthly if r["month"] == m])).get(cat, 0) for m in prev
            ) / len(prev)
            if prev_avg > 0 and v > prev_avg * 1.2 and v - prev_avg > 25:
                growth = round((v - prev_avg) / prev_avg * 100)
                out.append({
                    "kind": "growth", "severity": "high" if growth > 40 else "mid",
                    "title": f"{cat} subió {growth}% en el último mes",
                    "detail": f"Llegó a {money2(v)} frente a un promedio de {money2(prev_avg)} en los meses anteriores.",
                    "gain": v - prev_avg,
                })

    # 3. Recurring charges / subscriptions detected in Databricks.
    rec_monthly = sum(r["avg_amount"] for r in recurring)
    if rec_monthly > 0:
        names = ", ".join(r["description"].lower() for r in recurring)
        out.append({
            "kind": "subscriptions", "severity": "mid",
            "title": "Suscripciones y pagos recurrentes",
            "detail": (f"Pagas {money2(rec_monthly)} al mes ({money(rec_monthly * 12)} al año) en: {names}. "
                       "Revisa cuáles usas de verdad."),
            "gain": rec_monthly / 3,
        })

    # 4. Small, frequent purchases.
    small_monthly = sum(r.get("small_total", 0) for r in monthly) / n
    if small_monthly > 40:
        out.append({
            "kind": "small", "severity": "mid",
            "title": "Gastos pequeños que suman",
            "detail": (f"Compras menores a $15 suman {money2(small_monthly)} al mes. "
                       f"Si reduces la mitad, recuperas {money(small_monthly / 2)}."),
            "gain": small_monthly / 2,
        })

    # 5. Savings rate vs. goal (a target, not an extra source of savings).
    rate = (income_total - spent_total) / income_total * 100 if income_total > 0 else 0
    if income_total > 0 and rate < goal_rate:
        gap = income_avg * goal_rate / 100 - (income_total - spent_total) / n
        out.append({
            "kind": "goal", "severity": "high",
            "title": f"Tu tasa de ahorro es {rate:.0f}%; tu meta es {goal_rate}%",
            "detail": (f"Para llegar a {goal_rate}% necesitas dejar {money(gap)} más al mes sin gastar. "
                       "Empieza con las categorías marcadas arriba."),
            "gain": gap,
        })

    out.sort(key=lambda i: i["gain"], reverse=True)
    for i in out:
        i["gain"] = round(i["gain"], 2)
    return out


def total_potential(insights):
    """Sum of savings sources. The goal gap is a target, so it is excluded."""
    return round(sum(i["gain"] for i in insights if i["kind"] != "goal"), 2)
