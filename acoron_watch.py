#!/usr/bin/env python3
"""
Acoron-Wächter: prüft regelmäßig, ob der "Ford Tourneo Courier" bei
booking.acoron.es für deinen Zeitraum wieder buchbar ist, und meldet sich.

EINRICHTUNG (einmalig, am Mac/PC):
    pip install playwright requests
    python -m playwright install chromium

1) Mitschnitt einrichten:
    python acoron_watch.py setup
   -> Ein Browserfenster geht auf. Gib dort wie gewohnt ein:
      Flughafen / 27.03.2027 12:00 / 10.04.2027 15:00 / > 30 Jahre
      und klicke "SHOW AVAILABILITY". Sobald die Autoliste erscheint,
      speichert das Programm die Abfrage und schließt das Fenster.

2) Überwachen:
    python acoron_watch.py watch                 # alle 10 Min.
    python acoron_watch.py watch --interval 5    # alle 5 Min.
    python acoron_watch.py watch --ntfy mein-geheimes-thema-123
   -> Mit --ntfy bekommst du Push-Nachrichten aufs iPad/iPhone über die
      kostenlose App "ntfy" (dort dasselbe Thema abonnieren).

3) Einmal testen:
    python acoron_watch.py check

GITHUB ACTIONS (PC muss nicht laufen): siehe ANLEITUNG.md
"""
import argparse, base64, html, json, os, platform, random, re, subprocess, sys, tempfile, time
from datetime import datetime
from pathlib import Path

CAR = "TOURNEO"
START_URL = "https://booking.acoron.es/"
STATE_DIR = Path(__file__).with_name("acoron_state")
REQ_FILE = STATE_DIR / "request.json"
COOKIES_FILE = STATE_DIR / "storage.json"

UNAVAILABLE = re.compile(r"not\s+available|no\s+disponible|nicht\s+verf[üu]gbar|"
                         r"agotado|sold\s*out|non\s+disponible", re.I)
BOOKABLE = re.compile(r"pay\s+at\s+office|pagar\s+en\s+oficina|pay\s+now|pagar\s+ahora|"
                      r"in\s+der\s+filiale\s+bezahlen|jetzt\s+bezahlen|payer\s+en\s+agence", re.I)
STATUS_MARK = re.compile(UNAVAILABLE.pattern + "|" + BOOKABLE.pattern, re.I)
SIMILAR = re.compile(r"or\s+similar|o\s+similar|oder\s+[äa]hnlich|ou\s+similaire", re.I)


def log(msg):
    print(f"[{datetime.now():%d.%m. %H:%M:%S}] {msg}", flush=True)


# ---------------------------------------------------------------- Auswertung
def to_text(body: str) -> str:
    body = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", body)
    body = re.sub(r"(?s)<[^>]+>", " ", body)
    body = html.unescape(body)
    body = body.replace("\\u00a0", " ").replace("\\n", " ")
    return re.sub(r"\s+", " ", body)


def car_block(body: str):
    """Text vom Fahrzeugnamen bis einschließlich seines Buchungsknopfs
    ("Pagar en oficina" bzw. "No disponible") – jede Karte endet mit diesem Knopf."""
    text = to_text(body)
    i = text.upper().find(CAR)
    if i < 0:
        return None
    rest = text[i:i + 3000]
    m = STATUS_MARK.search(rest)
    return rest[:m.end()] if m else rest[:1500]


def status_of(body: str):
    block = car_block(body)
    if block is None:
        return "missing", ""
    if UNAVAILABLE.search(block):
        return "unavailable", block
    if BOOKABLE.search(block):
        return "available", block
    return "unknown", block


# ---------------------------------------------------------- Benachrichtigung
def notify(title, message, ntfy_topic=None, url=START_URL):
    log(f"*** {title}: {message}")
    print("\a", end="", flush=True)
    if ntfy_topic:
        try:
            import requests
            requests.post(f"https://ntfy.sh/{ntfy_topic}", data=message.encode("utf-8"),
                          headers={"Title": title.encode("utf-8"), "Priority": "high",
                                   "Tags": "car", "Click": url}, timeout=15)
        except Exception as e:
            log(f"ntfy fehlgeschlagen: {e}")
    try:
        system = platform.system()
        if system == "Darwin":
            subprocess.run(["osascript", "-e",
                            f'display notification {json.dumps(message)} with title '
                            f'{json.dumps(title)} sound name "Glass"'], check=False)
        elif system == "Linux":
            subprocess.run(["notify-send", "-u", "critical", title, message], check=False)
        elif system == "Windows":
            ps = ("[reflection.assembly]::loadwithpartialname('System.Windows.Forms')|Out-Null;"
                  "$n=New-Object System.Windows.Forms.NotifyIcon;"
                  "$n.Icon=[System.Drawing.SystemIcons]::Information;$n.Visible=$true;"
                  f"$n.ShowBalloonTip(15000,'{title}','{message}',"
                  "[System.Windows.Forms.ToolTipIcon]::Info);Start-Sleep 16")
            subprocess.Popen(["powershell", "-NoProfile", "-Command", ps])
    except Exception:
        pass


# --------------------------------------------------------------------- Setup
def setup():
    from playwright.sync_api import sync_playwright
    STATE_DIR.mkdir(exist_ok=True)
    captured = {}

    def on_response(resp):
        if captured:
            return
        req = resp.request
        if req.resource_type not in ("document", "xhr", "fetch"):
            return
        try:
            body = resp.text()
        except Exception:
            return
        if CAR in body.upper():
            captured.update(url=req.url, method=req.method, post_data=req.post_data,
                            headers={k: v for k, v in req.headers.items()
                                     if not k.startswith(":") and k.lower() not in
                                     ("content-length", "cookie", "host")})
            log(f"Abfrage gefunden: {req.method} {req.url}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(locale="de-DE")
        page = ctx.new_page()
        page.on("response", on_response)
        page.goto(START_URL)
        print("\n>>> Im Browserfenster Ort, Daten, Uhrzeiten und Alter eingeben und\n"
              ">>> 'SHOW AVAILABILITY' klicken. Ich warte (max. 10 Minuten) ...\n")
        deadline = time.time() + 600
        while not captured and time.time() < deadline:
            page.wait_for_timeout(1000)
        if not captured:
            sys.exit("Keine Autoliste mit dem Ford Tourneo erkannt – bitte erneut versuchen.")
        page.wait_for_timeout(2500)
        captured["page_url"] = page.url
        st, block = status_of(page.content())
        ctx.storage_state(path=str(COOKIES_FILE))
        REQ_FILE.write_text(json.dumps(captured, indent=2))
        browser.close()
    secret = base64.b64encode(json.dumps({
        "request": captured, "storage": json.loads(COOKIES_FILE.read_text())}).encode()).decode()
    (STATE_DIR / "github_secret.txt").write_text(secret)
    log(f"Gespeichert. Aktueller Status des Ford Tourneo: {st}")
    log(f"Für GitHub: Inhalt von {STATE_DIR / 'github_secret.txt'} als Secret ACORON_STATE eintragen.")
    log(f"Ausschnitt: {block[:200]}")


# ------------------------------------------------------------------- Abfrage
def load_state():
    """Mitschnitt laden: aus GitHub-Secret ACORON_STATE oder aus dem lokalen Ordner."""
    env = os.environ.get("ACORON_STATE", "").strip()
    if env:
        data = json.loads(base64.b64decode(env))
        f = Path(tempfile.gettempdir()) / "acoron_storage.json"
        f.write_text(json.dumps(data["storage"]))
        return data["request"], str(f)
    if not REQ_FILE.exists():
        sys.exit("Bitte zuerst 'python acoron_watch.py setup' ausführen.")
    return json.loads(REQ_FILE.read_text()), str(COOKIES_FILE)


def fetch_body():
    """Erst die mitgeschnittene Abfrage direkt wiederholen, sonst headless Browser."""
    from playwright.sync_api import sync_playwright
    req, cookies = load_state()
    with sync_playwright() as p:
        api = p.request.new_context(storage_state=cookies,
                                    extra_http_headers=req["headers"])
        try:
            r = api.fetch(req["url"], method=req["method"], data=req.get("post_data"),
                          timeout=45000)
            body = r.text()
            if CAR in body.upper():
                return body
        except Exception as e:
            log(f"Direkte Abfrage fehlgeschlagen: {e}")
        finally:
            api.dispose()

        # Fallback: Ergebnisseite im unsichtbaren Browser laden
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(storage_state=cookies, locale="de-DE")
            page = ctx.new_page()
            page.goto(req.get("page_url") or req["url"], timeout=60000)
            try:
                page.wait_for_selector(f"text=/{CAR}/i", timeout=30000)
            except Exception:
                pass
            return page.content()
        finally:
            browser.close()


def check_once():
    body = fetch_body()
    st, block = status_of(body)
    log(f"Ausschnitt: {block[:300]}")
    return st, block


def watch(interval_min, ntfy):
    last = None
    failures = 0
    log(f"Überwache Ford Tourneo alle ~{interval_min} Min. (Strg+C beendet)")
    if ntfy:
        notify("Acoron-Wächter läuft", "Test: Benachrichtigungen kommen an.", ntfy)
    while True:
        try:
            st, block = check_once()
        except Exception as e:
            st, block = "error", str(e)
        log(f"Status: {st}")

        if st in ("missing", "error"):
            failures += 1
            if failures == 3:
                notify("Acoron-Wächter braucht Hilfe",
                       "Abfrage klappt nicht mehr – bitte 'python acoron_watch.py setup' "
                       "erneut ausführen.", ntfy)
        else:
            failures = 0
            if st != last and st in ("available", "unknown"):
                notify("Ford Tourneo evtl. verfügbar!",
                       f"Status: {st}. {block[:160]}", ntfy)
            elif last == "available" and st == "unavailable":
                notify("Ford Tourneo wieder weg", "Nicht mehr verfügbar.", ntfy)
            last = st

        # leichte Zufallsstreuung, um die Seite nicht im Gleichtakt abzufragen
        time.sleep(interval_min * 60 * random.uniform(0.85, 1.15))


def ci_run(ntfy, status_file):
    """Ein Durchlauf für GitHub Actions; Status wird in einer Datei im Repo gemerkt."""
    path = Path(status_file)
    prev = {"status": None, "failures": 0}
    if path.exists():
        try:
            prev.update(json.loads(path.read_text()))
        except Exception:
            pass
    try:
        st, block = check_once()
    except Exception as e:
        st, block = "error", str(e)
    log(f"Status: {st} (vorher: {prev['status']})")
    last, failures = prev["status"], prev["failures"]

    if st in ("missing", "error"):
        failures += 1
        if failures == 3:
            notify("Acoron-Wächter braucht Hilfe",
                   "Abfrage klappt nicht mehr – bitte Setup am PC wiederholen und das "
                   "Secret ACORON_STATE erneuern.", ntfy)
    else:
        failures = 0
        if st != last and st in ("available", "unknown"):
            notify("Ford Tourneo evtl. verfügbar!", f"Status: {st}. {block[:160]}", ntfy)
        elif last == "available" and st == "unavailable":
            notify("Ford Tourneo wieder weg", "Nicht mehr verfügbar.", ntfy)
        last = st
    # Monat mitschreiben -> mind. ein Commit pro Monat, damit GitHub den Zeitplan nicht pausiert
    path.write_text(json.dumps({"status": last, "failures": failures,
                                "month": datetime.now().strftime("%Y-%m")}, indent=1) + "\n")


def main():
    ap = argparse.ArgumentParser(description="Acoron Ford-Tourneo-Wächter")
    ap.add_argument("mode", choices=["setup", "watch", "check", "ci"])
    ap.add_argument("--interval", type=float, default=10, help="Minuten zwischen Abfragen")
    ap.add_argument("--ntfy", default=os.environ.get("NTFY_TOPIC") or None,
                    help="ntfy.sh-Thema für Push aufs iPhone/iPad")
    ap.add_argument("--status-file", default="status.json")
    a = ap.parse_args()

    if a.mode == "setup":
        return setup()
    if a.mode == "ci":
        return ci_run(a.ntfy, a.status_file)
    if a.mode == "check":
        st, block = check_once()
        print(f"Status: {st}\nAusschnitt: {block[:300]}")
    else:
        watch(a.interval, a.ntfy)


if __name__ == "__main__":
    main()
