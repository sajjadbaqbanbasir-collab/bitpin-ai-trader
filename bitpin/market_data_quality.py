"""Fail-closed quality checks for timestamped public market events.

This module never infers missing sequence IDs and never authorizes orders.
"""
import math


def _finite_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s must be a finite number" % name)
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("%s must be a finite number" % name)
    return value


def assess_market_events(events, now, max_age_seconds=15.0, future_skew_seconds=2.0):
    """Assess ordered events; timestamps are Unix seconds, not milliseconds.

    Each event may contain source_timestamp, received_at, event_id, trade_id,
    sequence_id. Missing fields remain unknown; no synthetic values are created.
    Sequence continuity is assessed only when every event supplies an integer ID.
    """
    now = _finite_number(now, "now")
    max_age = _finite_number(max_age_seconds, "max_age_seconds")
    future = _finite_number(future_skew_seconds, "future_skew_seconds")
    if max_age <= 0 or future < 0:
        raise ValueError("age limit must be positive and future skew non-negative")
    if not isinstance(events, (list, tuple)):
        raise ValueError("events must be a list or tuple")
    issues, seen_event, seen_trade = [], set(), set()
    previous_source = previous_received = previous_sequence = None
    sequence_complete = bool(events)
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError("each event must be a mapping")
        for field, seen in (("event_id", seen_event), ("trade_id", seen_trade)):
            value = event.get(field)
            if value is not None:
                if not isinstance(value, (str, int)) or isinstance(value, bool):
                    raise ValueError("%s must be text or integer" % field)
                if value in seen:
                    issues.append("duplicate_" + field + ":%d" % index)
                seen.add(value)
        for field in ("source_timestamp", "received_at"):
            value = event.get(field)
            if value is None:
                continue
            value = _finite_number(value, field)
            if value > now + future:
                issues.append("future_" + field + ":%d" % index)
            if now - value > max_age:
                issues.append("stale_" + field + ":%d" % index)
            previous = previous_source if field == "source_timestamp" else previous_received
            if previous is not None and value < previous:
                issues.append("regressed_" + field + ":%d" % index)
            if field == "source_timestamp":
                previous_source = value
            else:
                previous_received = value
        sequence = event.get("sequence_id")
        if sequence is None:
            sequence_complete = False
            previous_sequence = None
        else:
            if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
                raise ValueError("sequence_id must be a non-negative integer")
            if previous_sequence is not None and sequence != previous_sequence + 1:
                issues.append(("sequence_gap" if sequence > previous_sequence + 1
                               else "sequence_regression") + ":%d" % index)
            previous_sequence = sequence
    continuity = "verified_consecutive" if sequence_complete and not any(
        item.startswith(("sequence_gap:", "sequence_regression:")) for item in issues
    ) else "unknown"
    if any(item.startswith(("sequence_gap:", "sequence_regression:")) for item in issues):
        continuity = "broken"
    status = "healthy" if events and not issues else ("degraded" if events else "unavailable")
    return {
        "status": status, "issues": issues, "event_count": len(events),
        "continuity": continuity, "execution_mode": "paper_only",
        "order_authorized": False,
    }


class MarketDataRecoveryGate:
    """Small explicit recovery state machine; healthy never means tradable."""
    def __init__(self, warmup_events=3):
        if isinstance(warmup_events, bool) or not isinstance(warmup_events, int) or warmup_events < 1:
            raise ValueError("warmup_events must be a positive integer")
        self.warmup_events = warmup_events
        self.state = "DISCONNECTED"
        self._warmup = 0

    def on_disconnect(self):
        self.state, self._warmup = "RESYNC_REQUIRED", 0

    def on_rest_snapshot(self, fresh, valid):
        if self.state not in ("RESYNC_REQUIRED", "DISCONNECTED"):
            self.state, self._warmup = "RESYNC_REQUIRED", 0
            return False
        if fresh is not True or valid is not True:
            self.state, self._warmup = "RESYNC_REQUIRED", 0
            return False
        self.state, self._warmup = "STREAM_WARMUP", 0
        return True

    def on_stream_event(self, quality_status, continuity):
        if self.state == "HEALTHY":
            if quality_status == "healthy" and continuity != "broken":
                return self.snapshot()
            self.state, self._warmup = "RESYNC_REQUIRED", 0
            return self.snapshot()
        if self.state != "STREAM_WARMUP":
            self.state, self._warmup = "RESYNC_REQUIRED", 0
            return self.snapshot()
        if quality_status != "healthy" or continuity == "broken":
            self.state, self._warmup = "RESYNC_REQUIRED", 0
            return self.snapshot()
        self._warmup += 1
        if self._warmup >= self.warmup_events:
            self.state = "HEALTHY"
        return self.snapshot()

    def snapshot(self):
        return {
            "state": self.state,
            "data_status": "healthy" if self.state == "HEALTHY" else (
                "unavailable" if self.state in ("DISCONNECTED", "RESYNC_REQUIRED") else "degraded"),
            "continuity": "unknown",
            "execution_mode": "paper_only",
            "order_authorized": False,
        }
