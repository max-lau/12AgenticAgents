"""Structured tracing used by Iris and every agent from day one."""

import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from shared.contracts.envelope import EventEnvelope

# Configure a simple JSON logger. In Stage 2 this feeds LangSmith/Arize.
logger = logging.getLogger("iris.traces")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)


class Tracer:
    """
    Lightweight tracer: records events, latencies, and decisions.

    Design goal: every significant action in the ensemble leaves a trace
    that can be replayed end-to-end by correlation_id.
    """

    def __init__(self, service_name: str = "iris") -> None:
        self.service_name = service_name
        self._spans: list[dict[str, Any]] = []

    def trace_event(self, envelope: EventEnvelope, extra: Optional[dict[str, Any]] = None) -> None:
        span = {
            "service": self.service_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": "event",
            "event_id": envelope.event_id,
            "event_type": envelope.event_type,
            "producer": envelope.producer,
            "correlation_id": envelope.correlation_id,
            "causation_id": envelope.causation_id,
            "confidence": envelope.confidence,
            "cost_meta": envelope.cost_meta.model_dump(),
            "extra": extra or {},
        }
        self._spans.append(span)
        logger.info(json.dumps(span, default=str))

    def trace_metric(
        self,
        metric_name: str,
        value: float,
        correlation_id: Optional[str] = None,
        extra: Optional[dict[str, Any]] = None,
    ) -> None:
        span = {
            "service": self.service_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": "metric",
            "metric_name": metric_name,
            "value": value,
            "correlation_id": correlation_id,
            "extra": extra or {},
        }
        self._spans.append(span)
        logger.info(json.dumps(span, default=str))

    def spans(self) -> list[dict[str, Any]]:
        return list(self._spans)

    def summary(self) -> dict[str, Any]:
        event_spans = [s for s in self._spans if s["level"] == "event"]
        metric_spans = [s for s in self._spans if s["level"] == "metric"]
        return {
            "total_events": len(event_spans),
            "total_metrics": len(metric_spans),
            "events_by_type": self._count_by(event_spans, "event_type"),
            "events_by_producer": self._count_by(event_spans, "producer"),
        }

    @staticmethod
    def _count_by(spans: list[dict[str, Any]], key: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        for span in spans:
            val = span.get(key)
            if val is not None:
                counts[val] = counts.get(val, 0) + 1
        return counts


# Singleton tracer instance for the ensemble in Stage 1.
_ensemble_tracer: Optional[Tracer] = None


def get_tracer() -> Tracer:
    global _ensemble_tracer
    if _ensemble_tracer is None:
        _ensemble_tracer = Tracer(service_name="iris")
    return _ensemble_tracer
