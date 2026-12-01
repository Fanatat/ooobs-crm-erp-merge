"""CRM + 1С: объединение клиентов без дублей (тестовое ooobs.ru)."""
import json, os, re, time, urllib.request, urllib.error

BASE = "https://test.ooobs.ru/api/v3"
TOKEN = os.environ.get("OOOBS_TOKEN", "ooobs-task-2026")
SHARED_MIN = 3  # контакт, связывающий 3+ разных клиентов, — служебный
MIN_AMOUNT = float(os.environ.get("OOOBS_MIN_AMOUNT", "200"))  # обновление ТЗ: клиенты с итоговой суммой < 200 не выводятся


def get(url, tries=6):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"X-Auth-Token": TOKEN, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ValueError):
            if i == tries - 1:
                raise
            time.sleep(0.5 * (i + 1))


def fetch_all(src):
    first = get(f"{BASE}/{src}?page=1")
    items = list(first.get("items", []))
    for p in range(2, int(first.get("total_pages", 1)) + 1):
        items += get(f"{BASE}/{src}?page={p}").get("items", [])
    return items


def norm_phone(p):
    d = re.sub(r"\D", "", str(p or ""))
    if len(d) == 11 and d[0] in "78":
        d = d[1:]
    if len(d) == 10:
        return "+7" + d
    return None


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")


def norm_email(e):
    e = str(e or "").strip().lower()
    return e if EMAIL_RE.match(e) else None


def build():
    crm_raw, erp_raw = fetch_all("crm"), fetch_all("erp")
    # идемпотентность: одна запись источника = один id, повтор на страницах не дублирует
    crm = list({str(x.get("id")): x for x in crm_raw}.values())
    erp = list({str(x.get("code")): x for x in erp_raw}.values())

    recs, dropped = [], 0
    for x in crm:
        if str(x.get("status", "")).lower() == "spam":
            dropped += 1; continue
        phones = {p for p in [norm_phone(x.get("phone"))] if p}
        emails = {e for e in [norm_email(x.get("email"))] if e}
        if not phones and not emails:
            dropped += 1; continue
        recs.append(dict(src="crm", name=x.get("name"), phones=phones, emails=emails,
                         amount=float(x.get("amount") or 0), ts=str(x.get("updated_at") or "")))
    for x in erp:
        c = x.get("contacts") or {}
        phones = {p for p in map(norm_phone, c.get("phones") or []) if p}
        emails = {e for e in map(norm_email, c.get("emails") or []) if e}
        if not phones and not emails:
            dropped += 1; continue
        recs.append(dict(src="erp", name=x.get("full_name"), phones=phones, emails=emails,
                         amount=float(x.get("balance") or 0), ts=str(x.get("changed") or "")))

    def keys(r):
        return {"p:" + p for p in r["phones"]} | {"e:" + e for e in r["emails"]}

    def components(excluded):
        parent = list(range(len(recs)))
        def f(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]; i = parent[i]
            return i
        owner = {}
        for i, r in enumerate(recs):
            for k in keys(r) - excluded:
                if k in owner:
                    parent[f(i)] = f(owner[k])
                else:
                    owner[k] = i
        return [f(i) for i in range(len(recs))]

    # служебные: контакт встречается у записей, которые без него — 3+ разных клиентов
    by_key = {}
    for i, r in enumerate(recs):
        for k in keys(r):
            by_key.setdefault(k, set()).add(i)
    cand = {k for k, s in by_key.items() if len(s) >= SHARED_MIN}
    while True:
        comp = components(cand)
        shared = {k for k in cand if len({comp[i] for i in by_key[k]}) >= SHARED_MIN}
        if shared == cand:
            break
        cand = shared

    comp = components(shared)
    groups = {}
    for i, c in enumerate(comp):
        groups.setdefault(c, []).append(recs[i])

    clients = []
    for g in groups.values():
        newest = max(g, key=lambda r: r["ts"])
        amt = sum(r["amount"] for r in g)
        clients.append({
            "name": newest["name"],
            "phones": sorted({p for r in g for p in r["phones"]} - {k[2:] for k in shared if k[0] == "p"}),
            "emails": sorted({e for r in g for e in r["emails"]} - {k[2:] for k in shared if k[0] == "e"}),
            "amount": int(amt) if amt == int(amt) else round(amt, 2),
            "sources": sorted({r["src"] for r in g}),
        })
    merged = len(recs) - len(groups)  # до правила о «мелочёвке»
    clients = [c for c in clients if c["amount"] >= MIN_AMOUNT]
    clients.sort(key=lambda c: (-c["amount"], c["name"] or ""))
    return {
        "clients": clients,
        "stats": {
            "crm_fetched": len(crm),
            "erp_fetched": len(erp),
            "records_dropped": dropped,
            "duplicates_merged": merged,
            "unique_clients": len(clients),
        },
        "_shared_contacts": sorted(k[2:] for k in shared),
    }


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=1))
