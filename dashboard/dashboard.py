"""Fall monitor dashboard, built with Python's standard library only
(no pandas or Streamlit, which Windows Application Control blocks here).

It reads fall_data.db, which subscriber.py writes.
Run:  python dashboard.py   then open  http://localhost:8501
"""
import csv
import io
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB_PATH = os.environ.get("DB_PATH", "fall_data.db")
PORT = int(os.environ.get("PORT", "8501"))
IMPACT_G = 2.5

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Fall Monitor</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 24px; color: #222; background: #fafafa; }
  h1 { margin: 0 0 4px; } .muted { color: #777; font-size: 13px; }
  .cards { display: flex; gap: 12px; margin: 16px 0; flex-wrap: wrap; }
  .card { background: #fff; border: 1px solid #ddd; border-radius: 10px; padding: 12px 16px; min-width: 150px; }
  .card .label { font-size: 12px; color: #777; } .card .value { font-size: 24px; font-weight: 600; }
  .online { color: #1a7f37; } .offline { color: #b42318; }
  .alert { background: #fde8e8; border: 1px solid #f5b5b5; color: #8a1c1c; padding: 10px 14px;
           border-radius: 8px; margin-bottom: 12px; display: none; }
  canvas { background: #fff; border: 1px solid #ddd; border-radius: 10px; width: 100%; height: 300px; }
  table { border-collapse: collapse; width: 100%; background: #fff; }
  th, td { border-bottom: 1px solid #eee; padding: 6px 8px; text-align: left; font-size: 14px; }
  th { background: #f3f3f3; }
  a.btn { display: inline-block; margin-right: 8px; padding: 6px 12px; border: 1px solid #ccc;
          border-radius: 6px; text-decoration: none; color: #222; background: #fff; }
</style></head><body>
<h1>Fall Monitor / node01</h1>
<div class="muted">Educational prototype, not a certified medical device. Refreshes every 2 s.</div>

<div class="cards">
  <div class="card"><div class="label">Device</div><div class="value" id="dev">-</div></div>
  <div class="card"><div class="label">Acceleration</div><div class="value" id="acc">-</div></div>
  <div class="card"><div class="label">State</div><div class="value" id="state">-</div></div>
  <div class="card"><div class="label">Events</div><div class="value" id="count">-</div></div>
</div>
<div class="alert" id="alert"></div>

<h3>Acceleration, last 60 s</h3>
<canvas id="chart" width="1100" height="300"></canvas>

<h3>Event history</h3>
<table><thead><tr><th>Received</th><th>Event ID</th><th>Peak (g)</th>
<th>Motion after (g)</th><th>Gyro peak (deg/s)</th><th>Algorithm</th></tr></thead>
<tbody id="events"></tbody></table>

<h3>Export</h3>
<a class="btn" href="/export/telemetry.csv">Telemetry CSV</a>
<a class="btn" href="/export/events.csv">Events CSV</a>

<script>
const IMPACT_G = """ + str(IMPACT_G) + """;
const fmt = ts => new Date(ts).toLocaleTimeString();

function drawChart(points) {
  const c = document.getElementById("chart"), ctx = c.getContext("2d");
  const W = c.width, H = c.height, L = 50, R = 10, T = 10, B = 30;
  ctx.clearRect(0, 0, W, H);
  const yMax = Math.max(4, ...points.map(p => p.g)) * 1.1;
  const now = Date.now(), t0 = now - 60000;
  const x = t => L + (t - t0) / 60000 * (W - L - R);
  const y = g => H - B - g / yMax * (H - T - B);
  ctx.font = "12px system-ui"; ctx.fillStyle = "#777"; ctx.strokeStyle = "#eee";
  for (let g = 0; g <= yMax; g += 1) {
    ctx.beginPath(); ctx.moveTo(L, y(g)); ctx.lineTo(W - R, y(g)); ctx.stroke();
    ctx.fillText(g + " g", 8, y(g) + 4);
  }
  ctx.fillText("-60 s", L, H - 8); ctx.fillText("now", W - R - 24, H - 8);
  ctx.setLineDash([6, 4]); ctx.strokeStyle = "#d33";
  ctx.beginPath(); ctx.moveTo(L, y(IMPACT_G)); ctx.lineTo(W - R, y(IMPACT_G)); ctx.stroke();
  ctx.setLineDash([]); ctx.fillStyle = "#d33"; ctx.fillText("threshold " + IMPACT_G + " g", W - 130, y(IMPACT_G) - 6);
  ctx.strokeStyle = "#2563eb"; ctx.lineWidth = 2; ctx.beginPath();
  points.forEach((p, i) => { const px = x(p.t), py = y(p.g); i ? ctx.lineTo(px, py) : ctx.moveTo(px, py); });
  ctx.stroke(); ctx.lineWidth = 1;
}

async function refresh() {
  try {
    const d = await (await fetch("/api/data")).json();
    const dev = document.getElementById("dev");
    dev.textContent = d.online ? "ONLINE" : "OFFLINE";
    dev.className = "value " + (d.online ? "online" : "offline");
    document.getElementById("acc").textContent = d.latest ? d.latest.accel_g.toFixed(2) + " g" : "-";
    document.getElementById("state").textContent = d.latest ? d.latest.state : "-";
    document.getElementById("count").textContent = d.events.length;

    const a = document.getElementById("alert");
    if (d.events.length) {
      const e = d.events[0];
      a.style.display = "block";
      a.textContent = "Latest possible fall: " + e.event_id + " at " + fmt(e.rx_ts) + ", peak " + e.accel_peak_g.toFixed(2) + " g";
    } else { a.style.display = "none"; }

    drawChart(d.telemetry.map(r => ({ t: Date.parse(r.rx_ts), g: r.accel_g })));

    document.getElementById("events").innerHTML = d.events.map(e =>
      `<tr><td>${new Date(e.rx_ts).toLocaleString()}</td><td>${e.event_id}</td>
       <td>${e.accel_peak_g.toFixed(2)}</td><td>${e.post_impact_motion_g.toFixed(2)}</td>
       <td>${e.gyro_peak_dps.toFixed(1)}</td><td>${e.algorithm_version}</td></tr>`).join("");
  } catch (err) { console.log(err); }
}
refresh(); setInterval(refresh, 2000);
</script></body></html>"""


def rows(sql, params=()):
    if not os.path.exists(DB_PATH):
        return []
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, params)]
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()


def api_data():
    status = rows("SELECT status FROM status ORDER BY rx_ts DESC LIMIT 1")
    # Heartbeat: telemetry arrives every 0.5 s, so 5 s of silence means the device is gone.
    # Needed because the ESP32 broker (PicoMQTT) does not deliver the last-will "offline".
    fresh = rows("SELECT 1 FROM telemetry "
                 "WHERE rx_ts >= strftime('%Y-%m-%dT%H:%M:%f', 'now', '-5 seconds') LIMIT 1")
    tele = rows("SELECT rx_ts, accel_g, state FROM telemetry "
                "WHERE rx_ts >= strftime('%Y-%m-%dT%H:%M:%f', 'now', '-60 seconds') "
                "ORDER BY rx_ts")
    latest = rows("SELECT accel_g, state FROM telemetry ORDER BY rx_ts DESC LIMIT 1")
    events = rows("SELECT * FROM events ORDER BY rx_ts DESC")
    return {
        "online": bool(fresh) and not (status and status[0]["status"] == "offline"),
        "latest": latest[0] if latest else None,
        "telemetry": tele,
        "events": events,
    }


def to_csv(table):
    data = rows(f"SELECT * FROM {table}")
    buf = io.StringIO()
    if data:
        w = csv.DictWriter(buf, fieldnames=list(data[0].keys()))
        w.writeheader()
        w.writerows(data)
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def send(self, body, ctype, extra=None):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self.send(PAGE, "text/html; charset=utf-8")
        elif self.path == "/api/data":
            self.send(json.dumps(api_data()), "application/json")
        elif self.path in ("/export/telemetry.csv", "/export/events.csv"):
            table = "telemetry" if "telemetry" in self.path else "events"
            self.send(to_csv(table), "text/csv",
                      {"Content-Disposition": f"attachment; filename={table}.csv"})
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass  # keep the window quiet


if __name__ == "__main__":
    print(f"Dashboard on http://localhost:{PORT}  (reading {DB_PATH})")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()