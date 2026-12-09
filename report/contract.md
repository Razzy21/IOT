The contract
Topic
QoS
Retained
Sent by
Payload
iot/fall/node01/telemetry
0
no
ESP32, every 500 ms
device_id, seq, uptime_ms, accel_g, state
iot/fall/node01/event
1
no
ESP32, on alert
schema_version, device_id, event_id, device_uptime_ms, state, accel_peak_g, post_impact_motion_g, gyro_peak_dps, algorithm_version
iot/fall/node01/status
1
yes
ESP32 + last will
online or offline
Rules: event_id looks like node01-000001 and never repeats. state is one of NORMAL, CANDIDATE, VERIFY, ALERT. Units are g and degrees per second.
