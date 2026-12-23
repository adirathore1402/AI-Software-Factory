"""One local OpenTelemetry trace per Foundry session. No network exporter."""

import json
import sys
from contextlib import contextmanager

from opentelemetry.context import Context
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.trace import StatusCode, set_span_in_context

AGENTS = {"Security-Guard", "Planner", "Developer", "Reviewer", "Approver"}


def trace_line(span):
    """Export only known fields, never SDK resources, events or exception messages."""
    row = {
        "name": span.name,
        "trace_id": f"{span.context.trace_id:032x}",
        "span_id": f"{span.context.span_id:016x}",
        "parent_id": f"{span.parent.span_id:016x}" if span.parent else None,
        "duration_ms": (span.end_time - span.start_time) / 1_000_000,
        "status": span.status.status_code.name,
    }
    retry = span.attributes.get("factory.retry")
    if type(retry) is int and retry >= 0:
        row["retry"] = retry
    for key in ("input_tokens", "output_tokens"):
        count = span.attributes.get(f"gen_ai.usage.{key}")
        if type(count) is int and count >= 0:
            row[key] = count
    return json.dumps(row) + "\n"


@contextmanager
def timed(tracer, name, context):
    # Do not make this span current for third-party clients or capture their exceptions.
    span = tracer.start_span(name, context=context)
    status = StatusCode.ERROR
    try:
        yield span
        status = StatusCode.OK
    finally:
        span.set_status(status)
        span.end()


@contextmanager
def trace_run():
    provider = TracerProvider(resource=Resource({"service.name": "factory"}), shutdown_on_exit=False)
    exporter = ConsoleSpanExporter(out=sys.stdout, formatter=trace_line)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("factory")
    try:
        with timed(tracer, "factory.run", Context()) as run:
            parent = set_span_in_context(run, Context())

            def call(agent):
                return timed(tracer, agent if agent in AGENTS else "unknown", parent)

            yield call
    finally:
        provider.shutdown()


def record_usage(span, usage):
    for key in ("input_tokens", "output_tokens"):
        count = getattr(usage, key, None)
        if type(count) is int and count >= 0:
            span.set_attribute(f"gen_ai.usage.{key}", count)
