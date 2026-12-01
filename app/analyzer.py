"""Frame-budget compliance and combat physics telemetry calculations."""

import math
from typing import Any, Dict, List

# Official VR platform frame-time budgets in milliseconds (1000 / target_fps).
PLATFORM_BUDGETS_MS: Dict[str, Dict[int, float]] = {
    "Meta Quest 3": {72: 13.9, 90: 11.1, 120: 8.3},
    "PSVR2": {90: 11.1, 120: 8.3},
    "PCVR": {90: 11.1, 120: 8.3},
}


def get_budget_ms(platform: str, target_fps: int) -> float:
    """Return the frame-time budget in milliseconds for a platform and target FPS."""
    platform_map = PLATFORM_BUDGETS_MS.get(platform, {})
    if target_fps in platform_map:
        return platform_map[target_fps]
    return round(1000.0 / max(target_fps, 1), 1)


def percentile(values: List[float], pct: float) -> float:
    """Compute a linear-interpolated percentile from a non-empty list of floats."""
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 2)
    return round(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f), 2)


def analyze_performance(
    samples: List[Dict[str, Any]],
    platform: str,
    target_fps: int,
) -> Dict[str, Any]:
    """Compute frame-time statistics and VRC budget compliance for a session."""
    budget_ms = get_budget_ms(platform, target_fps)
    if not samples:
        return {
            "platform": platform,
            "target_fps": target_fps,
            "budget_ms": budget_ms,
            "total_frames": 0,
            "avg_frame_ms": 0.0,
            "avg_physics_ms": 0.0,
            "p99_frame_ms": 0.0,
            "max_frame_ms": 0.0,
            "spike_count": 0,
            "spike_rate_pct": 0.0,
            "vrc_compliant": True,
            "spikes": [],
        }

    frame_times = [float(s["frame_time_ms"]) for s in samples]
    physics_times = [float(s["physics_ms"]) for s in samples]
    spikes = [
        {
            "frame_index": s["frame_index"],
            "frame_time_ms": round(float(s["frame_time_ms"]), 2),
            "physics_ms": round(float(s["physics_ms"]), 2),
            "over_budget_ms": round(float(s["frame_time_ms"]) - budget_ms, 2),
            "active_ai": s["active_ai"],
        }
        for s in samples
        if float(s["frame_time_ms"]) > budget_ms
    ]

    p99 = percentile(frame_times, 99.0)
    spike_rate = round((len(spikes) / len(samples)) * 100.0, 2)
    # Require p99 within budget and <= 2% spike frames for clean compliance
    compliant = p99 <= budget_ms and spike_rate <= 2.0

    return {
        "platform": platform,
        "target_fps": target_fps,
        "budget_ms": budget_ms,
        "total_frames": len(samples),
        "avg_frame_ms": round(sum(frame_times) / len(frame_times), 2),
        "avg_physics_ms": round(sum(physics_times) / len(physics_times), 2),
        "p99_frame_ms": p99,
        "max_frame_ms": round(max(frame_times), 2),
        "spike_count": len(spikes),
        "spike_rate_pct": spike_rate,
        "vrc_compliant": compliant,
        "spikes": spikes[:15],
    }


def analyze_combat(
    events: List[Dict[str, Any]],
    samples_by_frame: Dict[int, Dict[str, Any]],
    budget_ms: float,
) -> Dict[str, Any]:
    """Aggregate combat events by weapon/faction and correlate with frame spikes."""
    by_weapon: Dict[str, Dict[str, Any]] = {}
    by_event_type: Dict[str, int] = {}
    spike_correlated = []

    for ev in events:
        weapon = ev["weapon"]
        ev_type = ev["event_type"]
        damage = float(ev["damage"])
        frame_idx = int(ev["frame_index"])

        by_event_type[ev_type] = by_event_type.get(ev_type, 0) + 1

        if weapon not in by_weapon:
            by_weapon[weapon] = {
                "weapon": weapon,
                "events": 0,
                "parries": 0,
                "hits": 0,
                "total_damage": 0.0,
                "spike_events": 0,
            }

        entry = by_weapon[weapon]
        entry["events"] += 1
        entry["total_damage"] = round(entry["total_damage"] + damage, 1)
        if ev_type == "parry":
            entry["parries"] += 1
        elif ev_type == "hit":
            entry["hits"] += 1

        frame_sample = samples_by_frame.get(frame_idx)
        if frame_sample and float(frame_sample["frame_time_ms"]) > budget_ms:
            entry["spike_events"] += 1
            spike_correlated.append(
                {
                    "frame_index": frame_idx,
                    "weapon": weapon,
                    "faction": ev["faction"],
                    "event_type": ev_type,
                    "frame_time_ms": round(float(frame_sample["frame_time_ms"]), 2),
                    "physics_ms": round(float(frame_sample["physics_ms"]), 2),
                }
            )

    return {
        "total_events": len(events),
        "event_breakdown": by_event_type,
        "weapons": sorted(by_weapon.values(), key=lambda x: x["events"], reverse=True),
        "spike_correlated_events": spike_correlated[:10],
    }
