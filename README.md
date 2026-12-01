# XR Frame-Budget & Combat Telemetry Tracker

**What it is:** A lightweight backend telemetry service, SQLite analytics store, and web dashboard built with Python and FastAPI for VR physics-based combat games.

**The challenge it addresses:** Standalone and console VR titles—such as Sinn Studio's *Swordsman* on Meta Quest and PSVR2—must maintain strict millisecond frame budgets (13.9 ms at 72 FPS on Quest; 11.1 ms at 90 FPS on PSVR2) while running continuous physics collisions and AI combat. Averaged FPS numbers hide brief physics-induced frame spikes that cause player discomfort and fail platform certification.

**What it does:**
1. **Cross-Platform Frame-Budget Compliance:** Evaluates per-frame millisecond samples against Meta Quest (72/90 Hz) and PSVR2 (90/120 Hz) budgets, reporting average, p99 frame time, spike count, and pass/fail status.
2. **Combat & Physics Event Analytics:** Aggregates melee combat events (parries, hits, blocks, AI staggers) by weapon and enemy faction and flags events that coincide with frame-time spikes.
3. **Telemetry Ingestion API & Build Comparison:** Provides a REST API (`POST /api/sessions`) backed by SQLite to ingest new QA/playtest telemetry and compare frame stability across target platforms and build versions.

## How to Run It

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Seed sample Quest 3 and PSVR2 combat telemetry
python3 -m scripts.seed_demo

# 3. Start the API and web dashboard
uvicorn app.main:app --reload
```

Then open **http://127.0.0.1:8000** in your browser to view the dashboard, or **http://127.0.0.1:8000/docs** for interactive API documentation.

### Run Automated Tests

```bash
python3 -m unittest discover -s tests -v
```

## Project Structure

```text
xr-telemetry-tracker/
├── app/
│   ├── __init__.py
│   ├── analyzer.py      # Platform frame-budget thresholds, p99 & spike analytics
│   ├── database.py      # SQLite schema and query helpers
│   ├── main.py          # FastAPI routes and static dashboard serving
│   └── static/
│       └── index.html   # Interactive telemetry dashboard
├── scripts/
│   └── seed_demo.py     # Generates realistic Quest 3 & PSVR2 combat sessions
├── tests/
│   └── test_analyzer.py # Unit tests for frame budgets, combat stats, and API
├── requirements.txt
└── README.md
```
