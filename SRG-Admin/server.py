import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import ssl
import time
from collections import deque
from contextlib import closing
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


def release_catalog(fleet):
    try:
        entries = json.loads((fleet / "downloads/srg-controller-updates.js").read_bytes())["apps"]
        latest = {}
        for app in entries:
            pkg = app["package"]
            if app["versionCode"] > latest.get(pkg, {}).get("versionCode", 0):
                latest[pkg] = {key: app[key] for key in ("versionName", "versionCode")}
        return latest
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def fleet_status(conn, fleet):
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    releases = release_catalog(fleet)
    versions, commands = {}, {}
    if "controller_versions" in tables:
        for record in conn.execute("SELECT * FROM controller_versions"):
            item = dict(record)
            device = item.pop("device")
            item["latest"] = releases.get(item["package"])
            versions[device] = item
    if "controller_updates" in tables:
        for record in conn.execute("SELECT id, device, received, expires FROM controller_updates WHERE id IN (SELECT MAX(id) FROM controller_updates GROUP BY device)"):
            item = dict(record)
            commands[item.pop("device")] = item
    if "controller_tests" in tables:
        for record in conn.execute("SELECT t.id,t.code,t.name,u.device FROM controller_tests t JOIN controller_updates u ON t.id=u.id"):
            item = commands.get(record["device"])
            if item and item["id"] == record["id"]:
                item.update(testCode=record["code"], testName=record["name"])
    if "update_events" in tables:
        for item in commands.values():
            item["events"] = [dict(r) for r in conn.execute("SELECT seen,message FROM update_events WHERE cmd=? ORDER BY seen DESC LIMIT 8",(item["id"],))]
    return versions, commands


def pilot_release(fleet):
    folder = fleet / "dane/test-apks"
    try:
        item = json.loads((folder / "current.json").read_bytes())
        sha = item["sha256"]
        if (re.fullmatch("[a-f0-9]{64}",sha) and type(item["versionCode"]) is int
                and isinstance(item["versionName"], str) and (folder / (sha+".apk")).is_file()):
            return item
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return None


def queue_test(conn, fleet, number, expected):
    pilot = pilot_release(fleet)
    if not pilot or expected != pilot["versionCode"]:
        raise ValueError("Zmieniono pakiet testowy. Odśwież panel.")
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT v.device,r.package,r.versionCode FROM vehicles v LEFT JOIN controller_versions r ON v.device=r.device WHERE v.number=?", (number,)).fetchone()
    if not row or row[1]!="pl.srgmobile.testgps" or not 1159700<=row[2]<expected:
        raise ValueError("Wymagana obsługa testów od 1.5.97 i wersja niższa od testowej.")
    now = time.time()
    conn.execute("CREATE TABLE IF NOT EXISTS controller_updates(id INTEGER PRIMARY KEY AUTOINCREMENT,device TEXT NOT NULL,expires REAL NOT NULL,received REAL)")
    conn.execute("UPDATE controller_updates SET expires=? WHERE device=? AND received IS NULL AND expires>?",(now,row[0],now))
    cmd = conn.execute("INSERT INTO controller_updates(device,expires) VALUES(?,?)",(row[0],now+86400)).lastrowid
    conn.execute("INSERT INTO controller_tests VALUES(?,?,?,?,?)",(cmd,number,expected,pilot["versionName"],pilot["sha256"]))
    conn.commit()
    return dict(id=cmd,expires=now+86400,testName=pilot["versionName"],testCode=expected)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("fleet", type=Path)
    parser.add_argument("--port", type=int, default=8794)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--tls-cert", type=Path)
    parser.add_argument("--tls-key", type=Path)
    args = parser.parse_args(argv)
    if bool(args.tls_cert) != bool(args.tls_key) or (args.bind != "127.0.0.1" and not args.tls_cert):
        parser.error("Połączenia z sieci wymagają certyfikatu i klucza TLS")
    scheme = "https" if args.tls_cert else "http"
    allowed_hosts = {f"{args.bind}:{args.port}"}
    if args.bind == "127.0.0.1":
        allowed_hosts.add(f"localhost:{args.port}")
    fleet = args.fleet.resolve()
    database = fleet / "dane" / "fleet.sqlite"
    if not database.is_file():
        parser.error("Nie znaleziono bazy floty")
    credentials = ROOT / "admin.sqlite"
    token_file = ROOT / "local-tls" / "gateway-token"
    gateway_token = token_file.read_text().strip() if token_file.is_file() else ""
    with closing(sqlite3.connect(credentials)) as auth:
        auth.execute("CREATE TABLE IF NOT EXISTS account (id INTEGER PRIMARY KEY, login TEXT, salt TEXT, hash TEXT)")
        auth.execute("CREATE TABLE IF NOT EXISTS camera_sources (number TEXT PRIMARY KEY, sources TEXT NOT NULL)")
        if not auth.execute("SELECT id FROM account WHERE id=1").fetchone():
            initial = os.environ.get("SRG_ADMIN_INITIAL_PASSWORD")
            if not initial:
                parser.error("Ustaw SRG_ADMIN_INITIAL_PASSWORD przed pierwszym uruchomieniem")
            salt = secrets.token_hex(16)
            auth.execute("INSERT INTO account VALUES (1, ?, ?, ?)", ("admin", salt, password_hash(initial, salt)))
        auth.commit()
    sessions = {}
    login_after = 0

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, status, value, kind="application/json", cookie=None):
            body = json.dumps(value, ensure_ascii=False).encode() if kind == "application/json" else value
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)

        def token(self):
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            return cookie["srg_admin"].value if "srg_admin" in cookie else ""

        def authorized(self):
            return sessions.get(self.token(), 0) > time.time()

        def allow_gateway(self):
            token = self.headers.get("X-SRG-Admin-Token")
            if token is None:
                return True
            if args.bind != "127.0.0.1" or not gateway_token or not hmac.compare_digest(token, gateway_token):
                self.reply(403, {"error": "Niedozwolony dostęp"})
                return False
            return True

        def do_GET(self):
            if not self.allow_gateway():
                return
            if self.path in {"/", "/admin.js", "/admin.css", "/leaflet.js", "/leaflet.css"}:
                name = "index.html" if self.path == "/" else self.path[1:]
                location = ROOT / name
                if name.startswith("leaflet"):
                    location = fleet / name
                kind = {".html": "text/html", ".js": "application/javascript", ".css": "text/css"}[location.suffix]
                return self.reply(200, location.read_bytes(), kind)
            if not self.authorized():
                return self.reply(401, {"error": "Zaloguj się"})
            live_camera = re.fullmatch(r"/api/live-cameras/([0-9]{1,64})(?:/([0-9]{1,2}))?", self.path.split("?", 1)[0])
            if live_camera:
                number, channel = live_camera.groups()
                with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
                    if not channel and conn.execute("SELECT 1 FROM sqlite_master WHERE name='camera_watch'").fetchone():
                        active=conn.execute("SELECT channels FROM camera_watch WHERE number=? AND seen>?",(number,time.time()-10)).fetchone()
                        if active:
                            return self.reply(200,list(range(1,active[0]+1)))
                    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='camera_frames'").fetchone():
                        return self.reply(404 if channel else 200, {} if channel else [])
                    cutoff = time.time() - 15
                    if not channel:
                        rows = conn.execute("SELECT channel FROM camera_frames WHERE number=? AND received>? ORDER BY channel", (number, cutoff))
                        return self.reply(200, [row[0] for row in rows])
                    row = conn.execute("SELECT jpeg FROM camera_frames WHERE number=? AND channel=? AND received>?", (number, int(channel), cutoff)).fetchone()
                return self.reply(200, row[0], "image/jpeg") if row else self.reply(404, {"error": "Brak świeżego obrazu"})
            if re.fullmatch(r"/api/update/[0-9]{1,64}", self.path):
                number = self.path.rsplit("/", 1)[1]
                with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
                    conn.row_factory = sqlite3.Row
                    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='controller_updates'").fetchone():
                        return self.reply(200, {})
                    row = conn.execute("SELECT q.id,q.expires,q.received FROM controller_updates q JOIN vehicles v ON v.device=q.device WHERE v.number=? ORDER BY q.id DESC LIMIT 1",(number,)).fetchone()
                return self.reply(200, dict(row) if row else {})
            if re.fullmatch(r"/api/cameras/[0-9]{1,64}", self.path):
                number = self.path.rsplit("/", 1)[1]
                with closing(sqlite3.connect(credentials)) as auth:
                    row = auth.execute("SELECT sources FROM camera_sources WHERE number=?", (number,)).fetchone()
                return self.reply(200, json.loads(row[0]) if row else [])
            if self.path == "/api/vehicles":
                with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
                    conn.row_factory = sqlite3.Row
                    hw = conn.execute("SELECT 1 FROM sqlite_master WHERE name='controller_hw'").fetchone()
                    versions, commands = fleet_status(conn, fleet)
                    extra = ",h.seen AS hw_seen,h.report AS hw FROM vehicles v LEFT JOIN controller_hw h ON h.device=v.device" if hw else ",NULL AS hw_seen,NULL AS hw FROM vehicles v"
                    rows = conn.execute("SELECT v.device,number,display,sharing,last_seen,position_seen,stop_mode,payload"+extra).fetchall()
                now = time.time()
                pilot = pilot_release(fleet)
                vehicles = []
                for row in rows:
                    vehicle = dict(row)
                    device = vehicle.pop("device")
                    vehicle["appVersion"] = versions.get(device)
                    vehicle["pilot"] = {k:pilot[k] for k in ("versionName","versionCode")} if pilot else None
                    vehicle["update"] = commands.get(device, {})
                    vehicle["online"] = bool(row["sharing"] and row["last_seen"] and now - row["last_seen"] < 75)
                    vehicle["payload"] = json.loads(row["payload"]) if row["sharing"] and row["payload"] else {}
                    report = vehicle.pop('hw')
                    vehicle['hardware'] = json.loads(report) if report and vehicle['online'] and now-vehicle['hw_seen']<75 else None
                    vehicles.append(vehicle)
                return self.reply(200, sorted(vehicles, key=lambda vehicle: int(vehicle["number"])))
            if self.path == "/api/logs":
                logs = sorted((p for p in (fleet / "logs").glob("*.log") if p.is_file()),
                              key=lambda p: p.stat().st_mtime, reverse=True)
                return self.reply(200, [p.name for p in logs])
            if self.path == "/api/alerts":
                with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
                    conn.row_factory = sqlite3.Row
                    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='emergency_alerts'").fetchone():
                        return self.reply(200, [])
                    rows = conn.execute("SELECT * FROM emergency_alerts ORDER BY acknowledged IS NOT NULL, received DESC LIMIT 100").fetchall()
                return self.reply(200, [dict(row) for row in rows])
            if self.path.startswith("/api/logs/"):
                name = self.path.removeprefix("/api/logs/")
                if not re.fullmatch(r"[a-zA-Z0-9._-]+\.log", name):
                    return self.reply(404, {"error": "Nieznany log"})
                path = fleet / "logs" / name
                if not path.is_file() or path.is_symlink():
                    return self.reply(404, {"error": "Nieznany log"})
                with path.open("rb") as file:
                    file.seek(max(0, path.stat().st_size - 100_000))
                    lines = deque(file.read().decode("utf-8-sig", errors="replace").splitlines(), maxlen=250)
                return self.reply(200, list(lines))
            self.reply(404, {"error": "Nieznany adres"})

        def do_POST(self):
            nonlocal login_after
            if not self.allow_gateway():
                return
            expected_origin = f"{scheme}://{self.headers.get('Host')}"
            if self.headers.get("Origin") != expected_origin or self.headers.get("Host") not in allowed_hosts:
                return self.reply(403, {"error": "Niedozwolone źródło"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError()
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError()
            except (ValueError, UnicodeError):
                return self.reply(400, {"error": "Nieprawidłowe dane"})
            watch = re.fullmatch(r"/api/watch/([0-9]{1,64})",self.path)
            if watch:
                if not self.authorized():
                    return self.reply(401,{"error":"Zaloguj się"})
                channel=data.get("channel")
                if type(channel)!=int or not 0<=channel<=64:
                    return self.reply(400,{"error":"Nieprawidłowy kanał"})
                with closing(sqlite3.connect(database.as_uri()+"?mode=rw",uri=True)) as conn:
                    now=time.time()
                    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='camera_watch'").fetchone():
                        return self.reply(200,{"active":False})
                    changed=conn.execute("UPDATE camera_watch SET wanted=?,until=? WHERE number=? AND seen>? AND channels>=?",(channel,now+9,watch[1],now-10,channel)).rowcount
                    conn.commit()
                    return self.reply(200,{"active":bool(changed)})
            if self.path == "/api/logout":
                sessions.pop(self.token(), None)
                return self.reply(200, {}, cookie="srg_admin=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")
            test = re.fullmatch(r"/api/test-update/([0-9]{1,64})", self.path)
            if test:
                if not self.authorized():
                    return self.reply(401, {"error":"Zaloguj się"})
                try:
                    with closing(sqlite3.connect(database.as_uri()+"?mode=rw",uri=True)) as conn:
                        command = queue_test(conn, fleet, test[1], data.get("versionCode"))
                    return self.reply(200,command)
                except ValueError as exc:
                    return self.reply(409, {"error":str(exc)})
            if re.fullmatch(r"/api/update/(?:[0-9]{1,64}|all)", self.path):
                if not self.authorized():
                    return self.reply(401, {"error":"Zaloguj się"})
                number = self.path.rsplit("/", 1)[1]
                all_vehicles = number == "all"
                now = time.time()
                with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)) as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    if all_vehicles:
                        vehicles = conn.execute("SELECT device FROM vehicles").fetchall()
                    else:
                        vehicles = conn.execute("SELECT device FROM vehicles WHERE number=?", (number,)).fetchall()
                    if not vehicles:
                        return self.reply(404, {"error":"Brak pojazdu"})
                    conn.execute("CREATE TABLE IF NOT EXISTS controller_updates(id INTEGER PRIMARY KEY AUTOINCREMENT,device TEXT NOT NULL,expires REAL NOT NULL,received REAL)")
                    expires = now+86400
                    for (device,) in vehicles:
                        conn.execute("UPDATE controller_updates SET expires=? WHERE device=? AND received IS NULL AND expires>?", (now,device,now))
                        result = conn.execute("INSERT INTO controller_updates(device,expires) VALUES (?,?)", (device,expires))
                    conn.commit()
                if all_vehicles:
                    return self.reply(200, {"count":len(vehicles),"expires":expires})
                return self.reply(200, {"id":result.lastrowid,"expires":expires,"received":None})
            if re.fullmatch(r"/api/cameras/[0-9]{1,64}", self.path):
                if not self.authorized():
                    return self.reply(401, {"error": "Zaloguj się"})
                number = self.path.rsplit("/", 1)[1]
                sources = data.get("sources")
                if not isinstance(sources, list) or len(sources) > 8:
                    return self.reply(400, {"error": "Maksymalnie osiem kamer"})
                for source in sources:
                    try:
                        name, address = source["name"], source["url"]
                        url = urlsplit(address)
                        if not isinstance(name, str) or not 1 <= len(name) <= 64 or not isinstance(address, str) or len(address) > 350 or url.scheme not in ("http", "https") or not url.hostname or url.username is not None or url.password is not None:
                            raise ValueError()
                    except (KeyError, ValueError, TypeError, AttributeError):
                        return self.reply(400, {"error": "Podaj nazwę oraz URL HTTP(S) bez danych logowania"})
                with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
                    if not conn.execute("SELECT 1 FROM vehicles WHERE number=?", (number,)).fetchone():
                        return self.reply(404, {"error": "Brak pojazdu"})
                with closing(sqlite3.connect(credentials)) as auth:
                    auth.execute("INSERT OR REPLACE INTO camera_sources VALUES (?,?)", (number, json.dumps(sources)))
                    auth.commit()
                return self.reply(200, sources)
            if self.path == "/api/alerts/ack":
                if not self.authorized():
                    return self.reply(401, {"error": "Zaloguj się"})
                alert_id = data.get("id")
                if not isinstance(alert_id, str) or len(alert_id) != 36:
                    return self.reply(400, {"error": "Nieprawidłowy alarm"})
                with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)) as conn:
                    conn.execute("UPDATE emergency_alerts SET acknowledged=COALESCE(acknowledged, ?) WHERE id=?", (time.time(), alert_id))
                    conn.commit()
                return self.reply(200, {})
            if self.path not in {"/api/login", "/api/account"}:
                return self.reply(404, {"error": "Nieznany adres"})
            if self.path == "/api/account" and not self.authorized():
                return self.reply(401, {"error": "Zaloguj się"})
            if time.monotonic() < login_after:
                return self.reply(429, {"error": "Poczekaj chwilę i spróbuj ponownie"})
            with closing(sqlite3.connect(credentials)) as auth:
                login, salt, digest = auth.execute("SELECT login,salt,hash FROM account WHERE id=1").fetchone()
                password = data.get("password")
                if not isinstance(password, str) or not hmac.compare_digest(password_hash(password, salt), digest) or (
                    self.path == "/api/login" and data.get("login") != login
                ):
                    login_after = time.monotonic() + 2
                    return self.reply(401, {"error": "Nieprawidłowy login lub hasło"})
                if self.path == "/api/account":
                    login = data.get("login") or login
                    new_password = data.get("newPassword") or password
                    if not isinstance(login, str) or not re.fullmatch(r"[\w.@-]{3,48}", login) or not isinstance(new_password, str) or not 8 <= len(new_password) <= 128:
                        return self.reply(400, {"error": "Login 3–48 znaków, hasło 8–128 znaków"})
                    salt = secrets.token_hex(16)
                    auth.execute("UPDATE account SET login=?,salt=?,hash=? WHERE id=1", (login, salt, password_hash(new_password, salt)))
                    auth.commit()
                    sessions.clear()
            now = time.time()
            for key, expiry in list(sessions.items()):
                if expiry <= now:
                    del sessions[key]
            token = secrets.token_urlsafe(32)
            sessions[token] = now + 8 * 3600
            secure = "; Secure" if args.tls_cert else ""
            self.reply(200, {"login": login}, cookie=f"srg_admin={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800{secure}")

    with HTTPServer((args.bind, args.port), Handler) as server:
        if args.tls_cert:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(args.tls_cert, args.tls_key)
            server.socket = context.wrap_socket(server.socket, server_side=True)
        print(f"SRG Admin: {scheme}://{args.bind}:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
