# Acoron-Wächter auf GitHub (PC muss nicht laufen)

GitHub prüft alle 15 Minuten, ob der Ford Tourneo Courier wieder buchbar ist,
und schickt dir eine Push-Nachricht aufs iPad/iPhone (App „ntfy“).

## 1. Mitschnitt einmalig am PC erstellen

```
pip install playwright requests
python -m playwright install chromium
python acoron_watch.py setup
```

Im Browserfenster: Flughafen, 27.03.2027 12:00 – 10.04.2027 15:00, > 30 Jahre,
dann „SHOW AVAILABILITY“. Danach liegt die Datei
`acoron_state/github_secret.txt` neben dem Skript.

Optional zum Testen: `python acoron_watch.py check` → sollte „unavailable“ zeigen.

## 2. Repository anlegen

1. Auf github.com → „New repository“, Name z. B. `acoron-waechter`.
2. **Public** wählen: Dann ist GitHub Actions unbegrenzt kostenlos.
   (Private Repos haben nur 2.000 Freiminuten/Monat; das reicht für alle
   15 Minuten nicht.) Es landen keine privaten Daten im Repo, die stehen in Secrets.
3. „uploading an existing file“ → diese Dateien hochladen:
   `acoron_watch.py`, `ANLEITUNG.md` und den Ordner `.github`
   (mit `workflows/acoron.yml`). **Nicht** den Ordner `acoron_state` hochladen!

   Falls der Ordner `.github` sich nicht hochladen lässt: „Add file → Create new file“,
   als Namen `.github/workflows/acoron.yml` eintippen und den Inhalt hineinkopieren.

## 3. Secrets eintragen

Repository → Settings → Secrets and variables → Actions → „New repository secret“:

| Name | Inhalt |
|---|---|
| `ACORON_STATE` | kompletter Inhalt von `acoron_state/github_secret.txt` |
| `NTFY_TOPIC` | ein schwer zu erratender Name, z. B. `rouven-tourneo-8k3q7` |

## 4. Push aufs iPad

App „ntfy“ installieren → „+“ → dasselbe Thema wie bei `NTFY_TOPIC` abonnieren.

## 5. Starten und testen

Repository → Tab „Actions“ → ggf. Actions aktivieren → „Acoron Ford Tourneo Wächter“
→ „Run workflow“. Im Protokoll sollte „Status: unavailable“ stehen.
Ab dann läuft es automatisch alle 15 Minuten.

## Was du bekommst

- **„Ford Tourneo evtl. verfügbar!“**: sofort buchen (Stornierung ist kostenlos).
- **„Ford Tourneo wieder weg“**: war nur kurz frei.
- **„Acoron-Wächter braucht Hilfe“**: 3× hintereinander fehlgeschlagen.
  Dann Schritt 1 wiederholen und das Secret `ACORON_STATE` ersetzen.

## Abschalten

Tab „Actions“ → Workflow → „…“ → „Disable workflow“ (spätestens nach der Buchung).
