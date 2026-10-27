"""Seeded fictional transactions, used when DATA_SOURCE=demo (local dev, tests).

Also provides the same aggregations that the Databricks gold views compute,
so both data sources return identical row shapes.
"""
import random
import uuid
from collections import defaultdict

SAVINGS_CAT = "Ahorro"
MONTHS = ["2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09"]


def generate(seed=20260401):
    rnd = random.Random(seed)
    data = []

    def add(date, type_, category, description, amount):
        data.append({"id": str(uuid.UUID(int=rnd.getrandbits(128))), "date": date, "type": type_,
                     "category": category, "description": description, "amount": round(amount, 2)})

    def amt(a, b):
        return round(rnd.uniform(a, b), 2)

    for i, m in enumerate(MONTHS):
        def d(day):
            return f"{m}-{day:02d}"

        def rday():
            return d(rnd.randint(1, 28))

        add(d(15), "income", "Salario", "Salario quincena", 1425)
        add(d(28), "income", "Salario", "Salario quincena", 1425)
        if i in (1, 4):
            add(d(20), "income", "Freelance", "Proyecto de diseño", amt(350, 550))

        add(d(1), "expense", "Vivienda", "Alquiler", 900)
        add(d(5), "expense", "Servicios", "Internet", 45)
        add(d(8), "expense", "Servicios", "Plan celular", 25)
        add(d(10), "expense", "Servicios", "Electricidad", amt(55, 85))
        add(d(12), "expense", "Servicios", "Agua", 22)
        add(d(22), "expense", "Deudas", "Pago tarjeta de crédito", 180)
        add(d(2), "expense", SAVINGS_CAT, "Transferencia a ahorros", 250)

        add(d(3), "expense", "Entretenimiento", "Streaming de video", 14)
        add(d(4), "expense", "Entretenimiento", "Música en línea", 11)
        add(d(1), "expense", "Salud", "Gimnasio Fit", 40)
        add(d(6), "expense", "Servicios", "Almacenamiento en la nube", 3)

        for day in (4, 11, 18, 25):
            add(d(day), "expense", "Alimentación", "Supermercado Central", amt(65, 115) * (1 + 0.04 * i))
        for _ in range(5 + (3 if i >= 3 else 0)):
            add(rday(), "expense", "Alimentación",
                rnd.choice(["Restaurante La Plaza", "Café Central", "Pizzería Roma", "Sushi Bar Ocean"]), amt(14, 40))
        for _ in range(3 + i):
            add(rday(), "expense", "Alimentación", "Pedido a domicilio", amt(12, 28))

        for _ in range(4):
            add(rday(), "expense", "Transporte", "Gasolinera Estrella", amt(35, 50))
        for _ in range(4 + (i % 2) * 3):
            add(rday(), "expense", "Transporte", "Viaje compartido", amt(6, 14))

        for _ in range(2):
            add(rday(), "expense", "Entretenimiento", "Cine", amt(9, 16))
        for _ in range(2 + (i >= 2) + (i >= 4)):
            add(rday(), "expense", "Entretenimiento", "Salidas con amigos", amt(25, 70))

        for _ in range(rnd.randint(0, 2)):
            add(rday(), "expense", "Ropa", "Tienda de ropa", amt(25, 120))
        add(rday(), "expense", "Salud", "Farmacia", amt(8, 45))
        if i == 2:
            add(d(14), "expense", "Salud", "Consulta médica", 60)
        if i == 3:
            add(d(12), "expense", "Educación", "Curso en línea", 49)
        if i in (1, 4):
            add(d(18), "expense", "Otros", "Regalo de cumpleaños", amt(60, 90))
        for _ in range(rnd.randint(1, 3)):
            add(rday(), "expense", "Otros", "Compras varias", amt(8, 35))

    data.sort(key=lambda t: t["date"])
    return data


# --- Same logic as databricks/02_gold_views.sql -------------------------------

def monthly_rows(txs):
    acc = defaultdict(lambda: [0.0, 0, 0.0])
    for t in txs:
        a = acc[(t["date"][:7], t["type"], t["category"])]
        a[0] += t["amount"]
        a[1] += 1
        if t["type"] == "expense" and t["amount"] < 15 and t["category"] not in ("Transporte", SAVINGS_CAT):
            a[2] += t["amount"]
    return [{"month": k[0], "type": k[1], "category": k[2], "total": round(v[0], 2),
             "txn_count": v[1], "small_total": round(v[2], 2)} for k, v in sorted(acc.items())]


def merchant_rows(txs):
    acc = defaultdict(float)
    for t in txs:
        if t["type"] == "expense":
            acc[(t["date"][:7], t["description"], t["category"])] += t["amount"]
    return [{"month": k[0], "description": k[1], "category": k[2], "total": round(v, 2)}
            for k, v in sorted(acc.items())]


RECURRING_EXCLUDED = ("Vivienda", "Servicios", "Deudas", SAVINGS_CAT)


def recurring_rows(txs):
    groups = defaultdict(list)
    for t in txs:
        if t["type"] == "expense" and t["category"] not in RECURRING_EXCLUDED:
            groups[(t["description"], t["category"])].append(t)
    out = []
    for (desc, cat), items in groups.items():
        months = {t["date"][:7] for t in items}
        vals = [t["amount"] for t in items]
        mean = sum(vals) / len(vals)
        std = (sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5
        if len(months) >= 3 and len(items) == len(months) and std <= 0.1 * mean:
            out.append({"description": desc, "category": cat, "avg_amount": round(mean, 2),
                        "months_seen": len(months)})
    return sorted(out, key=lambda r: r["description"])
