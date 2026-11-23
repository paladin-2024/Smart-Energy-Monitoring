# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

A full-stack IoT class project (not a conventional software package). It has no build system, package manager, linter, or test suite — there is nothing to `npm install`, `make`, or run `pytest` against. The repo is a mix of:

- **Arduino firmware** (`.ino` files) — written for the Arduino IDE / Wokwi web simulator, not compiled here.
- **One AWS Lambda function** (Python) — deployed by pasting into the AWS Lambda console, not packaged or tested locally.
- **One MATLAB script** — run manually against exported ThingSpeak CSV data.
- **Markdown setup guides and architecture docs** — the primary deliverables alongside the code.

There is no local dev loop: "testing" a change means flashing/simulating the firmware on Wokwi or real hardware, or pasting `lambda_function.py` into the AWS console and checking CloudWatch logs. Don't invent build/lint/test commands — they don't exist in this project.

## Repository structure (assignment parts)

The top-level folders map to the three graded parts of the assignment, built and committed in order (Part A → B → C, see commit history):

- `Simulation/` — **Part A**: Wokwi browser simulation. `sketch.ino` is ESP32 firmware reading two potentiometers as a simulated ACS712 current sensor and voltage divider, computing `P = V × I`, driving an SSD1306 OLED + LEDs + buzzer, and printing `voltage:..,current:..,power:..,alert:0|1` over serial. `diagram.json` is the Wokwi circuit definition (pins must stay in sync with the firmware's `#define` pin constants).
- `Cloud/` — **Part B**: adds WiFi + ThingSpeak. `sketch_wifi.ino` extends Part A's sensing/display loop with an HTTP POST to ThingSpeak every 15s (`field1..field4` = V, I, P, alert). `matlab_analysis.m` applies a moving-average overlay to exported ThingSpeak data.
- `AI&Cloud /` — **Part C** (note the trailing space in the folder name — it's part of the real path, preserve it exactly when referencing files here). Adds AWS IoT Core: `sketch_aws.ino` publishes JSON readings over MQTT/TLS to topic `energy/monitor`; `lambda_function.py` is triggered by an IoT Rule, and also serves HTTP GET requests directly via a Lambda Function URL for Grafana. `aws_iot_policy.json` / `dynamodb_schema.json` are deployed as-is in the AWS console; `POLICY.md` / `SCHEMA.md` explain the reasoning.
- `diagrams/architecture.drawio` — overall system diagram (edit with draw.io).
- `Documentation/` — `PROJECT_DOCUMENTATION.md` (full written reference) and `smart_energy_monitor.html` (standalone slide deck, Lucide icons via CDN, no build step — open directly in a browser).
- `docs/superpowers/specs/` and `docs/superpowers/plans/` — the original design specs and implementation plan this project was built from. Treat these as the source of truth for *intent* when a change touches architecture; `2026-04-25-hardware-v2-design.md` describes a planned hardware v2 upgrade (ESP8266 + TFT + Flutter app + Prophet/Gemini AI) whose `Hardware/` and `App/` directories **do not exist yet** — only the spec does.

## Data flow architecture (v1, as currently implemented)

```
ESP32 (Simulation/sketch.ino)
   │ ADC reads two pots → V (0-240V), I (0-10A) → P = V×I → alert = P>150W
   │ drives OLED/LEDs/buzzer, prints serial line
   ▼
ESP32 + WiFi (Cloud/sketch_wifi.ino)
   │ same sensing loop, every 15s: HTTP POST to ThingSpeak (field1-4)
   ▼
ESP32 + MQTT/TLS (AI&Cloud /sketch_aws.ino)
   │ publishes JSON to AWS IoT Core topic "energy/monitor"
   ▼
IoT Rule → AWS Lambda (AI&Cloud /lambda_function.py)
   │ one handler, two entry paths dispatched on event shape:
   │  - IoT Rule event (flat dict) → handle_iot_event():
   │      save to DynamoDB → query last 10 readings → fetch Open-Meteo temp
   │      → time-of-day threshold multiplier (peak/off-peak) → NumPy linear
   │      regression predicts next power → temperature correction →
   │      publish prediction back to IoT topic "energy/predictions"
   │  - HTTP event (requestContext.http present) → handle_http_request():
   │      returns last 50 DynamoDB readings as JSON (Grafana Infinity plugin
   │      polls this via the Lambda Function URL)
   ▼
DynamoDB table "EnergyReadings" (PK deviceId, SK timestamp)  +  Grafana Cloud dashboard
```

Key invariant: `lambda_function.py`'s `lambda_handler` branches purely on whether `event["requestContext"]["http"]` is present — anything touching that dispatch must preserve both code paths. The overload threshold (150W) and peak-hour windows (06–09, 17–21 EAT) are duplicated between the firmware constants and the Lambda constants (`POWER_THRESHOLD`, `PEAK_HOURS`) — keep them consistent if either changes.

## Conventions

- Firmware files use the same header-comment style (FILE/PROJECT/DESCRIPTION/HARDWARE/LIBRARIES block) and ALL-CAPS pin `#define`s — match this style when editing `.ino` files.
- `lambda_function.py` uses Google-style docstrings on every function; preserve this if editing it.
- Commits follow Conventional Commits (`feat(part-a): ...`, `docs(part-b): ...`), scoped by assignment part — see git log for examples.
