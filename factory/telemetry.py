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
RATES = {
    "gpt-6-luna": {"short": (100, 10, 500), "long": (200, 20, 750)},
    "gpt-6.2-sol": {"short": (2000, 100, 10000), "long": (4000, 200, 15000)},
    "gpt-6.3-astra": {"short": (8000, 400, 40000), "long": (16000, 800, 60000)},
}
# Model names Foundry reports, with and without the deployed version.
RATE_CARDS = {
    "gpt-6-luna": "gpt-6-luna", "gpt-6-luna-2026-09-22": "gpt-6-luna",
    "gpt-6.2-sol": "gpt-6.2-sol", "gpt-6.2-sol-2026-11-17": "gpt-6.2-sol",
    "gpt-6.3-astra": "gpt-6.3-astra", "gpt-6.3-astra-2026-12-11": "gpt-6.3-astra",
}


def nanodollars(attributes):
    """Return (model, {tier: nanodollars}) or (None, reason) for the first missing piece."""
    card = attributes.get("factory.rate_card")
    if card is None:
        return None, "no_response"
    if card not in RATES:
        return None, "unknown_model"
    inputs, outputs, total, hits, writes = (
        attributes.get(f"gen_ai.usage.{key}")
        for key in ("input_tokens", "output_tokens", "total_tokens", "cache_read.input_tokens",
                    "cache_creation.input_tokens")
    )
    if None in (inputs, outputs, total):
        return None, "missing_usage"
    if hits is None:
        return None, "missing_cache_read"
    if writes is None:
        return None, "missing_cache_write"
    if total != inputs + outputs or hits > inputs:
        return None, "inconsistent_usage"
    if writes:
        return None, "cache_write"
    return card, {
        tier: (inputs - hits) * ordinary + hits * cached + outputs * output
        for tier, (ordinary, cached, output) in RATES[card].items()
    }


def cost_fields(attributes):
    """Report both estimates or the first reason pricing is unavailable."""
    card, cost = nanodollars(attributes)
    if card is None:
        return {"estimated_usd": None, "cost_reason": cost}
    return {"model": card, "estimated_usd": {tier: value / 1_000_000_000 for tier, value in cost.items()}}


def run_totals():
    """Add up each model's calls and show the totals on the run's own line."""
    totals, unpriced = {}, [0]

    def line(span):
        row = trace_line(span)
        if span.parent:
            card, cost = nanodollars(span.attributes)
            if card is None:
                unpriced[0] += 1
            else:
                model = totals.setdefault(card, dict.fromkeys(cost, 0))
                for tier, value in cost.items():
                    model[tier] += value
        else:
            row["estimated_usd_by_model"] = {
                card: {tier: value / 1_000_000_000 for tier, value in cost.items()}
                for card, cost in sorted(totals.items())
            }
            row["unpriced_calls"] = unpriced[0]
        return json.dumps(row) + "\n"

    return line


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
    return row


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
    exporter = ConsoleSpanExporter(out=sys.stdout, formatter=run_totals())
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
    span.set_attribute("factory.rate_card", RATE_CARDS.get(response.model, "unknown"))
    for key in ("input_tokens", "output_tokens", "total_tokens"):
        count = getattr(usage, key, None)
        if type(count) is int and count >= 0:
            span.set_attribute(f"gen_ai.usage.{key}", count)
    details = getattr(usage, "input_tokens_details", None)
    for key, field in (("cache_read", "cached_tokens"), ("cache_creation", "cache_write_tokens")):
        count = getattr(details, field, None)
        if type(count) is int and count >= 0:
            span.set_attribute(f"gen_ai.usage.{key}.input_tokens", count)
