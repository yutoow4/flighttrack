"""Relève les prix des trajets de routes.json et met à jour site/data.js."""
import json, os, sys, time, urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "site" / "data.js"
PREFIX = "window.RADAR = "


def load():
    if not DATA.exists():
        return {"routes": []}
    return json.loads(DATA.read_text(encoding="utf-8")[len(PREFIX):].rstrip().rstrip(";"))


def key(r):
    return f'{r["from"]}-{r["to"]}-{r["depart"]}-{r.get("retour") or ""}'


def search(r):
    from fast_flights import FlightQuery, create_query, get_flights
    legs = [FlightQuery(date=r["depart"], from_airport=r["from"], to_airport=r["to"])]
    if r.get("retour"):
        legs.append(FlightQuery(date=r["retour"], from_airport=r["to"], to_airport=r["from"]))
    q = create_query(flights=legs, trip="round-trip" if r.get("retour") else "one-way",
                     language="fr", currency="EUR")
    found = [f for f in get_flights(q) if f.price and f.price > 0]
    if not found:
        raise RuntimeError("aucun vol trouvé")
    best = min(found, key=lambda f: f.price)
    return {"prix": best.price, "compagnies": best.airlines,
            "escales": len(best.flights) - 1, "lien": q.url()}


def retry(finder, r, tries=3, pause=3):
    """Google renvoie parfois une erreur passagère : on réessaie."""
    for attempt in range(1, tries + 1):
        try:
            return finder(r)
        except Exception:
            if attempt == tries:
                raise
            time.sleep(pause * attempt)


def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20).close()
        return True
    except OSError as e:  # ne jamais afficher l'URL : elle contient le token
        print(f"::warning::alerte non envoyée : {e}")
        return False


def notify(title, message, link):
    """Envoie sur Telegram et/ou ntfy, selon les secrets présents."""
    sent = []
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        sent.append(post(f"https://api.telegram.org/bot{token.strip()}/sendMessage",
                         {"chat_id": chat.strip(), "text": f"{title}\n{message}\n{link}"}))
    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        sent.append(post("https://ntfy.sh", {"topic": topic, "title": title, "message": message, "click": link}))
    return any(sent)


def update(routes, old, finder=search, sender=notify, now=None, pause=3):
    now = now or datetime.now(timezone.utc).isoformat(timespec="minutes")
    previous = {r["id"]: r for r in old.get("routes", [])}
    out, failures = [], 0
    for r in routes:
        rid = key(r)
        entry = {**r, "id": rid, "historique": [], "alerte": None, "erreur": None, "vol": None}
        if rid in previous:
            for field in ("historique", "alerte", "vol"):
                entry[field] = previous[rid].get(field) or entry[field]
        out.append(entry)
        if date.fromisoformat(r["depart"]) < date.today():
            entry["erreur"] = "Date de départ passée"
            continue
        try:
            vol = retry(finder, r, pause=pause)
        except Exception as e:  # le scraper peut casser de mille façons
            failures += 1
            entry["erreur"] = "Dernier relevé impossible"
            print(f"::warning::{rid} : {type(e).__name__} {e}")
            continue
        finally:
            time.sleep(pause)
        price = vol["prix"]
        low = min((p for _, p in entry["historique"]), default=None)
        entry["vol"] = vol
        entry["historique"] = (entry["historique"] + [[now, price]])[-240:]
        target = r.get("objectif")
        hit = target is not None and price <= target
        record = low is not None and price <= low * 0.95
        if (hit or record) and (entry["alerte"] is None or price < entry["alerte"]):
            title = f'{r["fromName"]} - {r["toName"]} : {price} €'
            why = f"Sous ton objectif de {target} €" if hit else f"Nouveau plus bas (avant : {low} €)"
            if sender(title, f'{why}. Départ le {r["depart"]}.', vol["lien"]):
                entry["alerte"] = price
        elif target is not None and price > target and not record:
            entry["alerte"] = None
    return {"maj": now, "depot": os.environ.get("GITHUB_REPOSITORY"), "routes": out}, failures


if __name__ == "__main__":
    routes = json.loads((ROOT / "routes.json").read_text(encoding="utf-8"))
    if os.environ.get("RADAR_TEST") == "true":
        ok = notify("Radar vols est connecté", "Les baisses de prix arriveront ici.",
                    "https://github.com/" + os.environ.get("GITHUB_REPOSITORY", ""))
        print("Message de test envoyé" if ok else "::warning::Aucun message de test envoyé")
    data, failures = update(routes, load())
    DATA.write_text(PREFIX + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    if routes and failures == len(routes):
        sys.exit("Aucun prix relevé : voir les avertissements ci-dessus.")
