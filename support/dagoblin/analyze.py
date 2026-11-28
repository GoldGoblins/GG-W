"""Exact, offline DAGoblin capacity arithmetic; this is NOT a consensus engine.

Importing this module performs no I/O. Only the explicit CLI reads its requested
JSON file/stdin and prints JSON. Run ``python support/dagoblin/analyze.py --json``
for examples, or ``--input plan.json`` / ``--input -`` for a custom request:

    {"operation": "capacity_bounds", "parameters": {
      "transactions_per_block": 1000, "payload_bytes": 186,
      "signature_bytes": 64, "link": {"value": 6, "unit": "Gbit/s"},
      "utilization": "4/5", "cpu_verify": {
        "p95_seconds": "1/100000", "workers": 8}}}

Exact numeric inputs are integers, Fraction objects, or rational strings such as
"4/5". Floats, decimal strings, booleans and implicit unit conversions are
rejected. Derived rational JSON values are strings, never rounded floats.

Use ``--five-node-report recorded.json`` to summarize saved observations.
Recorded JSON decimals are parsed exactly in this mode.
For same-window analysis, supply ``signed_inclusion`` with caller-verified
``start``, ``end``, retained ``pages`` and ``wallets_by_role`` in A–E order
on the pages. The report's ``monotonic_start_ns`` corresponds to its
``utc_start_ns`` plus or minus ``clock_calibration_uncertainty_ns``. Optional
``cpu_sources_by_role`` identifies the same outer process and native job
at both endpoints, using distinct opaque ``outer`` and ``native_job``
accounting identities per role verified by the caller.

ML-DSA public-key/signature sizes: NIST FIPS 204, Table 2,
https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf . These are wire-size
parameters only: no cryptography, key generation, aggregation or PQ security
implementation is supplied here.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import json
import re
import sys
from types import MappingProxyType
from typing import Any, Mapping


SCHEMA = "gg.dagoblin.analysis.v1"
STATUS = "CONDITIONAL_CAPACITY_SCENARIO"
MAX_INPUT_BYTES = 65_536
MAX_FIVE_NODE_REPORT_BYTES = 1 << 20
_FIVE_NODE_SCHEMA = "gg.dagoblin.five-node-observed-120s.v1"
_FIVE_NODE_ROLES = ("A", "B", "C", "D", "E")
_FIVE_NODE_ALIGNMENT_NS = 100_000_000
_RECORDED_DECIMAL = re.compile(
    r"-?(?:0|[1-9][0-9]{0,23})(?:\.[0-9]{1,32})?(?:[eE][+-]?[0-9]{1,2})?\Z", re.ASCII
)
ML_DSA_PARAMETERS = MappingProxyType({
    "ML-DSA-44": MappingProxyType({"signature_bytes": 2420, "public_key_bytes": 1312}),
    "ML-DSA-65": MappingProxyType({"signature_bytes": 3309, "public_key_bytes": 1952}),
    "ML-DSA-87": MappingProxyType({"signature_bytes": 4627, "public_key_bytes": 2592}),
})
COMPARISON_FIELDS = (
    "workload", "fault_model", "hardware", "network", "commit_predicate",
    "data_availability", "cryptography",
)
_EXACT = re.compile(r"-?(?:0|[1-9][0-9]*)(?:/[1-9][0-9]*)?\Z", re.ASCII)
_LINK_UNITS = {
    "B/s": Fraction(1), "kB/s": Fraction(1000), "MB/s": Fraction(10**6),
    "GB/s": Fraction(10**9), "KiB/s": Fraction(1024), "MiB/s": Fraction(1024**2),
    "GiB/s": Fraction(1024**3), "bit/s": Fraction(1, 8),
    "Mbit/s": Fraction(10**6, 8), "Gbit/s": Fraction(10**9, 8),
    "Mibit/s": Fraction(1024**2, 8), "Gibit/s": Fraction(1024**3, 8),
    "Gib/s": Fraction(1024**3, 8),
}


def _number(value: Any, name: str, *, zero: bool = False) -> Fraction:
    if isinstance(value, bool):
        raise ValueError(name + " must be an exact rational, not a boolean")
    if isinstance(value, Fraction):
        result = value
    elif isinstance(value, int):
        result = Fraction(value)
    elif isinstance(value, str) and len(value) <= 1024 and _EXACT.fullmatch(value):
        result = Fraction(value)
    else:
        raise ValueError(name + " must be an integer or rational string")
    if result < 0 or (not zero and result == 0):
        raise ValueError(name + (" must be nonnegative" if zero else " must be positive"))
    return result


def _integer(value: Any, name: str, *, zero: bool = False) -> int:
    result = _number(value, name, zero=zero)
    if result.denominator != 1:
        raise ValueError(name + " must be an integer")
    return result.numerator


def _boolean(value: Any, name: str) -> bool:
    if type(value) is not bool:
        raise ValueError(name + " must be a boolean")
    return value


def _at_least_one(value: Any, name: str) -> Fraction:
    result = _number(value, name)
    if result < 1:
        raise ValueError(name + " must be at least one")
    return result


def _utilization(value: Any) -> Fraction:
    result = _number(value, "utilization")
    if result > 1:
        raise ValueError("utilization must not exceed one")
    return result


def _mapping(value: Any, name: str, allowed: set[str]) -> dict[str, Any]:
    if not isinstance(value, Mapping) or not all(isinstance(k, str) for k in value):
        raise ValueError(name + " must be an object")
    if set(value) - allowed:
        raise ValueError(name + " contains unknown fields")
    return dict(value)


def _ceil(value: Fraction) -> int:
    return -(-value.numerator // value.denominator)


def _byte_rates(value: Fraction) -> dict[str, Fraction]:
    return {
        "bytes_per_second": value,
        "decimal_MB_per_second": value / 10**6,
        "binary_MiB_per_second": value / 1024**2,
        "decimal_Gbit_per_second": value * 8 / 10**9,
    }


def link_bytes_per_second(value: Any, unit: str) -> Fraction:
    """Convert a case-sensitive, explicitly named link unit into bytes/second."""
    if not isinstance(unit, str) or unit not in _LINK_UNITS:
        raise ValueError("link unit must be an explicitly supported bit/byte unit")
    return _number(value, "link value") * _LINK_UNITS[unit]


def wire_budget(
    *, blocks_per_second: Any, transactions_per_block: Any,
    payload_bytes: Any, signature_bytes: Any, witness_bytes: Any = 0,
    public_key_bytes: Any = 0, public_keys_cached: bool = True,
    cached_key_count: Any = 0, header_bytes: Any = 0, parent_count: Any = 0,
    parent_reference_bytes: Any = 32, replication: Any = 1,
) -> dict[str, Any]:
    """Offered UNIQUE TX wire lower bound, excluding unspecified protocol costs.

    Public-key cache fill is reported separately and is never silently free.
    Deduplication, packet framing, retransmission, proofs and vote traffic are
    not assumed away by a claim of achieved throughput: this is size arithmetic.
    """
    bps = _number(blocks_per_second, "blocks_per_second", zero=True)
    tx = _integer(transactions_per_block, "transactions_per_block")
    payload = _integer(payload_bytes, "payload_bytes", zero=True)
    signature = _integer(signature_bytes, "signature_bytes", zero=True)
    witness = _integer(witness_bytes, "witness_bytes", zero=True)
    key = _integer(public_key_bytes, "public_key_bytes", zero=True)
    cached = _boolean(public_keys_cached, "public_keys_cached")
    cache_count = _integer(cached_key_count, "cached_key_count", zero=True)
    header = _integer(header_bytes, "header_bytes", zero=True)
    parents = _integer(parent_count, "parent_count", zero=True)
    reference = _integer(parent_reference_bytes, "parent_reference_bytes")
    replicas = _integer(replication, "replication")
    tx_bytes = payload + signature + witness + (0 if cached else key)
    if tx_bytes <= 0:
        raise ValueError("serialized transaction bytes must be positive")
    block_bytes = tx * tx_bytes + header + parents * reference
    per_receiver = bps * block_bytes
    return {
        "schema": SCHEMA, "status": "SERIALIZED_WIRE_LOWER_BOUND",
        "achieved_benchmark": False,
        "blocks_per_second": bps, "transactions_per_block": tx,
        "unique_transactions_per_second": bps * tx,
        "transaction_bytes": {
            "payload": payload, "signature": signature, "witness": witness,
            "public_key_on_wire": 0 if cached else key, "total": tx_bytes,
        },
        "header_bytes": header, "parent_reference_bytes_total": parents * reference,
        "serialized_block_bytes": block_bytes, "replication": replicas,
        "per_full_receiver": _byte_rates(per_receiver),
        "all_copies": _byte_rates(per_receiver * replicas),
        "one_time_public_key_cache_fill_bytes": key * cache_count if cached else 0,
        "assumptions": [
            "Every counted transaction is unique; duplicates do not increase useful TPS.",
            "Cached keys require prior authenticated cache fill; cache misses add wire cost.",
            "Unspecified framing, votes, proofs, retransmits and state traffic are additional.",
        ],
    }


def retained_buffer(
    *, bytes_per_second: Any, window_seconds: Any, copies: Any = 1,
    overhead_factor: Any = 1,
) -> dict[str, Any]:
    rate = _number(bytes_per_second, "bytes_per_second", zero=True)
    window = _number(window_seconds, "window_seconds")
    count = _integer(copies, "copies")
    overhead = _at_least_one(overhead_factor, "overhead_factor")
    size = rate * window * count * overhead
    return {
        "status": "SERIALIZED_BUFFER_MODEL", "window_seconds": window,
        "copies": count, "overhead_factor": overhead,
        "retained_bytes_exact": size, "required_whole_bytes": _ceil(size),
        "note": "This is an explicit retained-byte model, not total process RAM.",
    }


def checkpoint_batch_cost(
    *, batch_transactions: Any, checkpoint_bytes: Any,
    verification_seconds: Any,
) -> dict[str, Any]:
    batch = _integer(batch_transactions, "batch_transactions")
    size = _integer(checkpoint_bytes, "checkpoint_bytes", zero=True)
    seconds = _number(verification_seconds, "verification_seconds", zero=True)
    return {
        "status": "AMORTIZED_BATCH_MODEL", "batch_transactions": batch,
        "checkpoint_bytes": size, "verification_seconds": seconds,
        "bytes_per_transaction": Fraction(size, batch),
        "verification_seconds_per_transaction": seconds / batch,
        "note": "A full batch amortizes cost; no security-equivalent aggregation is implied.",
    }


def peer_polling_cost(
    *, request_bytes: Any, response_bytes: Any, peers: Any = 11,
    interval_seconds: Any = 1, shared_latest_hub: bool = False,
    independent_fault_domains: Any = None,
) -> dict[str, Any]:
    count = _integer(peers, "peers")
    interval = _number(interval_seconds, "interval_seconds")
    request = _integer(request_bytes, "request_bytes", zero=True)
    response = _integer(response_bytes, "response_bytes", zero=True)
    hub = _boolean(shared_latest_hub, "shared_latest_hub")
    domains = None if independent_fault_domains is None else _integer(
        independent_fault_domains, "independent_fault_domains")
    if domains is not None and domains > count:
        raise ValueError("independent_fault_domains cannot exceed peers")
    exchanges = count / interval
    return {
        "status": "POLLING_TRANSPORT_MODEL", "peers": count,
        "exchanges_per_second": exchanges,
        "sent_bytes_per_second": exchanges * request,
        "received_bytes_per_second": exchanges * response,
        "total_bytes_per_second": exchanges * (request + response),
        "shared_latest_hub": hub, "independent_fault_domains": domains,
        "risk": "SHARED_HUB_AVAILABILITY_AND_VIEW_CONCENTRATION" if hub else "FAULT_INDEPENDENCE_NOT_PROVEN",
        "note": "Polling is not quorum, consensus, data availability or Sybil resistance.",
    }


def _metadata_known(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip()) and value.strip().upper() not in {
            "UNKNOWN", "UNSPECIFIED", "UNMEASURED", "N/A", "?", "TBD",
        }
    if isinstance(value, Mapping):
        return bool(value) and all(isinstance(k, str) and _metadata_known(v) for k, v in value.items())
    if isinstance(value, (tuple, list)):
        return bool(value) and all(_metadata_known(v) for v in value)
    return type(value) in (int, bool)


def comparison_eligibility(
    *, baseline: Mapping[str, Any], candidate: Mapping[str, Any],
) -> dict[str, Any]:
    """Require all seven experiment contracts equal before comparing speed."""
    if not isinstance(baseline, Mapping) or not isinstance(candidate, Mapping):
        raise ValueError("comparison inputs must be objects")
    unknown, different = [], []
    for field in COMPARISON_FIELDS:
        left, right = baseline.get(field), candidate.get(field)
        if not _metadata_known(left) or not _metadata_known(right):
            unknown.append(field)
        elif json.dumps(left, sort_keys=True) != json.dumps(right, sort_keys=True):
            different.append(field)
    return {
        "status": "INCOMPARABLE" if unknown or different else "ELIGIBLE_FOR_CONTROLLED_COMPARISON",
        "unknown_fields": unknown, "different_fields": different,
        "speedup": None,
        "note": "Matching declarations permit controlled measurement; they do not prove a speedup.",
    }


def _stage_limit(config: Any, name: str, factor: Fraction, *, gpu: bool = False) -> dict[str, Any]:
    stage = _mapping(config, name, {
        "p95_seconds", "p95_nanoseconds", "workers", "transactions_per_batch",
        "operations_per_batch", "scope",
    })
    if ("p95_seconds" in stage) == ("p95_nanoseconds" in stage):
        raise ValueError(name + " requires exactly one measured p95 time unit")
    seconds = _number(stage["p95_seconds"], name + " p95_seconds") if "p95_seconds" in stage else (
        _number(stage["p95_nanoseconds"], name + " p95_nanoseconds") / 10**9)
    workers = _integer(stage.get("workers", 1), name + " workers")
    batch = _integer(stage.get("transactions_per_batch", 1), name + " transactions_per_batch")
    operations = _integer(stage.get("operations_per_batch", 1), name + " operations_per_batch")
    if gpu and stage.get("scope") not in {
        "transaction_validation", "signature_verification", "proof_verification",
    }:
        raise ValueError("gpu requires a caller-measured appropriate validation scope")
    return {
        "status": "SERVICE_TIME_SCENARIO_ESTIMATE",
        "unique_transactions_per_second": workers * batch * factor / (seconds * operations),
        "measured_p95_seconds": seconds, "workers": workers,
        "transactions_per_batch": batch, "operations_per_batch": operations,
        "scope": stage.get("scope", name),
        "condition": "Treat the caller's p95 as FIXED service time for this scenario only; the unmodelled tail can dominate queues.",
    }


def capacity_bounds(
    *, transactions_per_block: Any, payload_bytes: Any, signature_bytes: Any,
    witness_bytes: Any = 0, public_key_bytes: Any = 0,
    public_keys_cached: bool = True, header_bytes: Any = 0, parent_count: Any = 0,
    parent_reference_bytes: Any = 32, utilization: Any = 1, safety_factor: Any = 1,
    fanout: Any = 1, copies: Any = 1, link: Any = None, cpu_sign: Any = None,
    cpu_verify: Any = None, gpu: Any = None, storage: Any = None,
    memory: Any = None, checkpoint: Any = None,
) -> dict[str, Any]:
    """Compare stated byte ceilings and fixed-service-time scenarios, without a TPS cap.

    Network/storage/window arithmetic supplies upper bounds only under the stated
    byte model. Inverse p95 CPU/GPU costs are NOT bounds or safe control rates;
    their unmodelled tail can dominate. Missing resources/quorum/DA/latency are
    NOT assumed fast. CPU worker budgets must actually be able to coexist.
    """
    wire = wire_budget(
        blocks_per_second=1, transactions_per_block=transactions_per_block,
        payload_bytes=payload_bytes, signature_bytes=signature_bytes,
        witness_bytes=witness_bytes, public_key_bytes=public_key_bytes,
        public_keys_cached=public_keys_cached, header_bytes=header_bytes,
        parent_count=parent_count, parent_reference_bytes=parent_reference_bytes,
    )
    tx = wire["transactions_per_block"]
    block_bytes = Fraction(wire["serialized_block_bytes"])
    factor = _utilization(utilization) / _at_least_one(safety_factor, "safety_factor")
    fan = _integer(fanout, "fanout")
    replicas = _integer(copies, "copies")
    limits: dict[str, dict[str, Any]] = {}
    checkpoint_cost = None
    if checkpoint is not None:
        cp = _mapping(checkpoint, "checkpoint", {
            "batch_transactions", "checkpoint_bytes", "verification_seconds", "verification_workers",
        })
        checkpoint_cost = checkpoint_batch_cost(
            batch_transactions=cp["batch_transactions"], checkpoint_bytes=cp["checkpoint_bytes"],
            verification_seconds=cp["verification_seconds"],
        )
        block_bytes += tx * checkpoint_cost["bytes_per_transaction"]
        if "verification_workers" in cp:
            if checkpoint_cost["verification_seconds"] == 0:
                raise ValueError("checkpoint verification stage requires a positive measured time")
            limits["checkpoint_verify"] = _stage_limit({
                "p95_seconds": checkpoint_cost["verification_seconds"],
                "workers": cp["verification_workers"],
                "transactions_per_batch": checkpoint_cost["batch_transactions"],
            }, "checkpoint_verify", factor)
    if link is not None:
        network = _mapping(link, "link", {"value", "unit"})
        raw_bytes = link_bytes_per_second(network["value"], network["unit"])
        usable_bytes = raw_bytes * factor / (fan * replicas)
        limits["network"] = {
            "status": "UNDER_STATED_BYTE_MODEL",
            "unique_transactions_per_second": usable_bytes * tx / block_bytes,
            "link_bytes_per_second": raw_bytes,
            "usable_bytes_per_second_per_full_receiver": usable_bytes,
            "fanout": fan, "copies": replicas,
        }
    for name, stage in (("cpu_sign", cpu_sign), ("cpu_verify", cpu_verify), ("gpu", gpu)):
        if stage is not None:
            limits[name] = _stage_limit(stage, name, factor, gpu=name == "gpu")
    if storage is not None:
        disk = _mapping(storage, "storage", {
            "bytes_per_second", "write_amplification", "stored_bytes_per_block",
        })
        disk_rate = _number(disk["bytes_per_second"], "storage bytes_per_second")
        amplification = _at_least_one(disk.get("write_amplification", 1), "write_amplification")
        stored_block = _number(disk.get("stored_bytes_per_block", block_bytes), "stored_bytes_per_block")
        limits["storage"] = {
            "status": "UNDER_STATED_BYTE_MODEL",
            "unique_transactions_per_second": disk_rate * factor * tx / (stored_block * amplification),
            "bytes_per_second": disk_rate, "stored_bytes_per_block": stored_block,
            "write_amplification": amplification,
        }
    if memory is not None:
        ram = _mapping(memory, "memory", {
            "budget_bytes", "reserved_bytes", "window_seconds", "copies", "overhead_factor",
        })
        budget = _integer(ram["budget_bytes"], "memory budget_bytes")
        reserve = _integer(ram.get("reserved_bytes", 0), "memory reserved_bytes", zero=True)
        if reserve >= budget:
            raise ValueError("memory reserved_bytes must be less than budget_bytes")
        window = _number(ram["window_seconds"], "memory window_seconds")
        ram_copies = _integer(ram.get("copies", 1), "memory copies")
        overhead = _at_least_one(ram.get("overhead_factor", 1), "memory overhead_factor")
        retained_per_block = block_bytes * ram_copies * overhead
        usable = (budget - reserve) * factor
        slots = usable // retained_per_block
        limits["memory"] = {
            "status": "UNDER_STATED_BYTE_MODEL",
            "unique_transactions_per_second": slots * tx / window,
            "retained_bytes_per_block": retained_per_block,
            "usable_budget_bytes": usable, "whole_block_slots": slots,
            "window_seconds": window,
            "condition": "Serialized retained blocks only; reserve other process RAM explicitly.",
        }
    if not limits:
        raise ValueError("at least one explicitly measured resource capacity is required")
    for limit in limits.values():
        limit["blocks_per_second"] = limit["unique_transactions_per_second"] / tx
    bottleneck = min(limit["unique_transactions_per_second"] for limit in limits.values())
    byte_limits = [limit["unique_transactions_per_second"] for limit in limits.values()
                   if limit["status"] == "UNDER_STATED_BYTE_MODEL"]
    byte_upper_bound = min(byte_limits) if byte_limits else None
    omitted = [name for name, value in (
        ("network", link), ("cpu_sign", cpu_sign), ("cpu_verify", cpu_verify),
        ("gpu", gpu), ("storage", storage), ("memory", memory),
    ) if value is None]
    return {
        "schema": SCHEMA, "status": STATUS, "achieved_benchmark": False,
        "transactions_per_block": tx,
        "serialized_block_bytes_including_amortized_checkpoint": block_bytes,
        "checkpoint": checkpoint_cost,
        "utilization_and_safety_multiplier": factor,
        "resource_limits": limits,
        "bottlenecks": [name for name, value in limits.items()
                        if value["unique_transactions_per_second"] == bottleneck],
        "scenario_unique_transactions_per_second": bottleneck,
        "scenario_blocks_per_second": bottleneck / tx,
        "byte_model_upper_bound_unique_transactions_per_second": byte_upper_bound,
        "byte_model_upper_bound_blocks_per_second": None if byte_upper_bound is None else byte_upper_bound / tx,
        "unspecified_resource_stages": omitted,
        "unmodelled_constraints": [
            "BFT quorum and fault-domain independence, propagation/commit latency and data availability.",
            "Disk tail latency, state growth, contention, cache misses and unspecified protocol bytes.",
            "Inverse p95 service time is a fixed-cost scenario, not an upper bound or safe control rate.",
        ],
        "assumptions": [
            "Full-receiver wire lower bound; unique transactions only; no protocol security claims.",
            "Worker budgets are dedicated, measured and feasible concurrently; GPU work is caller-measured.",
            "Checkpoint bytes are amortized over full batches; burst and fill latency are additional.",
            "A negotiated finite queue/window budget is required; this planner changes no runtime limits.",
            "Controller eligibility requires sustained end-to-end load, tail measurement and queue guards.",
        ],
    }


def certified_observation_window(
    *, window_seconds: int, observations: list[dict[str, int]], allow_boundary_brackets: bool = False
) -> dict[str, Any]:
    """Bound one run's counter deltas using distinct same-source observations.

    Use the source's observation or publication times. Seconds refer to
    observed counter advancement. A delta spanning a second boundary can
    contribute to each overlapping second's upper bound.

    A first observation before the window and a last one after it can bound
    the edges. Increments crossing an edge are only possible window activity.
    """
    if type(window_seconds) is not int or not 1 <= window_seconds <= 3600:
        raise ValueError("window_seconds must be within the finite mining duration")
    if type(observations) is not list:
        raise ValueError("observations must be an array")
    if type(allow_boundary_brackets) is not bool:
        raise ValueError("allow_boundary_brackets must be boolean")
    second_ns = 1_000_000_000
    window_end = window_seconds * second_ns
    fields = {"offset_ns", "blocks", "applied_payments"}
    samples = []
    for index, value in enumerate(observations):
        if type(value) is not dict or set(value) != fields or any(
                type(value[key]) is not int for key in fields):
            raise ValueError("observations require exact integer counters and offsets")
        offset, blocks, payments = value["offset_ns"], value["blocks"], value["applied_payments"]
        if blocks < 0 or payments < 0:
            raise ValueError("observations require exact nonnegative counters")
        if offset < 0 and not (allow_boundary_brackets and index == 0):
            raise ValueError("observation lies before the window")
        if offset > window_end and not (allow_boundary_brackets and index == len(observations) - 1):
            raise ValueError("observation lies beyond the window")
        if samples:
            previous_offset, previous_blocks, previous_payments = samples[-1]
            if (offset <= previous_offset or blocks < previous_blocks or payments < previous_payments
                    or blocks == previous_blocks and payments != previous_payments):
                raise ValueError("observation times and certified counters must advance consistently")
        samples.append((offset, blocks, payments))

    bounds = [{"second": second, "blocks_min": 0, "applied_min": 0,
               "blocks_max": 0, "applied_max": 0} for second in range(window_seconds)]
    covered_start = max(0, samples[0][0]) if samples else None
    covered_end = min(window_end, samples[-1][0]) if samples else None
    first_full_second = ((covered_start + second_ns - 1) // second_ns
                         if covered_start is not None else 0)
    after_last_full_second = covered_end // second_ns if covered_end is not None else 0
    next_available_second = first_full_second
    possible_active_seconds = 0
    blocks_min = payments_min = blocks_max = payments_max = 0
    for previous, current in zip(samples, samples[1:]):
        # Each interval is open at its start and closed at its end.
        left = max(0, previous[0] // second_ns)
        right = min(window_seconds - 1, (current[0] - 1) // second_ns)
        if left > right:
            continue
        blocks, payments = current[1] - previous[1], current[2] - previous[2]
        blocks_max += blocks
        payments_max += payments
        if previous[0] >= 0 and current[0] <= window_end:
            blocks_min += blocks
            payments_min += payments
            if left == right:
                bounds[left]["blocks_min"] += blocks
                bounds[left]["applied_min"] += payments
        for row in bounds[left:right + 1]:
            row["blocks_max"] += blocks
            row["applied_max"] += payments

        # Each interval can supply at most one distinct second per block and
        # payment. Intervals are in time order with nondecreasing endpoints,
        # so use their earliest free fully covered seconds first.
        first = max(left, next_available_second)
        after_last = min(right + 1, after_last_full_second)
        allocated = min(blocks, payments, max(0, after_last - first))
        if allocated:
            possible_active_seconds += allocated
            next_available_second = first + allocated

    covered_seconds = 0
    active, stalled, unknown = [], [], []
    for row in bounds:
        second = row["second"]
        complete = (covered_start is not None and covered_start <= second * second_ns
                    and covered_end >= (second + 1) * second_ns)
        if complete:
            covered_seconds += 1
        else:
            row.update(blocks_max=None, applied_max=None)
        if row["blocks_min"] > 0 and row["applied_min"] > 0:
            row["activity"] = "CERTAIN_ACTIVITY"
            active.append(second)
        elif complete and (row["blocks_max"] == 0 or row["applied_max"] == 0):
            row["activity"] = "CERTAIN_STALL"
            stalled.append(second)
        else:
            row["activity"] = "UNKNOWN"
            unknown.append(second)

    deltas = {"blocks": samples[-1][1] - samples[0][1],
              "applied_payments": samples[-1][2] - samples[0][2]} if len(samples) >= 2 else None
    minimum_stalls = covered_seconds - possible_active_seconds
    complete_window = covered_seconds == window_seconds
    return {
        "schema": SCHEMA,
        "status": "OBSERVED_CERTIFIED_COUNTER_WINDOW",
        "basis": "CALLER_VERIFIED_SAME_SOURCE_CUMULATIVE_COUNTERS",
        "certified_deltas_between_samples": deltas,
        "certified_deltas_within_window": {
            "blocks": {"min": blocks_min, "max": blocks_max if complete_window else None},
            "applied_payments": {"min": payments_min, "max": payments_max if complete_window else None},
        },
        "fully_covered_seconds": covered_seconds,
        "minimum_seconds_without_both_advances": minimum_stalls,
        "continuous_activity_proven": len(active) == window_seconds,
        "continuous_activity_disproven": minimum_stalls > 0,
        "certain_activity_seconds": active, "certain_stall_seconds": stalled, "unknown_seconds": unknown,
        "per_second_bounds": bounds,
    }


_CERTIFIED_COUNTERS = ("certified_blocks", "certified_transactions", "rejected_transactions")
_CHECKPOINT_IDENTITY = ("genesis_hash", "certificate_hash")
_HASH = re.compile(r"[0-9a-f]{64}")
_MAX_SDK_HEADERS_PER_PAGE = 128


def _inclusion_checkpoint(value: Any, name: str) -> tuple[int, tuple[int, ...], int | None]:
    fields = {"certificate_height", *_CERTIFIED_COUNTERS}
    data = _mapping(value, name, fields | {"certified_time_ns", *_CHECKPOINT_IDENTITY})
    if not fields <= data.keys():
        raise ValueError(name + " requires a certificate height and all three counters")
    height = _integer(data["certificate_height"], name + ".certificate_height")
    counters = tuple(_integer(data[key], name + "." + key, zero=True) for key in _CERTIFIED_COUNTERS)
    state_time = _integer(data["certified_time_ns"], name + ".certified_time_ns") if "certified_time_ns" in data else None
    return height, counters, state_time


def _merge_inclusion_sdk_headers(window, included, headers):
    first, last = min(included), max(included)
    if (type(window) is not list or len(window) != last - first + 1
            or len(window) > _MAX_SDK_HEADERS_PER_PAGE):
        raise ValueError("SDK window must cover its page's consecutive inclusion heights")
    fields = {"height", "time_ns", "kind", "dag_blocks", "operations"}
    previous_time = 0
    for height, value in enumerate(window, first):
        row = _mapping(value, "SDK window header", fields)
        if (row.keys() != fields or type(row["height"]) is not int or row["height"] != height
                or type(row["time_ns"]) is not str or re.fullmatch(r"[1-9][0-9]{0,18}", row["time_ns"]) is None
                or any(type(row[field]) is not int or row[field] < 0 for field in ("dag_blocks", "operations"))):
            raise ValueError("invalid SDK window header")
        stamp, kind, blocks, operations = int(row["time_ns"]), row["kind"], row["dag_blocks"], row["operations"]
        if stamp <= previous_time:
            raise ValueError("SDK window header times must increase")
        if height in included:
            included_time, included_blocks = included[height]
            if kind != "FINANCIAL_DAG" or stamp != included_time or blocks < included_blocks:
                raise ValueError("SDK window does not match its included DAG blocks")
        elif (blocks != 0 or kind not in ("EMPTY", "OPERATIONS_ONLY", "CUT")
              or (operations > 0) != (kind == "OPERATIONS_ONLY")):
            raise ValueError("invalid intervening SDK window header kind or counters")
        detail = (stamp, kind, blocks, operations)
        if headers.setdefault(height, detail) != detail:
            raise ValueError("overlapping SDK window headers disagree")
        previous_time = stamp


def _inclusion_batches_from_pages(pages, start_position, end_height, start, end):
    identity = {key: end.get(key) for key in _CHECKPOINT_IDENTITY}
    if (type(pages) is not list
            or any(type(value) is not str or not _HASH.fullmatch(value) for value in identity.values())
            or start.get("genesis_hash") != identity["genesis_hash"]):
        raise ValueError("inclusion pages require verified checkpoints on the same pinned chain")
    provenance = pages[0].get("source") if pages and type(pages[0]) is dict else None
    if pages and provenance not in ("RETAINED", "LIVE"):
        raise ValueError("inclusion pages require verified retained or pinned live provenance")
    expected = {"state": "READY", "source": provenance, "kind": "inclusion",
                "certificate_height": end_height, **identity}
    batches = []
    route_rows = []
    paid_producers = []
    sdk_headers = {}
    wallets = pages[0].get("route_wallets") if pages and type(pages[0]) is dict else None
    if wallets is not None and (type(wallets) is not list or not 2 <= len(wallets) <= 5
            or any(type(key) is not str or not _HASH.fullmatch(key) for key in wallets)
            or len(set(wallets)) != len(wallets)):
        raise ValueError("inclusion pages require distinct wallet keys")
    seen = set()
    position = start_position
    previous_row = None
    for page in pages:
        data = _mapping(page, "inclusion page", expected.keys() | {"blocks", "sdk_window", "route_wallets"})
        if (any(data.get(key) != value for key, value in expected.items())
                or data.get("route_wallets") != wallets
                or type(data.get("blocks")) is not list or not 1 <= len(data["blocks"]) <= 16):
            raise ValueError("inclusion page does not match the verified end checkpoint")
        included = {}
        for offset, value in enumerate(data["blocks"]):
            fields = {"index", "block", "height", "time_ns", "applied", "rejected"}
            if wallets is not None:
                fields.add("applied_routes")
            row = _mapping(value, "inclusion block", fields | {"producer_key"})
            if not fields <= row.keys():
                raise ValueError("inclusion block requires its position, hash, height, time and counters")
            block = row["block"]
            producer = row.get("producer_key")
            if "producer_key" in row and (type(producer) is not str or not _HASH.fullmatch(producer)):
                raise ValueError("invalid certified producer key")
            index = _integer(row["index"], "index")
            height = _integer(row["height"], "height")
            stamp = _integer(row["time_ns"], "time_ns")
            applied = _integer(row["applied"], "applied", zero=True)
            rejected = _integer(row["rejected"], "rejected", zero=True)
            if wallets is not None:
                matrix = row["applied_routes"]
                size = len(wallets)
                if (type(matrix) is not list or len(matrix) != size
                        or any(type(counts) is not list or len(counts) != size
                               or any(type(count) is not int or count < 0 for count in counts) or counts[wallet_index] != 0
                               for wallet_index, counts in enumerate(matrix))
                        or sum(map(sum, matrix)) > applied):
                    raise ValueError("invalid certified applied payment routes")
            included[height] = (stamp, included.get(height, (stamp, 0))[1] + 1)
            if index == position:
                # Reuse the exact boundary for this page's SDK header check only.
                if offset or len(data["blocks"]) == 1 or "sdk_window" not in data or row != previous_row:
                    raise ValueError("invalid SDK window boundary DAG position")
                continue
            if (index != position + 1 or type(block) is not str or not _HASH.fullmatch(block) or block in seen):
                raise ValueError("inclusion pages are not consecutive unique DAG positions")
            position, previous_row = index, row
            seen.add(block)
            if not batches or batches[-1]["sdk_height"] != height:
                batches.append({"first_position": position, "sdk_height": height, "time_ns": stamp,
                                "blocks": 0, "applied": 0, "rejected": 0})
            batch = batches[-1]
            if batch["time_ns"] != stamp:
                raise ValueError("inclusion blocks at one SDK height must have the same signed time")
            batch["blocks"] += 1
            if applied > 0:
                paid_producers.append((stamp, producer))
            batch["applied"] += applied
            batch["rejected"] += rejected
            if wallets is not None:
                route_rows.append((stamp, matrix))
        if "sdk_window" in data:
            _merge_inclusion_sdk_headers(data["sdk_window"], included, sdk_headers)
    for batch in batches:
        detail = sdk_headers.get(batch["sdk_height"])
        if detail is not None and (detail[:2] != (batch["time_ns"], "FINANCIAL_DAG")
                                   or detail[2] < batch["blocks"]):
            raise ValueError("SDK window does not match the combined DAG blocks")
    return batches, wallets, route_rows, paid_producers, sdk_headers


def _sdk_header_observation(headers, batches, earliest, latest, duration):
    """Diagnose observed cadence without extending proof of paid activity."""
    ordered = sorted(headers.items())
    certain_end = earliest + duration
    possible_end = latest + duration
    certain = [(height, row[0]) for height, row in ordered if latest < row[0] <= certain_end]
    intervals = (right_time - left_time
                 for (left, left_time), (right, right_time) in zip(certain, certain[1:]) if right == left + 1)
    possible_count = sum(earliest < row[0] <= possible_end for _, row in ordered)
    before = max((height for height, row in ordered if row[0] <= earliest), default=None)
    after = min((height for height, row in ordered if row[0] >= possible_end), default=None)
    full_coverage = (before is not None and after is not None
                     and sum(before <= height <= after for height in headers) == after - before + 1)

    paid = [(row["sdk_height"], row["time_ns"]) for row in batches
            if row["applied"] > 0 and latest < row["time_ns"] <= certain_end]
    gap = max(zip(paid, paid[1:]), key=lambda pair: pair[1][1] - pair[0][1], default=None)
    detail = None
    if gap is not None:
        (left, left_time), (right, right_time) = gap
        intervening = [row for height, row in ordered if left < height < right]
        detail = {
            "from_paid_sdk_height": left, "through_paid_sdk_height": right,
            "duration_ns": right_time - left_time,
            "verified_empty_headers": sum(row[1] == "EMPTY" for row in intervening),
            "verified_intervening_headers": len(intervening),
            "unknown_intervening_heights": right - left - 1 - len(intervening),
        }
    return {
        "basis": "CALLER_VERIFIED_SDK_WINDOWS_FROM_INCLUSION_PAGES",
        "distinct_headers": len(headers),
        "headers_certainly_in_window": len(certain),
        "headers_with_uncertain_window_membership": possible_count - len(certain),
        "unknown_heights_between_observed_headers": ordered[-1][0] - ordered[0][0] + 1 - len(headers),
        "covers_all_possible_window_cuts": full_coverage,
        "longest_verified_consecutive_header_interval_ns": max(intervals, default=None),
        "longest_observed_internal_payment_gap": detail,
    }


def _inclusion_route_bounds(wallets, rows, earliest, latest, duration, complete):
    counts = []
    for source, sender in enumerate(wallets):
        for target, recipient in enumerate(wallets):
            if source == target:
                continue
            payments_min = sum(matrix[source][target] for stamp, matrix in rows if latest < stamp <= earliest+duration)
            payments_max = sum(matrix[source][target] for stamp, matrix in rows if earliest < stamp <= latest+duration)
            counts.append({"sender": sender, "recipient": recipient,
                           "applied_min": payments_min, "applied_max": payments_max if complete else None})
    return {"directions": counts, "all_directions_proven": all(direction["applied_min"] > 0 for direction in counts)}


def _paid_producer_bounds(rows, earliest, latest, duration, complete):
    counts = {}
    missing = 0
    for stamp, producer in rows:
        if earliest < stamp <= latest + duration:
            if producer is None:
                missing += 1
                continue
            bounds = counts.setdefault(producer, {"min": 0, "max": 0})
            bounds["max"] += 1
            bounds["min"] += int(latest < stamp <= earliest + duration)
    complete = complete and missing == 0
    if not complete:
        for bounds in counts.values():
            bounds["max"] = None
    return {"paid_blocks_by_key": counts, "complete": complete, "rows_missing_producer_key": missing}


def signed_inclusion_window(
    *, window_seconds: int, start_utc_ns: list[int], start: dict[str, Any], end: dict[str, Any],
    batches: list[dict[str, Any]] | None = None, pages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Count caller-verified DAG positions by their signed SDK inclusion time.

    Supply checkpoints on the same verified lineage and one group per SDK
    height. Optional certified_time_ns belongs to each checkpoint's application
    state. The successor header's timestamp is a different observation.
    Continuous activity requires a paid inclusion in every second and at
    most one second between paid inclusions or the measurement boundaries.
    The paid transaction rate uses only seconds with certified payments.
    """
    if type(window_seconds) is not int or not 1 <= window_seconds <= 3600:
        raise ValueError("window_seconds must be within the finite mining duration")
    if type(start_utc_ns) is not list or len(start_utc_ns) != 2 or (batches is None) == (pages is None):
        raise ValueError("signed inclusions require a two-point UTC bracket and exactly one of batches or pages")
    earliest, latest = (_integer(value, "start_utc_ns") for value in start_utc_ns)
    start_height, start_counts, start_time = _inclusion_checkpoint(start, "start")
    end_height, end_counts, end_time = _inclusion_checkpoint(end, "end")
    if (earliest > latest or start_height > end_height
            or start_time is not None and end_time is not None and (start_time > end_time
                or start_height == end_height and start_time != end_time)):
        raise ValueError("window or checkpoint boundaries are reversed")
    wallets = None
    sdk_headers = {}
    if pages is not None:
        batches, wallets, route_rows, paid_producers, sdk_headers = _inclusion_batches_from_pages(
            pages, start_counts[0], end_height, start, end)
    if type(batches) is not list:
        raise ValueError("inclusion batches must be an array")

    second_ns = 1_000_000_000
    bounds = [{"second": second, "blocks_min": 0, "applied_min": 0, "rejected_min": 0,
               "blocks_max": 0, "applied_max": 0, "rejected_max": 0} for second in range(window_seconds)]
    totals = [0, 0, 0]
    duration_ns = window_seconds * second_ns
    window_min, window_max = [0, 0, 0], [0, 0, 0]
    paid_times = []
    first_time = None
    previous_height, previous_time = start_height - 1, start_time or 0
    names = ("blocks", "applied", "rejected")
    for value in batches:
        fields = {"first_position", "sdk_height", "time_ns", *names}
        batch = _mapping(value, "inclusion batch", fields)
        if fields != batch.keys():
            raise ValueError("inclusion batch requires its position, SDK height, time and counters")
        position = _integer(batch["first_position"], "first_position")
        height = _integer(batch["sdk_height"], "sdk_height")
        stamp = _integer(batch["time_ns"], "time_ns")
        counts = tuple(_integer(batch[key], key, zero=key != "blocks") for key in names)
        if (position != start_counts[0] + totals[0] + 1 or not previous_height < height < end_height
                or stamp <= previous_time or end_time is not None and stamp > end_time):
            raise ValueError("inclusion batches are not consecutive positions in checkpoint order")
        if first_time is None:
            first_time = stamp
        if counts[1] > 0 and earliest < stamp <= latest + duration_ns:
            paid_times.append(stamp)
        previous_height, previous_time = height, stamp
        # Each bin is open at its start and closed at its end. Subtract
        # one nanosecond before assigning an inclusive upper-edge timestamp.
        first = (stamp - latest - 1) // second_ns
        last = (stamp - earliest - 1) // second_ns
        for row in bounds[max(0, first):max(0, min(window_seconds, last + 1))]:
            for key, count in zip(names, counts):
                row[key + "_max"] += count
                if first == last:
                    row[key + "_min"] += count
        for index, count in enumerate(counts):
            totals[index] += count
            if latest < stamp <= earliest + duration_ns:
                window_min[index] += count
            if earliest < stamp <= latest + duration_ns:
                window_max[index] += count

    if tuple(totals) != tuple(after - before for before, after in zip(start_counts, end_counts)):
        raise ValueError("signed inclusions do not reconcile to the checkpoint counters")

    # With no boundary time, earlier or later positions could share the
    # first or last recorded timestamp. Only the strict interior is known.
    covered_from = start_time if start_time is not None else first_time
    covered_through = end_time
    if covered_through is None and first_time is not None:
        covered_through = previous_time - 1

    def longest_gap(start_ns, end_ns):
        previous, longest = start_ns, 0
        for stamp in paid_times:
            if start_ns < stamp < end_ns:
                longest = max(longest, stamp - previous)
                previous = stamp
        return max(longest, end_ns - previous)

    gap_min, gap_max = 0, None
    if covered_from is not None and covered_through is not None:
        # An empty interval inside the covered part of every admissible
        # window is a lower bound on every possible longest gap.
        gap_min = longest_gap(max(latest, covered_from), min(earliest + duration_ns, covered_through))
        if covered_from <= earliest and latest + duration_ns <= covered_through:
            # Under full coverage an empty interval anywhere in the union
            # can overlap an admissible window by up to the window's length.
            gap_max = min(duration_ns, longest_gap(earliest, latest + duration_ns))
    active, stalled, unknown = [], [], []
    fully_covered = 0
    for row in bounds:
        second = row["second"]
        complete = (covered_from is not None and covered_through is not None
                    and earliest + second * second_ns >= covered_from
                    and latest + (second + 1) * second_ns <= covered_through)
        fully_covered += int(complete)
        if not complete:
            row.update(blocks_max=None, applied_max=None, rejected_max=None)
        if row["blocks_min"] > 0 and row["applied_min"] > 0:
            row["activity"] = "CERTAIN_ACTIVITY"
            active.append(second)
        elif complete and (row["blocks_max"] == 0 or row["applied_max"] == 0):
            row["activity"] = "CERTAIN_STALL"
            stalled.append(second)
        else:
            row["activity"] = "UNKNOWN"
            unknown.append(second)

    complete = fully_covered == window_seconds
    active_rate = (Fraction(window_min[1], len(active))
                   if active and complete and not unknown and window_min[1] == window_max[1] else None)
    result = {
        "schema": SCHEMA, "status": "SIGNED_INCLUSION_WINDOW",
        "basis": "CALLER_VERIFIED_CANONICAL_SDK_INCLUSIONS",
        "certified_deltas_between_checkpoints": dict(zip(names, totals)),
        "window_counter_bounds": {
            name: {"min": lower, "max": upper if fully_covered == window_seconds else None}
            for name, lower, upper in zip(names, window_min, window_max)
        },
        "fully_covered_seconds": fully_covered,
        "longest_payment_gap_ns": {"min": gap_min, "max": gap_max},
        "continuous_activity_proven": (fully_covered == len(active) == window_seconds
                                       and gap_max is not None and gap_max <= second_ns),
        "continuous_activity_disproven": bool(stalled) or gap_min > second_ns,
        "certain_activity_seconds": active, "certain_stall_seconds": stalled, "unknown_seconds": unknown,
        "applied_tx_per_active_second": active_rate,
        "per_second_bounds": bounds,
    }
    if pages is not None:
        result["producer_attribution"] = _paid_producer_bounds(paid_producers, earliest, latest, duration_ns, complete)
        if wallets is not None:
            result["payment_routes"] = _inclusion_route_bounds(wallets, route_rows, earliest, latest, duration_ns, complete)
        if sdk_headers:
            result["sdk_header_observation"] = _sdk_header_observation(
                sdk_headers, batches, earliest, latest, duration_ns)
    return result


def _report_cpu_delta(samples, field, saved):
    saved = None if saved is None else _number(saved, field, zero=True)
    series = [row[field] for row in samples if row is not None and row[field] is not None]
    if any(before > after for before, after in zip(series, series[1:])):
        return None
    if samples[0] is None or samples[-1] is None:
        return None
    before, after = samples[0][field], samples[-1][field]
    if before is None or after is None:
        return None
    delta = after - before
    if saved is not None and saved != delta:
        raise ValueError("recorded CPU delta disagrees with its endpoint samples")
    return delta


def _report_role(samples, timestamps, counters, queue_finish):
    fresh = nonfresh = missing = active = changed = unchanged = longest_gap = gap = 0
    longest_span = Fraction(0)
    first_complete = unchanged_from = None
    for second, row in enumerate(samples):
        if row is None:
            missing += 1
        else:
            active += int(row["worker_active"] is True)
            nonfresh += int(row["fresh_certificate"] is False)
        if row is not None and row["wait"] == "APPROVED_ACCOUNT_QUEUE_COMPLETE" and first_complete is None:
            first_complete = second
        trusted = row is not None and row["fresh_certificate"] is True
        fresh += int(trusted)
        gap = 0 if trusted else gap + 1
        longest_gap = max(longest_gap, gap)
        previous = samples[second - 1] if second > 0 else None
        if (not trusted or previous is None or not previous["fresh_certificate"]
                or row["payments"] is None or previous["payments"] is None
                or row["payments"] < previous["payments"]):
            unchanged_from = None
        elif row["payments"] > previous["payments"]:
            changed += 1
            unchanged_from = None
        else:
            unchanged += 1
            if unchanged_from is None:
                unchanged_from = timestamps[second - 1]
            longest_span = max(longest_span, Fraction(timestamps[second] - unchanged_from, 10**9))
    return {
        "samples": len(samples) - missing,
        "fresh_certificate_samples": fresh,
        "present_without_fresh_certificate_samples": nonfresh,
        "freshness_unobserved_samples": len(samples) - fresh - nonfresh,
        "missing_samples": missing,
        "longest_run_without_fresh_certificate_samples": longest_gap,
        "worker_active_samples": active,
        "payment_counter_advanced_intervals": changed,
        "payment_counter_unchanged_intervals": unchanged,
        "payment_counter_unobserved_intervals": len(samples) - 1 - changed - unchanged,
        "longest_unchanged_sample_span_seconds": longest_span if unchanged else None,
        "first_queue_complete_sample_second": first_complete,
        "recorded_queue_finish_seconds": queue_finish,
        "outer_cpu_seconds": _report_cpu_delta(samples, "outer_cpu_s", counters.get("outer_cpu_s")),
        "native_job_cpu_seconds": _report_cpu_delta(samples, "native_cpu_s", counters.get("native_cpu_s")),
    }


def _report_gpu_window(window, duration, start_ns, clock_uncertainty):
    fields = {"schema", "provider", "metric", "planned_start_unix_ns", "duration_seconds",
              "alignment_tolerance_ns", "intervals"}
    window = _mapping(window, "recorded GPU window", fields | {"process_group_basis"})
    if (not fields <= window.keys() or window["schema"] != "gg.local.windows-gpu-window.v1"
            or window["provider"] != "Windows WDDM GPU Engine PDH raw utilization counter"
            or window["metric"] != "BUSIEST_HARDWARE_ENGINE_PER_SCOPE"):
        raise ValueError("unsupported physical GPU window")
    planned = _integer(window["planned_start_unix_ns"], "planned GPU start")
    tolerance = _integer(window["alignment_tolerance_ns"], "GPU alignment tolerance")
    intervals = window["intervals"]
    if (window["duration_seconds"] != duration or tolerance != _FIVE_NODE_ALIGNMENT_NS
            or abs(planned - start_ns) > clock_uncertainty or type(intervals) is not list
            or len(intervals) != duration):
        raise ValueError("physical GPU window disagrees with the five-node trial")

    def endpoint(row, prefix):
        stamp, uncertainty = row[prefix + "_unix_ns"], row[prefix + "_uncertainty_ns"]
        if stamp is None and uncertainty is None:
            return None
        return _integer(stamp, "GPU timestamp"), _integer(uncertainty, "GPU timestamp uncertainty", zero=True)

    row_fields = {"second", "aligned_to_schedule", "physical_busy_percent", "process_group_busy_percent",
                  "from_unix_ns", "through_unix_ns", "from_uncertainty_ns", "through_uncertainty_ns"}
    sums = {scope: [0, 0, Fraction(0)] for scope in ("physical", "cohort", *_FIVE_NODE_ROLES)}
    aligned_seconds = 0
    previous_end = last_timestamp = None
    group_set = None
    for second, value in enumerate(intervals):
        row = _mapping(value, "GPU interval", row_fields | {"cohort_busy_percent"})
        if not row_fields <= row.keys() or _integer(row["second"], "GPU second", zero=True) != second:
            raise ValueError("GPU intervals are missing, duplicated or out of order")
        first, last = endpoint(row, "from"), endpoint(row, "through")
        if (second and first != previous_end
                or last is not None and last_timestamp is not None and last[0] <= last_timestamp):
            raise ValueError("GPU interval timestamps are not consecutive and increasing")
        previous_end = last
        if last is not None:
            last_timestamp = last[0]
        native_alignment = (first is not None and last is not None and last[0] > first[0]
            and abs(first[0] - (planned + second * 10**9)) + first[1] <= tolerance
            and abs(last[0] - (planned + (second + 1) * 10**9)) + last[1] <= tolerance)
        if _boolean(row["aligned_to_schedule"], "GPU alignment") != native_alignment:
            raise ValueError("recorded GPU alignment disagrees with its endpoints")
        aligned = native_alignment and max(first[1] + abs(first[0] - (start_ns + second * 10**9)),
            last[1] + abs(last[0] - (start_ns + (second + 1) * 10**9))) + clock_uncertainty <= tolerance
        aligned_seconds += int(aligned)
        groups = _mapping(row["process_group_busy_percent"], "GPU process groups", set(_FIVE_NODE_ROLES))
        if group_set is None:
            group_set = set(groups)
        if not group_set or set(groups) != group_set:
            raise ValueError("recorded GPU process groups changed during the trial")
        physical = row["physical_busy_percent"]
        physical = _number(physical, "recorded physical GPU utilization", zero=True) if physical is not None else None
        cohort = row.get("cohort_busy_percent")
        cohort = _number(cohort, "recorded cohort GPU utilization", zero=True) if cohort is not None else None
        for scope, value in {"physical": physical, "cohort": cohort, **groups}.items():
            if value is None:
                continue
            percent = _number(value, "recorded GPU utilization", zero=True)
            if (percent > 100 or physical is not None and percent > physical
                    or scope in groups and cohort is not None and percent > cohort
                    or first is None or last is None or last[0] <= first[0]):
                raise ValueError("recorded GPU utilization lacks valid measured endpoints")
            if aligned:
                elapsed = last[0] - first[0]
                sums[scope][0] += 1
                sums[scope][1] += elapsed
                sums[scope][2] += percent * elapsed
    measurements = {scope: {"measured_seconds": count, "mean_percent": total / elapsed if elapsed else None}
                    for scope, (count, elapsed, total) in sums.items()}
    result = {"aligned_seconds": aligned_seconds, "physical": measurements.pop("physical"),
              "cohort": measurements.pop("cohort"),
              "by_role": measurements, "recorded_scope_roles": sorted(group_set)}
    if "process_group_basis" in window:
        basis = _mapping(window["process_group_basis"], "GPU process group basis", group_set)
        if (basis.keys() != group_set
                or any(value not in ("DIRECT_OPENCL_WORKER", "FIXED_PIDS") for value in basis.values())):
            raise ValueError("GPU process group basis must identify each measured scope")
        result["process_group_basis"] = basis
    return result


def _report_disjoint_cpu_sources(report):
    if "cpu_sources_by_role" not in report:
        return False
    sources = _mapping(report["cpu_sources_by_role"], "CPU accounting sources", set(_FIVE_NODE_ROLES))
    identities = []
    for role_sources in sources.values():
        scopes = _mapping(role_sources, "role CPU accounting sources", {"outer", "native_job"})
        if scopes.keys() != {"outer", "native_job"}:
            raise ValueError("each role requires its outer process and native job CPU identities")
        for source in scopes.values():
            if type(source) is not str or not 1 <= len(source.strip()) <= 128:
                raise ValueError("invalid CPU accounting source identity")
            identities.append(source.strip().casefold())
    return len(set(identities)) == len(identities) == 2 * len(_FIVE_NODE_ROLES)


def _report_same_window(report, duration, start_ns, uncertainty, timestamps, samples, cpu, gpu):
    fields = {"start", "end", "pages", "wallets_by_role"}
    archive = _mapping(report["signed_inclusion"], "same-window signed inclusion", fields)
    if archive.keys() != fields:
        raise ValueError("same-window evidence requires both checkpoints, retained pages and wallet roles")
    wallets = _mapping(archive["wallets_by_role"], "verified wallet roles", set(_FIVE_NODE_ROLES))
    if (wallets.keys() != set(_FIVE_NODE_ROLES)
            or any(type(key) is not str or not _HASH.fullmatch(key) for key in wallets.values())
            or len(set(wallets.values())) != len(_FIVE_NODE_ROLES)):
        raise ValueError("same-window evidence requires five distinct verified wallet keys")
    ordered_wallets = [wallets[role] for role in _FIVE_NODE_ROLES]
    roles_by_wallet = {key: role for role, key in wallets.items()}
    identity_fields = {"certificate_height", "certified_time_ns", *_CHECKPOINT_IDENTITY, *_CERTIFIED_COUNTERS}
    start, end = (_mapping(archive[key], "same-window " + key + " checkpoint", identity_fields)
                  for key in ("start", "end"))
    for checkpoint in (start, end):
        if (checkpoint.keys() != identity_fields
                or any(type(checkpoint[key]) is not str or not _HASH.fullmatch(checkpoint[key])
                       for key in _CHECKPOINT_IDENTITY)):
            raise ValueError("same-window checkpoints require their application time and certificate identity")
    same_height = (_integer(start["certificate_height"], "start certificate") ==
                   _integer(end["certificate_height"], "end certificate"))
    if same_height != (start["certificate_hash"] == end["certificate_hash"]):
        raise ValueError("same-window checkpoint certificate identities disagree with their heights")
    pages = archive["pages"]
    if (type(pages) is not list
            or any(type(page) is not dict or page.get("route_wallets") != ordered_wallets for page in pages)):
        raise ValueError("retained route evidence does not match the five verified wallet roles")
    monotonic_start = _integer(report.get("monotonic_start_ns"), "five-node monotonic start", zero=True)
    if uncertainty >= start_ns:
        raise ValueError("clock calibration does not enclose a positive UTC start")

    one_second = 10**9
    bracket = [start_ns - uncertainty, start_ns + uncertainty]
    included = signed_inclusion_window(window_seconds=duration, start_utc_ns=bracket,
                                       start=start, end=end, pages=pages)
    archive_complete = included["fully_covered_seconds"] == duration
    routes = included.get("payment_routes") or _inclusion_route_bounds(
        ordered_wallets, (), *bracket, duration * one_second, archive_complete)
    directions = [{"sender_role": roles_by_wallet[row["sender"]],
                   "recipient_role": roles_by_wallet[row["recipient"]],
                   "applied_min": row["applied_min"], "applied_max": row["applied_max"]}
                  for row in routes["directions"]]
    included["payment_routes"] = {"directions": directions,
                                  "proven_direction_count": sum(row["applied_min"] > 0 for row in directions),
                                  "all_20_directions_proven": routes["all_directions_proven"]}

    aligned = [stamp is not None and
               abs(stamp - (monotonic_start + second * one_second)) + uncertainty <= _FIVE_NODE_ALIGNMENT_NS
               for second, stamp in enumerate(timestamps)]
    endpoints_aligned = aligned[0] and aligned[-1]
    disjoint_sources = cpu["distinct_recorded_sources"]
    cpu_totals = {field: cpu[field] if endpoints_aligned and disjoint_sources else None
                  for field in ("outer_cpu_seconds", "native_job_cpu_seconds",
                                "combined_percent_of_logical_machine")}
    gpu_seconds = gpu["physical"]["measured_seconds"] if gpu is not None else 0
    gpu_workers = [role for role, basis in (gpu or {}).get("process_group_basis", {}).items()
                   if basis == "DIRECT_OPENCL_WORKER" and gpu["by_role"][role]["mean_percent"] is not None
                   and gpu["by_role"][role]["mean_percent"] > 0]
    missing_by_second = []
    fresh_by_role = dict.fromkeys(_FIVE_NODE_ROLES, 0)
    for second, on_time in enumerate(aligned):
        missing = []
        for role, rows in samples.items():
            row = rows[second]
            if on_time and row is not None and row["fresh_certificate"] is True:
                fresh_by_role[role] += 1
            else:
                missing.append(role)
        if missing:
            missing_by_second.append({"second": second, "roles": missing})
    return {
        "start_utc_ns": bracket,
        "signed_inclusion": included,
        "cpu": {"basis": "CALLER_RECORDED_DISJOINT_OUTER_PUBLISHERS_AND_NATIVE_WINDOWS_JOBS",
                "endpoints_aligned": endpoints_aligned, "distinct_recorded_sources": disjoint_sources,
                "endpoint_span_seconds": cpu["endpoint_span_seconds"] if endpoints_aligned else None,
                **cpu_totals},
        "physical_gpu_measured_seconds": gpu_seconds,
        "cohort_gpu_measured_seconds": gpu["cohort"]["measured_seconds"] if gpu is not None else 0,
        "direct_opencl_worker_roles_with_measured_activity": sorted(gpu_workers),
        "aligned_fresh_certificate_samples_by_role": fresh_by_role,
        "five_node_observation_coverage": {
            "complete": not missing_by_second,
            "required_sample_points": duration + 1,
            "sample_points_with_all_five": duration + 1 - len(missing_by_second),
            "missing_or_unaligned_by_second": missing_by_second,
        },
        "complete_archive_and_resource_coverage": (archive_complete and gpu_seconds == duration
            and cpu_totals["combined_percent_of_logical_machine"] is not None),
    }


def recorded_five_node_report(report: Any) -> dict[str, Any]:
    """Summarize a saved observation report without reopening nodes or certificates."""
    if not isinstance(report, dict) or report.get("schema") != _FIVE_NODE_SCHEMA:
        raise ValueError("unsupported five-node report schema")
    duration = _integer(report.get("duration_s"), "report duration")
    processors = _integer(report.get("cpu_logical_processors"), "logical processor count")
    series = report.get("samples")
    if duration != 120 or processors > 65536 or type(series) is not list or not 1 <= len(series) <= duration + 1:
        raise ValueError("invalid five-node report dimensions")
    allowed_roles = set(_FIVE_NODE_ROLES)
    role_fields = {"fresh_certificate", "certificate", "certified_time_ns", "blocks", "payments", "rejected",
                   "worker_active", "wait", "error", "compute", "worker_slot", "outer_cpu_s", "native_cpu_s",
                   "gpu_kernel_ns", "gpu_profiled_batches"}
    samples = {role: [None] * (duration + 1) for role in _FIVE_NODE_ROLES}
    timestamps = [None] * (duration + 1)
    last_second, last_time = -1, -1
    for observation in series:
        observation = _mapping(observation, "report sample", {"second", "sample_monotonic_ns", "roles"})
        second = _integer(observation.get("second"), "sample second", zero=True)
        stamp = _integer(observation.get("sample_monotonic_ns"), "sample monotonic time", zero=True)
        if not last_second < second <= duration or not last_time < stamp <= 2**63 - 1:
            raise ValueError("report samples are duplicated, out of order or outside the window")
        timestamps[second] = last_time = stamp
        last_second = second
        for role, row in _mapping(observation.get("roles"), "sample roles", allowed_roles).items():
            if row is None:
                continue
            row = _mapping(row, "role sample", role_fields)
            for field in ("payments", "outer_cpu_s", "native_cpu_s"):
                value = row.get(field)
                parse = _integer if field == "payments" else _number
                row[field] = None if value is None else parse(value, field, zero=True)
            for field in ("fresh_certificate", "worker_active"):
                row[field] = _boolean(row[field], field) if row.get(field) is not None else None
            row["wait"] = row.get("wait")
            samples[role][second] = row

    resource_deltas = _mapping(report.get("resource_deltas", {}), "reported resource deltas", allowed_roles)
    context = _mapping(report.get("results_context", {}), "report result context", {
        "measurement_window_seconds", "finite_worker_timeout_seconds", "actual_queue_end_seconds",
        "post_window_observed_by_all_five", "nodes_connected_and_workers_inactive_after_run",
        "cpu_native_sampler_correction",
    })
    if context.get("measurement_window_seconds") is not None and _integer(context["measurement_window_seconds"], "declared measurement window") != duration:
        raise ValueError("recorded measurement windows disagree")
    queue = _mapping(context.get("actual_queue_end_seconds", {}), "recorded queue finishes", allowed_roles - {"E"})
    roles = {}
    for role in _FIVE_NODE_ROLES:
        finish = _number(queue[role], "recorded queue finish", zero=True) if role in queue else None
        counters = _mapping(resource_deltas.get(role, {}), "recorded resource deltas", {
            "outer_cpu_s", "native_cpu_s", "gpu_kernel_ns", "gpu_profiled_batches",
        })
        roles[role] = _report_role(samples[role], timestamps, counters, finish)

    elapsed = None
    if timestamps[0] is not None and timestamps[-1] is not None:
        elapsed = Fraction(timestamps[-1] - timestamps[0], 10**9)
        if report.get("resource_sample_elapsed_s") is not None and _number(report["resource_sample_elapsed_s"], "resource elapsed") != elapsed:
            raise ValueError("recorded resource elapsed disagrees with endpoint samples")
    profiles = _mapping(report.get("profiles", {}), "recorded source profiles", allowed_roles)
    if any(type(profile) is not str or not 1 <= len(profile.strip()) <= 128 for profile in profiles.values()):
        raise ValueError("invalid recorded source profile")
    distinct_roles = len(profiles) == len(roles) and len({profile.strip().casefold() for profile in profiles.values()}) == len(roles)
    distinct_sources = _report_disjoint_cpu_sources(report)
    cpu = {"logical_processors": processors, "endpoint_span_seconds": elapsed, "distinct_recorded_roles": distinct_roles,
           "distinct_recorded_sources": distinct_sources}
    for scope in ("outer", "native_job"):
        field = scope + "_cpu_seconds"
        measured = [role[field] for role in roles.values() if role[field] is not None]
        cpu[scope + "_roles_measured"] = len(measured)
        total = sum(measured) if distinct_roles and distinct_sources and len(measured) == len(roles) else None
        cpu[field] = total
        cpu[scope + "_percent_of_logical_machine"] = 100 * total / (processors * elapsed) if total is not None and elapsed else None
    outer, native = cpu["outer_cpu_seconds"], cpu["native_job_cpu_seconds"]
    cpu["combined_percent_of_logical_machine"] = (
        100 * (outer + native) / (processors * elapsed) if outer is not None and native is not None and elapsed else None
    )

    proof_fields = {"basis", "blocks", "applied", "rejected", "creator_blocks", "confirmed_directions",
                    "unclassified_applied", "exact_receipt", "worker_start_windows", "counter_increased_seconds",
                    "counter_unchanged_seconds", "longest_unchanged_sample_span_seconds", "local_sdk_original_sources",
                    "continuity_limit"}
    proof = _mapping(report.get("proof", {}), "recorded proof summary", proof_fields)
    recorded = {field: _integer(proof[field], field, zero=True) if proof.get(field) is not None else None
                for field in ("blocks", "applied", "rejected")}
    creators = _mapping(proof.get("creator_blocks", {}), "recorded creator counts", allowed_roles - {"E"})
    creators = {role: _integer(count, "creator count", zero=True) for role, count in creators.items()}
    directions = _mapping(proof.get("confirmed_directions", {}), "recorded payment directions", {
        first + "->" + second for first in _FIVE_NODE_ROLES for second in _FIVE_NODE_ROLES if first != second
    })
    directions = [_integer(count, "direction count", zero=True) for count in directions.values()]
    if recorded["blocks"] is not None and sum(creators.values()) > recorded["blocks"]:
        raise ValueError("recorded creator counts exceed the block total")
    if recorded["applied"] is not None and sum(directions) > recorded["applied"]:
        raise ValueError("recorded direction counts exceed the applied payment total")
    recorded["creator_blocks"] = creators
    recorded["directions_with_applied_payments"] = sum(count > 0 for count in directions) if "confirmed_directions" in proof else None
    gpu_count = report.get("physical_gpu_samples")
    gpu_mean = report.get("physical_gpu_mean_percent")
    if gpu_count is not None:
        gpu_count = _integer(gpu_count, "recorded physical GPU samples", zero=True)
    if gpu_mean is not None:
        gpu_mean = _number(gpu_mean, "recorded physical GPU percent", zero=True)
        if gpu_mean > 100 or not gpu_count:
            raise ValueError("recorded physical GPU percent requires valid samples")
    result = {
        "schema": SCHEMA, "status": "RECORDED_FIVE_NODE_OBSERVATIONS", "source_schema": _FIVE_NODE_SCHEMA,
        "duration_seconds": duration, "roles": roles, "cpu": cpu, "recorded_proof_summary": recorded,
        "counter_basis": "ADJACENT_FRESH_OBSERVATION_SAMPLES",
        "cpu_basis": ("DISJOINT_RECORDED_OUTER_PUBLISHERS_AND_NATIVE_WINDOWS_JOBS" if distinct_sources
                      else "PER_ROLE_COUNTERS_WITHOUT_DISJOINT_SOURCE_EVIDENCE"),
        "recorded_physical_gpu": {"mean_percent": gpu_mean, "samples": gpu_count},
    }
    if "gpu_window" in report or "signed_inclusion" in report:
        start_ns = _integer(report.get("utc_start_ns"), "five-node UTC start")
        uncertainty = _integer(report.get("clock_calibration_uncertainty_ns"), "five-node UTC uncertainty", zero=True)
        if "gpu_window" in report:
            result["recorded_gpu_window"] = _report_gpu_window(report["gpu_window"], duration, start_ns, uncertainty)
        if "signed_inclusion" in report:
            result["same_window_evidence"] = _report_same_window(
                report, duration, start_ns, uncertainty, timestamps, samples, cpu, result.get("recorded_gpu_window"))
    return result


def examples() -> dict[str, Any]:
    """Small, deterministic examples, without machine or network measurement."""
    classical = wire_budget(blocks_per_second=100, transactions_per_block=1000,
                            payload_bytes=256, signature_bytes=64)
    hybrid = wire_budget(blocks_per_second=100, transactions_per_block=1000,
                         payload_bytes=256, signature_bytes=64 + ML_DSA_PARAMETERS["ML-DSA-65"]["signature_bytes"],
                         public_key_bytes=ML_DSA_PARAMETERS["ML-DSA-65"]["public_key_bytes"],
                         cached_key_count=1)
    return {
        "schema": SCHEMA, "status": "ANALYTICAL_EXAMPLES_NOT_BENCHMARKS",
        "300_blocks_1000_tx_250_bytes": wire_budget(
            blocks_per_second=300, transactions_per_block=1000, payload_bytes=186, signature_bytes=64),
        "3000_blocks_1000_tx_250_bytes": wire_budget(
            blocks_per_second=3000, transactions_per_block=1000, payload_bytes=186, signature_bytes=64),
        "100k_classical_transactions": classical, "100k_hybrid_ml_dsa_65_transactions": hybrid,
        "one_Gib_per_second_bytes": link_bytes_per_second(1, "Gib/s"),
        "one_GiB_per_second_bytes": link_bytes_per_second(1, "GiB/s"),
        "eleven_peers_latest_hub": peer_polling_cost(
            request_bytes=64, response_bytes=1024, peers=11, shared_latest_hub=True),
        "six_Gbit_capacity_example": capacity_bounds(
            transactions_per_block=1000, payload_bytes=186, signature_bytes=64,
            link={"value": 6, "unit": "Gbit/s"}, utilization="4/5",
            cpu_verify={"p95_nanoseconds": 10000, "workers": 8},
            storage={"bytes_per_second": 10**9, "write_amplification": 2},
            memory={"budget_bytes": 300 * 1024**2, "reserved_bytes": 100 * 1024**2,
                    "window_seconds": 2, "overhead_factor": 2}),
    }


_OPERATIONS = {
    "wire_budget": wire_budget, "retained_buffer": retained_buffer,
    "checkpoint_batch_cost": checkpoint_batch_cost, "peer_polling_cost": peer_polling_cost,
    "comparison_eligibility": comparison_eligibility, "capacity_bounds": capacity_bounds,
    "link_bytes_per_second": link_bytes_per_second,
    "certified_observation_window": certified_observation_window,
    "signed_inclusion_window": signed_inclusion_window,
}


def run_request(request: Any) -> Any:
    """Execute an explicit pure calculation; a bare object means capacity_bounds."""
    if not isinstance(request, dict) or not all(isinstance(k, str) for k in request):
        raise ValueError("request must be an object")
    if "operation" in request:
        if set(request) != {"operation", "parameters"}:
            raise ValueError("request requires only operation and parameters")
        operation, parameters = request["operation"], request["parameters"]
    else:
        operation, parameters = "capacity_bounds", request
    if not isinstance(operation, str) or operation not in _OPERATIONS:
        raise ValueError("unsupported calculation operation")
    if not isinstance(parameters, dict) or not all(isinstance(k, str) for k in parameters):
        raise ValueError("parameters must be an object")
    try:
        return _OPERATIONS[operation](**parameters)
    except (KeyError, TypeError) as error:
        raise ValueError("calculation has missing or invalid parameter fields") from error


def _json_ready(value: Any) -> Any:
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, Mapping):
        return {key: _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    return value


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON objects must not contain duplicate fields")
        result[key] = value
    return result


def _reject_inexact_json(_: str) -> Any:
    raise ValueError("JSON numbers must be integers; use rational strings for exact fractions")


def _recorded_decimal(value: str) -> Fraction:
    if not _RECORDED_DECIMAL.fullmatch(value):
        raise ValueError("recorded decimal is outside the report format")
    return Fraction(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true", help="print exact JSON (the default); no input means examples")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--input", metavar="PATH", help="read a custom JSON plan; '-' reads stdin; maximum 64 KiB")
    inputs.add_argument("--five-node-report", metavar="PATH",
                        help="summarize a saved five-node 120-second report; '-' reads stdin; maximum 1 MiB")
    args = parser.parse_args(argv)
    report_mode = args.five_node_report is not None
    path = args.five_node_report if report_mode else args.input
    limit = MAX_FIVE_NODE_REPORT_BYTES if report_mode else MAX_INPUT_BYTES
    try:
        if path is None:
            result = examples()
        else:
            if path == "-":
                raw = sys.stdin.buffer.read(limit + 1)
            else:
                with open(path, "rb") as stream:
                    raw = stream.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("JSON input exceeds the 1 MiB report budget" if report_mode
                                 else "JSON input exceeds the 64 KiB calculation budget")
            try:
                request = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                                     parse_float=_recorded_decimal if report_mode else _reject_inexact_json,
                                     parse_constant=_reject_inexact_json)
            except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
                raise ValueError("input must be bounded valid UTF-8 JSON") from error
            result = recorded_five_node_report(request) if report_mode else run_request(request)
        print(json.dumps(_json_ready(result), sort_keys=True, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, RecursionError) as error:
        message = "requested JSON input could not be read" if isinstance(error, OSError) else str(error)
        print(json.dumps({"schema": SCHEMA, "status": "INVALID_INPUT", "error": message}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
