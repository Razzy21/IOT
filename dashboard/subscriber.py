"""MQTT subscriber: validates messages from the ESP32 and stores them in SQLite.

Run it on its own, and keep it running:  python subscriber.py
The dashboard (app.py) only reads the database, so it never opens a second
MQTT connection when the page refreshes.
"""
import json
import os
import sqlite3
from datetime import datetime, timezone

import paho.mqtt.client as mqtt  # paho-mqtt 2.x

MQTT_HOST = os.environ.get("MQTT_HOST", "localhost")   # broker on this laptop
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_USER = os.environ.get("MQTT_USER")                 # set later, when passwords are on
MQTT_PASS = os.environ.get("MQTT_PASSWORD")
DB_PATH = os.environ.get("DB_PATH", "fall_data.db")

TELEMETRY_FIELDS = ["device_id", "seq", "uptime_ms", "accel_g", "state"]
EVENT_FIELDS = ["schema_version", "device_id", "event_id", "device_uptime_ms", "state",
                "accel_peak_g", "post_impact_motion_g", "gyro_peak_dps", "algorithm_version"]


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def open_db():
    db = sqlite3.connect(DB_PATH, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL")  # lets the dashboard read while we write
    db.executescript("""
        CREATE TABLE IF NOT EXISTS telemetry (
            rx_ts TEXT, device_id TEXT, seq INTEGER, uptime_ms INTEGER,
            accel_g REAL, state TEXT);
        CREATE TABLE IF NOT EXISTS events (
            event_id TEXT PRIMARY KEY, rx_ts TEXT, device_id TEXT,
            device_uptime_ms INTEGER, state TEXT, accel_peak_g REAL,
            post_impact_motion_g REAL, gyro_peak_dps REAL, algorithm_version TEXT);
        CREATE TABLE IF NOT EXISTS status (
            rx_ts TEXT, device_id TEXT, status TEXT);
        CREATE TABLE IF NOT EXISTS rejected (
            rx_ts TEXT, topic TEXT, payload TEXT, reason TEXT);
    """)
    db.commit()
    return db


db = open_db()


def reject(topic, payload, reason):
    print(f"REJECTED {topic}: {reason}")
    db.execute("INSERT INTO rejected VALUES (?,?,?,?)", (now_utc(), topic, payload, reason))
    db.commit()


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"Connect failed: {reason_code}")
        return
    print(f"Connected to {MQTT_HOST}:{MQTT_PORT}")
    client.subscribe("iot/fall/+/telemetry", qos=0)
    client.subscribe("iot/fall/+/event", qos=1)
    client.subscribe("iot/fall/+/status", qos=1)


def on_message(client, userdata, msg):
    rx = now_utc()
    payload = msg.payload.decode("utf-8", errors="replace")
    kind = msg.topic.rsplit("/", 1)[-1]
    device = msg.topic.split("/")[2]

    if kind == "status":
        db.execute("INSERT INTO status VALUES (?,?,?)", (rx, device, payload))
        db.commit()
        print(f"{rx} STATUS {device} {payload}")
        return

    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        reject(msg.topic, payload, "not valid JSON")
        return

    fields = TELEMETRY_FIELDS if kind == "telemetry" else EVENT_FIELDS
    missing = [f for f in fields if f not in data]
    if missing:
        reject(msg.topic, payload, f"missing fields: {missing}")
        return

    if kind == "telemetry":
        db.execute("INSERT INTO telemetry VALUES (?,?,?,?,?,?)",
                   (rx, data["device_id"], data["seq"], data["uptime_ms"],
                    data["accel_g"], data["state"]))
    else:
        cur = db.execute("INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?,?)",
                         (data["event_id"], rx, data["device_id"], data["device_uptime_ms"],
                          data["state"], data["accel_peak_g"], data["post_impact_motion_g"],
                          data["gyro_peak_dps"], data["algorithm_version"]))
        if cur.rowcount == 0:
            print(f"{rx} DUPLICATE event {data['event_id']} ignored")
        else:
            print(f"{rx} EVENT {data['event_id']} peak={data['accel_peak_g']} g")
    db.commit()


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="dashboard-subscriber")
if MQTT_USER:
    client.username_pw_set(MQTT_USER, MQTT_PASS)
client.on_connect = on_connect
client.on_message = on_message
client.reconnect_delay_set(min_delay=1, max_delay=10)

print(f"Connecting to {MQTT_HOST}:{MQTT_PORT}, saving to {DB_PATH}")
client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
client.loop_forever()  # reconnects by itself if the broker restarts