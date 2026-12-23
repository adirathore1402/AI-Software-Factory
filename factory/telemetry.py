"""One local OpenTelemetry trace per Foundry session. No network exporter."""

import json
import os
import re
import sys
from contextlib import contextmanager

from opentelemetry.context import Context
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.trace import StatusCode, set_span_in_context

AGENTS = {"Security-Guard", "Planner", "Developer", "Reviewer", "Approver", "Spec-Validator"}

# Azure Global Standard, 2026-12-23: nanodollars per ordinary input, cache hit and output token.
LUNA_RATES = {"short": (100, 10, 500), "long": (200, 20, 750)}


def cost_fields(attributes):
    """Report both estimates or the first reason pricing is unavailable."""
    def unavailable(reason):
        return {"estimated_usd": None, "cost_reason": reason}

    card = attributes.get("factory.rate_card")
    if card is None:
        return unavailable("no_response")
    if card != "gpt-6-luna":
        return unavailable("unknown_model")
    inputs, outputs, total, hits, writes = (
        attributes.get(f"gen_ai.usage.{key}")
        for key in ("input_tokens", "output_tokens", "total_tokens", "cache_read.input_tokens",
                    "cache_creation.input_tokens")
    )
    if None in (inputs, outputs, total):
        return unavailable("missing_usage")
    if hits is None:
        return unavailable("missing_cache_read")
    if writes is None:
        return unavailable("missing_cache_write")
    if total != inputs + outputs or hits > inputs:
        return unavailable("inconsistent_usage")
    if writes:
        return unavailable("cache_write")
    estimates = {
        tier: ((inputs - hits) * ordinary + hits * cached + outputs * output) / 1_000_000_000
        for tier, (ordinary, cached, output) in LUNA_RATES.items()
    }
    return {"estimated_usd": estimates}


def trace_line(span):
    """Export only known fields, never SDK resources, events or exception messages."""
    row = {
        "name": span.name,
        "project_sha": span.resource.attributes.get("factory.project_sha"),
        "trace_id": f"{span.context.trace_id:032x}",
        "span_id": f"{span.context.span_id:016x}",
        "parent_id": f"{span.parent.span_id:016x}" if span.parent else None,
        "duration_ms": (span.end_time - span.start_time) / 1_000_000,
        "status": span.status.status_code.name,
    }
    retry = span.attributes.get("factory.retry")
    if span.parent:
        row.update(cost_fields(span.attributes))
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
    # PR reviews run on the trusted default branch, but inspect the proposed head.
    revision = os.environ.get("SHA", os.environ.get("GITHUB_SHA", ""))
    attributes = {"service.name": "factory"}
    if re.fullmatch(r"[0-9a-fA-F]{40}", revision):
        attributes["factory.project_sha"] = revision.lower()
    provider = TracerProvider(resource=Resource(attributes), shutdown_on_exit=False)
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


def record_usage(span, response):
    usage = response.usage
    supported = response.model in ("gpt-6-luna", "gpt-6-luna-2026-09-22")
    span.set_attribute("factory.rate_card", "gpt-6-luna" if supported else "unknown")
    for key in ("input_tokens", "output_tokens", "total_tokens"):
        count = getattr(usage, key, None)
        if type(count) is int and count >= 0:
            span.set_attribute(f"gen_ai.usage.{key}", count)
    details = getattr(usage, "input_tokens_details", None)
    for key, field in (("cache_read", "cached_tokens"), ("cache_creation", "cache_write_tokens")):
        count = getattr(details, field, None)
        if type(count) is int and count >= 0:
            span.set_attribute(f"gen_ai.usage.{key}.input_tokens", count)
