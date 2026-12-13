"""Visual information-flow graph for the NODES workspace tab.

This is the unfinished machine-graph, given a Geometry Nodes-style editor.
Blocks are agents/streams. Ports sit on block edges. Wires are machine-graph
edges. Changing a wire or a block parameter changes that stream. It does not
spawn a second agent brain.
"""

from __future__ import annotations

from typing import Any
import copy
import math

from backend import machine_graph as G
from backend import thought_desk


SCHEMA = "gg.node-flow.v1"
STREAM_SCHEMA = "gg.flow.stream.v1"
SEMANTIC = "flow.stream"
KIND_PARAM = {
    "INTENT": {"gain": 1.0, "mix": 1.0, "loops": 1.0},
    "RISK": {"gain": 1.0, "mix": 1.0, "loops": 1.0},
    "EVIDENCE": {"gain": 0.8, "mix": 1.0, "loops": 1.0},
    "CRITIC": {"gain": 1.0, "mix": 1.0, "loops": 1.0},
    "BUILDER": {"gain": 1.0, "mix": 1.0, "loops": 1.0},
    "FRONT_MAN": {"gain": 1.0, "mix": 1.0, "loops": 2.0},
    "CHAT": {"gain": 1.0, "mix": 1.0, "loops": 1.0},
    "MEMORY": {"gain": 0.6, "mix": 1.0, "loops": 1.0},
}

_GRAPH: G.MachineGraph | None = None
_LAYOUT: dict[str, dict[str, Any]] = {}


def _port(port_id: str, direction: str, max_connections: int = 8) -> G.PortSpec:
    return G.PortSpec(
        port_id=port_id,
        direction=direction,
        schema_id=STREAM_SCHEMA,
        semantic_id=SEMANTIC,
        channel_class="DATA",
        semantics="information stream",
        authority_contract="NONE",
        max_connections=max_connections,
    )


def _node(node_id: str, inputs: tuple[str, ...], outputs: tuple[str, ...]) -> G.NodeSpec:
    from dataclasses import replace
    requirements = {("EVIDENCE", "in_mem"): "EXACT_RETAINED_CITATION",
        ("CRITIC", "in_plan"): "EXACT_CLAIM_REVIEW",
        ("FRONT_MAN", "in_evidence"): "EXACT_RETAINED_CITATION",
        ("FRONT_MAN", "in_critic"): "EXACT_CLAIM_REVIEW"}
    ports = tuple(replace(_port(name, G.INPUT), information_requirement=requirements.get((node_id,name),"")) for name in inputs) + tuple(
        _port(name, G.OUTPUT) for name in outputs
    )
    return G.NodeSpec(
        node_id=node_id,
        implementation_id="flow." + node_id.lower(),
        contract_version="v1",
        state_owner="SELF",
        ports=ports,
        authority_contract="NONE",
        enabled=True,
    )


def _edge(edge_id: str, source: str, source_port: str, target: str, target_port: str) -> G.EdgeSpec:
    return G.EdgeSpec(
        edge_id=edge_id,
        from_node_id=source,
        from_port_id=source_port,
        to_node_id=target,
        to_port_id=target_port,
        enabled=True,
    )


def default_graph() -> G.MachineGraph:
    nodes = (
        _node("INTENT", (), ("out",)),
        _node("RISK", (), ("out",)),
        _node("MEMORY", (), ("out",)),
        _node("EVIDENCE", ("in_mem",), ("out",)),
        _node("CRITIC", ("in_plan",), ("out",)),
        _node("BUILDER", ("in_ask",), ("out",)),
        _node(
            "FRONT_MAN",
            ("in_intent", "in_risk", "in_evidence", "in_critic", "in_builder"),
            ("out",),
        ),
        _node("CHAT", ("in",), ("out",)),
    )
    edges = (
        _edge("wire-intent-fm", "INTENT", "out", "FRONT_MAN", "in_intent"),
        _edge("wire-risk-fm", "RISK", "out", "FRONT_MAN", "in_risk"),
        _edge("wire-mem-ev", "MEMORY", "out", "EVIDENCE", "in_mem"),
        _edge("wire-ev-fm", "EVIDENCE", "out", "FRONT_MAN", "in_evidence"),
        _edge("wire-intent-builder", "INTENT", "out", "BUILDER", "in_ask"),
        _edge("wire-builder-critic", "BUILDER", "out", "CRITIC", "in_plan"),
        _edge("wire-critic-fm", "CRITIC", "out", "FRONT_MAN", "in_critic"),
        _edge("wire-builder-fm", "BUILDER", "out", "FRONT_MAN", "in_builder"),
        _edge("wire-fm-chat", "FRONT_MAN", "out", "CHAT", "in"),
    )
    return G.MachineGraph(nodes=nodes, edges=edges)


def default_layout() -> dict[str, dict[str, Any]]:
    places = {
        "INTENT": (40, 40),
        "RISK": (40, 180),
        "MEMORY": (40, 320),
        "EVIDENCE": (260, 320),
        "BUILDER": (260, 40),
        "CRITIC": (260, 180),
        "FRONT_MAN": (500, 160),
        "CHAT": (740, 160),
    }
    out: dict[str, dict[str, Any]] = {}
    for node_id, (x, y) in places.items():
        params = dict(KIND_PARAM.get(node_id, {"gain": 1.0, "mix": 1.0, "loops": 1.0}))
        out[node_id] = {"x": x, "y": y, "params": params}
    return out


def reset() -> None:
    global _GRAPH, _LAYOUT
    _GRAPH = default_graph()
    _LAYOUT = default_layout()


def graph() -> G.MachineGraph:
    global _GRAPH
    if _GRAPH is None:
        reset()
    assert _GRAPH is not None
    return _GRAPH


def layout() -> dict[str, dict[str, Any]]:
    if not _LAYOUT:
        reset()
    return _LAYOUT


def _finite(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return number


def capture_inputs() -> dict[str, Any]:
    """Freeze visualization baselines and the sole local metric once per read.

    A density measurement is a metric, never the source facts or evidence of
    quality. Its digest identifies this observation, not a memory-store revision.
    """
    bases = {"INTENT": 0.70, "RISK": 0.55, "MEMORY": 0.40,
             "EVIDENCE": 0.45, "CRITIC": 0.60, "BUILDER": 0.65,
             "FRONT_MAN": 0.0, "CHAT": 0.0}
    sources = {key: {"kind": "VISUALIZATION_BASELINE", "source": "built-in baseline",
                     "evidence_available": False, "source_revision": None}
               for key in bases}
    try:
        from backend.long_memory import density as memory_density
        fill = memory_density(read_only=True)
        if type(fill) not in (int, float) or not math.isfinite(fill) or not 0 <= fill <= 1:
            raise ValueError("MEMORY_METRIC_INVALID")
        if fill > 0:
            bases["MEMORY"] = round(0.40 + 0.40 * fill, 4)
        sources["MEMORY"] = {"kind": "LOCAL_METRIC", "source": "long_memory.density",
                             "evidence_available": False, "source_revision": None,
                             "metric": fill, "metric_state": "OBSERVED"}
    except Exception:
        sources["MEMORY"]["metric_state"] = "UNAVAILABLE_BASELINE_USED"
    result = {"schema": "gg.node-flow.inputs.v1", "bases": bases, "sources": sources}
    result["input_revision"] = G.digest_json(result)
    return result


def _frozen_inputs(value: dict[str, Any] | None) -> dict[str, Any]:
    data = copy.deepcopy(capture_inputs() if value is None else value)
    if (type(data) is not dict or set(data) != {"schema", "bases", "sources", "input_revision"}
            or data.get("schema") != "gg.node-flow.inputs.v1"
            or type(data.get("bases")) is not dict or type(data.get("sources")) is not dict
            or len(data["bases"]) > G.MAX_NODES or set(data["bases"]) != set(data["sources"])):
        raise G.MachineGraphError("INPUT_SNAPSHOT_INVALID")
    if any(type(number) not in (int, float) or not math.isfinite(number) or not 0 <= number <= 2
           for number in data["bases"].values()):
        raise G.MachineGraphError("INPUT_VALUE_INVALID")
    for source in data["sources"].values():
        if (type(source) is not dict or source.get("kind") not in {"VISUALIZATION_BASELINE", "LOCAL_METRIC"}
                or source.get("evidence_available") is not False or source.get("source_revision") is not None
                or type(source.get("source")) is not str or len(source["source"]) > 256):
            raise G.MachineGraphError("INPUT_SOURCE_INVALID")
    expected = G.digest_json({key: val for key, val in data.items() if key != "input_revision"})
    if data["input_revision"] != expected:
        raise G.MachineGraphError("INPUT_REVISION_MISMATCH")
    return data


def _parameters(node_id: str) -> dict[str, float]:
    raw = (layout().get(node_id) or {}).get("params") or {}
    return {"gain": max(0.0, min(2.0, _finite(raw.get("gain"), 1.0))),
            "mix": max(0.0, min(1.0, _finite(raw.get("mix"), 1.0))),
            "loops": max(1.0, min(3.0, _finite(raw.get("loops"), 2.0)))}


def configuration_revision(flow: G.MachineGraph | None = None) -> str:
    current = flow or graph()
    return G.digest_json({"graph": current.as_dict(),
                          "parameters": {node.node_id: _parameters(node.node_id) for node in current.nodes},
                          "implementation": "gg.node-flow.eval.v2"})


def evaluate(flow: G.MachineGraph | None = None, *, frozen_inputs=None) -> dict[str, Any]:
    current = flow or graph()
    current.validate()
    frozen = _frozen_inputs(frozen_inputs)
    nodes = {node.node_id: node for node in current.nodes}
    incoming = {key: [] for key in nodes}
    for edge in sorted(current.edges, key=lambda row: row.edge_id):
        if edge.enabled:
            incoming[edge.to_node_id].append(edge)
    values, traces = {}, {}

    def value_of(node_id, stack):
        if node_id in values:
            return values[node_id]
        if node_id in stack:
            raise G.MachineGraphError("SIGNAL_CYCLE_UNRESOLVED")
        node = nodes[node_id]
        params = _parameters(node_id)
        base = frozen["bases"].get(node_id, 0.5)
        feeds, parts = incoming[node_id], []
        if node.enabled:
            for edge in feeds:
                parts.append(value_of(edge.from_node_id, stack | {node_id}))
        formula, weights = "BASELINE * gain", []
        if not node.enabled:
            signal, formula = 0.0, "DISABLED"
        elif node_id == "FRONT_MAN" and len(parts) >= 2:
            mean = sum(parts) / len(parts)
            signal = sum(abs(item - mean) for item in parts) / len(parts) * params["loops"]
            formula = "mean(abs(input - mean(inputs))) * loops * gain"
        elif parts:
            signal = (1 - params["mix"]) * base + params["mix"] * sum(parts) / len(parts)
            formula = "((1 - mix) * baseline + mix * mean(inputs)) * gain"
            weights = [params["mix"] / len(parts)] * len(parts)
        else:
            signal = base
        value = round(max(0.0, min(2.0, signal * params["gain"])), 4)
        values[node_id] = value
        source = frozen["sources"].get(node_id, {"kind": "VISUALIZATION_BASELINE",
                  "source": "generic visualization baseline", "evidence_available": False,
                  "source_revision": None})
        traces[node_id] = {"node_id": node_id, "value": value, "baseline": base,
            "enabled": node.enabled, "parameters": params, "formula": formula,
            "pre_gain_signal": signal, "unclamped_value": signal * params["gain"],
            "clamp_range": [0.0, 2.0], "round_decimals": 4,
            "value_kind": "COMPUTED_VISUALIZATION_SIGNAL", "source": source,
            "input_revision": frozen["input_revision"], "output_is_source_evidence": False,
            "contributions": [{"edge_id": edge.edge_id, "from_node_id": edge.from_node_id,
                "from_port_id": edge.from_port_id, "to_port_id": edge.to_port_id,
                "value": parts[index], "weight": weights[index] if weights else None}
                for index, edge in enumerate(feeds) if node.enabled],
            "scope": "Information visualization only; no model activations, jobs or effects."}
        return value

    # Fail explicitly rather than presenting an order-dependent cycle as a signal.
    errors = {}
    for node_id in sorted(nodes):
        try:
            value_of(node_id, set())
        except G.MachineGraphError as error:
            errors[node_id] = str(error)
    for node_id, error in errors.items():
        values[node_id] = None
        traces[node_id] = {"node_id": node_id, "value": None, "enabled": nodes[node_id].enabled,
            "parameters": _parameters(node_id), "value_kind": "UNAVAILABLE",
            "error": error, "contributions": [], "source": None,
            "output_is_source_evidence": False, "input_revision": frozen["input_revision"]}
    return {"schema": "gg.node-flow.eval.v1", "values": values,
        "contrast": values.get("FRONT_MAN"), "stream": values.get("CHAT"),
        "traces": traces, "inputs": frozen,
        "configuration_revision": configuration_revision(current),
        "note": "Computed visualization signals; source evidence and model quality are not established.",
        "parallel_agent_brain": thought_desk.PARALLEL_AGENT_BRAIN}


def _port_inspection(current, node, port, evaluation):
    incoming = [edge for edge in current.edges if edge.to_node_id == node.node_id
                and edge.to_port_id == port.port_id and edge.enabled]
    evidence_required = port.channel_class == "EVIDENCE"
    sources = []
    missing = []
    if port.direction == G.INPUT and node.enabled and not incoming:
        missing.append("CONNECTION")
    if evidence_required and node.enabled:
        missing.extend(("SOURCE_EVIDENCE", "SOURCE_REVISION"))
    for edge in sorted(incoming, key=lambda row: row.edge_id):
        trace = evaluation["traces"].get(edge.from_node_id, {})
        sources.append({"edge_id": edge.edge_id, "node_id": edge.from_node_id,
                        "port_id": edge.from_port_id, "value": trace.get("value"),
                        "value_kind": trace.get("value_kind", "UNAVAILABLE"),
                        "source": trace.get("source"),
                        "configuration_revision": evaluation["configuration_revision"],
                        "input_revision": evaluation["inputs"]["input_revision"]})
        if trace.get("error"):
            missing.append("SOURCE_SIGNAL_UNAVAILABLE")
    if port.direction == G.OUTPUT:
        trace = evaluation["traces"].get(node.node_id, {})
        sources.append({"edge_id": None, "node_id": node.node_id,
                        "port_id": port.port_id, "value": trace.get("value"),
                        "value_kind": trace.get("value_kind", "UNAVAILABLE"),
                        "source": trace.get("source"),
                        "configuration_revision": evaluation["configuration_revision"],
                        "input_revision": evaluation["inputs"]["input_revision"]})
    return {"node_id": node.node_id, "port_id": port.port_id,
            "direction": port.direction, "schema_id": port.schema_id,
            "semantic_id": port.semantic_id, "meaning": port.semantics,
            "channel_class": port.channel_class, "sources": sources,
            "required": node.enabled and port.direction == G.INPUT,
            "revision_requirement": "SAME_FROZEN_CONFIGURATION_AND_INPUTS",
            "configuration_revision": evaluation["configuration_revision"],
            "input_revision": evaluation["inputs"]["input_revision"],
            "source_evidence_required": evidence_required,
            "source_evidence_available": False,
            "missing_required": sorted(set(missing)),
            "state": "DISABLED" if not node.enabled else "MISSING" if missing else
                     "COMPUTED_VISUALIZATION_ONLY",
            "authority_contract": port.authority_contract,
            "flow_job_execution": "NOT_OBSERVED", "actual_effect": "NONE"}


def _node_inspection(node, evaluation):
    trace = evaluation["traces"][node.node_id]
    lines = [node.node_id + " · beräknad visualiseringssignal",
             "Gain {gain:g} · Mix {mix:g} · Loops {loops:g}".format(**trace["parameters"])]
    if trace.get("error"):
        lines.append("Signal saknas: " + trace["error"])
    else:
        lines.extend(["Värde: " + str(trace["value"]) + " · Bas: " + str(trace["baseline"]),
                      "Beräkning: " + trace["formula"],
                      "Klipp till 0–2; avrunda till fyra decimaler.",
                      "Basens ursprung: " + trace["source"]["source"]])
        if trace["source"].get("metric_state") == "UNAVAILABLE_BASELINE_USED":
            lines.append("Minnesmått otillgängligt; basvärde används.")
    for part in trace["contributions"]:
        lines.append(part["from_node_id"] + "." + part["from_port_id"] + " → " + part["to_port_id"]
                     + ": " + str(part["value"]))
    lines.extend(["Revision: fryst konfiguration och samma ingångar.",
                  "Källbelägg: saknas. Ett minnesmått är inte källans fakta.",
                  "Informationssignal; ingen modellaktivering, modellkvalitet eller FLOW-effekt."])
    return "\n".join(lines)


def _port_text(info):
    lines = [info["node_id"] + "." + info["port_id"] + " · " + info["direction"],
             "Schema: " + info["schema_id"], "Betydelse: " + info["meaning"],
             "Semantik: " + info["semantic_id"] + " · " + info["channel_class"],
             "Revisionskrav: samma frysta konfiguration och ingångar."]
    for source in info["sources"]:
        lines.append("Källa: " + source["node_id"] + "." + source["port_id"]
                     + " · " + str(source["value"]))
    if info["missing_required"]:
        labels = {"CONNECTION": "anslutning", "SOURCE_EVIDENCE": "källbelägg",
                  "SOURCE_REVISION": "källrevision", "SOURCE_SIGNAL_UNAVAILABLE": "beräkningsbar källsignal"}
        lines.append("Obligatoriskt underlag saknas: " + ", ".join(labels.get(key,key) for key in info["missing_required"]))
    lines.extend(["Källbelägg: saknas; visade tal är visualisering.",
                  "Informationskrav ger inga jobb eller effekträttigheter."])
    return "\n".join(lines)


def snapshot() -> dict[str, Any]:
    current = graph()
    places = layout()
    eval_row = evaluate(current)
    blocks = []
    for node in sorted(current.nodes, key=lambda item: item.node_id):
        spot = places.get(node.node_id) or {"x": 40, "y": 40, "params": {}}
        blocks.append(
            {
                **node.as_dict(),
                "kind": node.node_id,
                "x": int(40 if spot.get("x") is None else spot["x"]),
                "y": int(40 if spot.get("y") is None else spot["y"]),
                "params": dict(spot.get("params") or {}),
                "inspection_text": _node_inspection(node, eval_row),
                "trace": eval_row["traces"][node.node_id],
                "ports": [dict(port.as_dict(), information=_port_inspection(current,node,port,eval_row),
                               inspection_text=_port_text(_port_inspection(current,node,port,eval_row)))
                          for port in sorted(node.ports,key=lambda item:item.port_id)],
            }
        )
    return {
        "schema": SCHEMA,
        "mode": "INFORMATION_FLOW",
        "parallel_agent_brain": thought_desk.PARALLEL_AGENT_BRAIN,
        "graph_sha256": current.graph_sha256(),
        "blocks": blocks,
        "wires": [dict(edge.as_dict(), information=_port_inspection(current,
                      next(node for node in current.nodes if node.node_id==edge.to_node_id),
                      next(port for node in current.nodes if node.node_id==edge.to_node_id
                           for port in node.ports if port.port_id==edge.to_port_id), eval_row),
                      inspection_text=_port_text(_port_inspection(current,
                      next(node for node in current.nodes if node.node_id==edge.to_node_id),
                      next(port for node in current.nodes if node.node_id==edge.to_node_id
                           for port in node.ports if port.port_id==edge.to_port_id), eval_row)))
                  for edge in sorted(current.edges,key=lambda item:item.edge_id)],
        "eval": eval_row,
        "note": "Computed visualization streams; no model activations, FLOW jobs or actual effects.",
    }


def _apply(op: G.GraphOperation) -> dict[str, Any]:
    global _GRAPH
    current = graph()
    patch = G.GraphPatch(
        base_graph_sha256=current.graph_sha256(),
        operations=(op,),
        action_authority="NONE",
        persistent_write="NONE",
        model_inference=False,
    )
    result = G.apply_patch(current, patch)
    _GRAPH = result.graph
    return snapshot()


def connect(from_node: str, from_port: str, to_node: str, to_port: str) -> dict[str, Any]:
    edge_id = (
        "wire-"
        + str(from_node).strip()
        + "-"
        + str(from_port).strip()
        + "-"
        + str(to_node).strip()
        + "-"
        + str(to_port).strip()
    )
    return _apply(
        G.GraphOperation(
            op=G.OP_CONNECT,
            edge=_edge(edge_id, from_node, from_port, to_node, to_port),
        )
    )


def disconnect(edge_id: str) -> dict[str, Any]:
    return _apply(G.GraphOperation(op=G.OP_DISCONNECT, edge_id=str(edge_id or "").strip()))


def toggle_node(node_id: str, enabled: bool) -> dict[str, Any]:
    op = G.OP_ENABLE_NODE if enabled else G.OP_DISABLE_NODE
    # disable edges first if turning a node off
    current = graph()
    if not enabled:
        for edge in current.edges:
            if (
                edge.enabled
                and (
                    edge.from_node_id == node_id
                    or edge.to_node_id == node_id
                )
            ):
                _apply(G.GraphOperation(op=G.OP_DISABLE_EDGE, edge_id=edge.edge_id))
    return _apply(G.GraphOperation(op=op, node_id=str(node_id or "").strip()))


def move(node_id: str, x: float, y: float) -> dict[str, Any]:
    key = str(node_id or "").strip()
    if key not in {node.node_id for node in graph().nodes}:
        raise G.MachineGraphError("NODE_UNKNOWN")
    spot = layout().setdefault(key, {"x": 40, "y": 40, "params": {}})
    spot["x"] = max(0, min(2400, int(_finite(x, 40))))
    spot["y"] = max(0, min(1600, int(_finite(y, 40))))
    return snapshot()


def set_param(node_id: str, key: str, value: float) -> dict[str, Any]:
    node_key = str(node_id or "").strip()
    param = str(key or "").strip().lower()
    if param not in {"gain", "mix", "loops"}:
        raise G.MachineGraphError("PARAM_UNKNOWN")
    if node_key not in {node.node_id for node in graph().nodes}:
        raise G.MachineGraphError("NODE_UNKNOWN")
    spot = layout().setdefault(node_key, {"x": 40, "y": 40, "params": {}})
    params = dict(spot.get("params") or {})
    number = _finite(value, 1.0)
    if param == "loops":
        number = max(1.0, min(3.0, number))
    else:
        number = max(0.0, min(1.0 if param == "mix" else 2.0, number))
    params[param] = round(number, 4)
    spot["params"] = params
    return snapshot()


# The visual signal and the retained-source control payload are separate data.
# Neither one authorizes jobs or effects. The existing Workbench database owns
# this small revision journal; there is no replacement store or worker runtime.
import json as _json
import threading as _threading
import weakref as _weakref
import sqlite3 as _sqlite3
from contextlib import contextmanager as _contextmanager

_LOCK = _threading.RLock()
_OWNER = None
_JOURNAL = False
_HEAD = ""
_CLAIM = ""
_NOTICE = ""
_RESTORING = False
_IN_MUTATION = False
_GESTURE = None
_WORKBENCH = None
_INITIALIZED_ROOT = None
_LIMIT_REVISIONS = 128
_LIMIT_BYTES = 16 * 1024 * 1024
_RUNTIME_EDGES = frozenset("call-%02d" % index for index in range(1,13))
_CONTRACTS = {
    ("EVIDENCE", "in_mem"): "EXACT_RETAINED_CITATION",
    ("CRITIC", "in_plan"): "EXACT_CLAIM_REVIEW",
    ("FRONT_MAN", "in_evidence"): "EXACT_RETAINED_CITATION",
    ("FRONT_MAN", "in_critic"): "EXACT_CLAIM_REVIEW",
}
_original_snapshot = snapshot
_original_evaluate = evaluate
_original_port_inspection = _port_inspection
_original_port_text = _port_text
_original_reset = reset
_original_apply = _apply
_original_move = move
_original_set_param = set_param


def _tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS wb_node_revisions(
        id TEXT PRIMARY KEY, previous TEXT NOT NULL, payload TEXT NOT NULL,
        created_at TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS wb_node_head(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), revision TEXT NOT NULL)""")


def _workbench_db(write=False):
    from backend import research_workbench
    return research_workbench._db(write=write)


@_contextmanager
def _read_db():
    # Existing desk._db bootstraps schema and commits; pure observation must
    # not take that path. Read the SAME database through SQLite's read-only
    # connection and one snapshot, which remains usable during a WAL writer.
    from backend import research_desk as desk
    target=desk.ROOT/desk.DB_NAME
    if not target.is_file():
        yield None
        return
    connection=_sqlite3.connect(target.resolve().as_uri()+"?mode=ro",uri=True,timeout=0.1)
    connection.row_factory=_sqlite3.Row
    try:
        connection.execute("BEGIN")
        yield connection
    finally:connection.close()


def _has_tables(db,*names):
    return db is not None and all(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() for name in names)


def _decode_graph(data):
    if type(data) is not dict or set(data)!={"schema","nodes","edges"}:
        raise G.MachineGraphError("SAVED_GRAPH_INVALID")
    if (type(data["nodes"]) is not list or type(data["edges"]) is not list
            or len(data["nodes"])>G.MAX_NODES or len(data["edges"])>G.MAX_EDGES):
        raise G.MachineGraphError("SAVED_GRAPH_LIMIT")
    try:
        nodes=tuple(G.NodeSpec(**{**row,"ports":tuple(G.PortSpec(**port) for port in row["ports"])})
                    for row in data["nodes"])
        result=G.MachineGraph(nodes,tuple(G.EdgeSpec(**row) for row in data["edges"]),data["schema"])
        result.validate()
        return result
    except (TypeError,KeyError) as error:
        raise G.MachineGraphError("SAVED_GRAPH_INVALID") from error


def _capture_control():
    """Use real retained observations/citations, not caller evidence objects.

    Identity of an exact redacted stored text is checked by the existing
    Workbench citation validator. External freshness and semantic truth are
    never inferred. A declared external revision remains explicitly declared.
    """
    from backend import research_evidence as evidence
    from backend import research_desk as desk
    result=dict(schema="gg.node-flow.control-input.v1",claim_id=_CLAIM,
                citations=[],review=None,missing=[],rejected=[],truth="NOT_ESTABLISHED")
    if not _CLAIM:
        result["missing"]=["SELECTED_SOURCE_CLAIM"]
    else:
        with _read_db() as db:
            if not _has_tables(db,"wb_claims","wb_claim_citations","wb_observations","wb_claim_review_events","wb_claim_review_replays"):
                result["missing"]=["STORED_CLAIM_SCHEMA"]
                result["revision"]=G.digest_json(result)
                return result
            claim=db.execute("SELECT id,task,statement FROM wb_claims WHERE id=?",(_CLAIM,)).fetchone()
            if claim is None:
                result["missing"]=["SOURCE_CLAIM"]
            else:
                result["claim"]=dict(claim)
                for row in db.execute("SELECT * FROM wb_claim_citations WHERE claim_id=? ORDER BY rowid LIMIT ?",
                                      (_CLAIM,evidence.MAX_CITATIONS+1)).fetchall():
                    if len(result["citations"])>=evidence.MAX_CITATIONS:
                        raise G.MachineGraphError("SOURCE_CITATION_LIMIT")
                    try:
                        binding=evidence._origin_binding(db,_CLAIM,row["id"])
                        source=db.execute("SELECT * FROM wb_observations WHERE id=?",(binding["observation_id"],)).fetchone()
                        from backend import research_workbench as wb
                        provenance=wb._provenance_view(db,source)
                        result["citations"].append(dict(binding,relation=row["relation"],
                            integrity="EXACT_STORED_REVISION",source_revision=binding["version"],
                            revision_kind="SHA256_RETAINED_REDACTED_TEXT",
                            external_revision=provenance.get("document_revision", ""),
                            external_revision_kind=provenance.get("document_revision_kind","UNKNOWN")))
                    except ValueError:
                        result["rejected"].append("SOURCE_REVISION_OR_QUOTE:"+row["id"])
                if not any(row["relation"]=="SUPPORTS" for row in result["citations"]):
                    result["missing"].append("EXACT_SUPPORTING_CITATION")
                try:
                    history=evidence._review_view(db,_CLAIM,events=True,limit=evidence.MAX_REVIEW_EVENTS,initialize=False)
                    latest=history["events"][-1] if history["events"] else None
                    if latest:
                        result["review"]=dict(head=history["head"],kind=latest["kind"],
                            assessment=history["current_assessment"],
                            references=[dict(citation_id=r["binding"]["id"],role=r["role"],state=r["state"])
                                        for r in latest["references"]])
                except ValueError:
                    result["rejected"].append("REVIEW_HISTORY_INTEGRITY")
    result["revision"]=G.digest_json(result)
    return result


def _control_branches(flow, control):
    """Evaluate named data-only branches on the receiving control's real wire."""
    enabled={node.node_id:node.enabled for node in flow.nodes}
    incoming={key:[] for key in _CONTRACTS}
    for edge in flow.edges:
        if edge.enabled and enabled.get(edge.from_node_id) and (edge.to_node_id,edge.to_port_id) in incoming:
            incoming[(edge.to_node_id,edge.to_port_id)].append(edge.from_node_id)
    payloads={"MEMORY":{},"BUILDER":{}}
    if not control["missing"] and not control["rejected"]:
        payloads["MEMORY"]["EXACT_RETAINED_CITATION"]=control["citations"]
    review=control.get("review")
    review_ok=bool(review and review["kind"]!="FIRST_OBSERVATION" and review["references"]
        and all(row["state"]=="EXACT_STORED_REVISION" for row in review["references"]))
    if review_ok:payloads["BUILDER"]["EXACT_CLAIM_REVIEW"]=review
    result={}
    for key in (("EVIDENCE","in_mem"),("CRITIC","in_plan"),
                ("FRONT_MAN","in_evidence"),("FRONT_MAN","in_critic")):
        requirement=_CONTRACTS[key]
        candidates=incoming[key]
        values=[payloads.get(source,{}).get(requirement) for source in candidates]
        available=bool(values) and all(value is not None for value in values)
        missing=[]
        if not candidates:missing.append("CONNECTION")
        if requirement=="EXACT_RETAINED_CITATION":
            outcomes=["SOURCE_BOUND","CONTESTED_SOURCE","MISSING_SOURCE","REJECTED_SOURCE","DISABLED"]
            if control["rejected"]:selected="REJECTED_SOURCE"
            elif any(row["relation"]=="CONTRADICTS" for row in control["citations"]):selected="CONTESTED_SOURCE"
            elif not available:selected="MISSING_SOURCE"
            else:selected="SOURCE_BOUND"
            if not available:missing.extend(control["missing"] or ["SOURCE_PAYLOAD_ON_CONNECTED_WIRE"])
            condition="Every enabled supplying wire carries an exact retained supporting citation; no stale quote or contradiction."
        else:
            outcomes=["REVIEW_DECLARED","REJECTED_REVIEW","MISSING_REVIEW","DISABLED"]
            if control["rejected"] or review and review["assessment"].get("finding_state")=="REJECTED":selected="REJECTED_REVIEW"
            elif not available:selected="MISSING_REVIEW"
            else:selected="REVIEW_DECLARED"
            if not available:missing.append("EXACT_REVIEW_DECLARATION_ON_CONNECTED_WIRE")
            condition="Every enabled supplying wire carries a recorded review declaration bound to exact retained citation revisions."
        if not enabled.get(key[0]):selected="DISABLED"
        admitted=selected in {"SOURCE_BOUND","REVIEW_DECLARED"}
        reasons={"SOURCE_BOUND":"Enabled supplying wires carry exact retained supporting citations without contradictions or rejected revisions.",
            "CONTESTED_SOURCE":"An exact retained citation declares a contradiction; the payload is withheld.",
            "MISSING_SOURCE":"A required connection, selected claim, exact supporting citation or source payload on the actual wire is absent.",
            "REJECTED_SOURCE":"A retained source quote/revision or review history failed its existing integrity check.",
            "REVIEW_DECLARED":"Enabled supplying wires carry a non-initial review declaration whose exact citation references are intact.",
            "REJECTED_REVIEW":"The recorded review explicitly rejects the claim, or its source/history failed integrity checks.",
            "MISSING_REVIEW":"A required wire or exact source-bound review declaration on that wire is absent.",
            "DISABLED":"The receiving node is disabled; no informational payload is forwarded."}
        branch=dict(schema="gg.node-flow.branch.v1",node_id=key[0],port_id=key[1],
            requirement=requirement,possible_outcomes=outcomes,selected_outcome=selected,
            condition=condition,selected_condition=reasons[selected],supplying_nodes=candidates,missing_required=sorted(set(missing)),
            rejected_evidence=list(control["rejected"]),input_revision=control["revision"],
            forwarded_payload=copy.deepcopy(values) if admitted else [],
            payload_schema="gg.workbench.exact-citation.v1" if requirement=="EXACT_RETAINED_CITATION" else "gg.workbench.claim-review.v1",
            creates_jobs=False,actual_effect="NONE",authority="NONE",truth="NOT_ESTABLISHED")
        result[key[0]+"."+key[1]]=branch
        if key[0] in {"EVIDENCE","CRITIC"}:
            payloads[key[0]]={requirement:copy.deepcopy(values)} if admitted else {}
    return result


def evaluate(flow=None, *, frozen_inputs=None, frozen_control=None):
    current=flow or graph()
    result=_original_evaluate(current,frozen_inputs=frozen_inputs)
    control=copy.deepcopy(_capture_control() if frozen_control is None else frozen_control)
    if (type(control) is not dict or control.get("schema")!="gg.node-flow.control-input.v1"
            or control.get("revision")!=G.digest_json({k:v for k,v in control.items() if k!="revision"})):
        raise G.MachineGraphError("CONTROL_INPUT_REVISION_INVALID")
    result["control_inputs"]=control
    result["control_check"]="LIVE_RETAINED_STORE_CHECK" if frozen_control is None else "FROZEN_RECORDED_INPUT_REPLAY_NOT_REVALIDATED"
    result["branches"]=_control_branches(current,control)
    for branch in result["branches"].values():branch["evidence_basis"]=result["control_check"]
    return result


def _port_inspection(current,node,port,evaluation):
    result=_original_port_inspection(current,node,port,evaluation)
    branch=evaluation.get("branches",{}).get(node.node_id+"."+port.port_id)
    if branch:
        result.update(information_requirement=branch["requirement"],branch=branch,
            payload_schema=branch["payload_schema"],
            revision_requirement="EXACT_RETAINED_SOURCE_TEXT" if branch["requirement"]=="EXACT_RETAINED_CITATION" else "EXACT_RETAINED_SOURCE_TEXT_AND_REVIEW_HEAD",
            source_evidence_required=True,
            source_evidence_available=bool(branch["forwarded_payload"]),
            retained_sources=copy.deepcopy(evaluation["control_inputs"]["citations"]),
            review_head=(evaluation["control_inputs"].get("review") or {}).get("head"),
            missing_required=branch["missing_required"],state=branch["selected_outcome"])
    return result


def _port_text(info):
    value=_original_port_text(info)
    branch=info.get("branch")
    if not branch:return value
    # Replace the baseline-only assertion; the signal itself remains computed.
    value=value.replace("Källbelägg: saknas; visade tal är visualisering.",
        "Separat kontrollunderlag: exakt sparad text; signalens tal är fortfarande visualisering.")
    lines=[value,"Kontroll: "+branch["requirement"],"Underlagsschema: "+branch["payload_schema"],
        "Revisionskrav: "+info["revision_requirement"],
        "Möjliga utfall: "+", ".join(branch["possible_outcomes"]),
        "Vald gren: "+branch["selected_outcome"],"Villkor som valde grenen: "+branch["selected_condition"],
        "Underlagskontroll: "+branch["evidence_basis"]]
    for row in info.get("retained_sources",[]):
        lines.append("Källtext: "+row["source"]+" · "+row["relation"]+" · exakt sparad revision")
        if row.get("external_revision"):
            lines.append("Extern revision: "+row["external_revision"]+" (deklarerad)")
    if branch["rejected_evidence"]:lines.append("Avvisat: "+", ".join(branch["rejected_evidence"]))
    lines.append("Textbindning och granskningsdeklaration bevisar inte sanning eller extern aktualitet. Inga nya agentjobb.")
    return "\n".join(lines)


def _configuration():
    return dict(graph=graph().as_dict(),layout=copy.deepcopy(layout()),claim_id=_CLAIM)


def _checked_configuration(value):
    if type(value) is not dict or set(value)!={"graph","layout","claim_id"}:
        raise G.MachineGraphError("CONFIGURATION_INVALID")
    candidate=_decode_graph(value["graph"])
    # Saved editor state cannot add runtime/effect nodes or change contracts.
    baseline=default_graph()
    if {n.node_id for n in candidate.nodes}!={n.node_id for n in baseline.nodes}:
        raise G.MachineGraphError("CONFIGURATION_CONTRACT_CHANGED")
    for node in candidate.nodes:
        expected=next(n for n in baseline.nodes if n.node_id==node.node_id)
        from dataclasses import replace
        if replace(node,enabled=True).as_dict()!=expected.as_dict():raise G.MachineGraphError("CONFIGURATION_NODE_CHANGED")
    spots=value["layout"]
    if type(spots) is not dict or set(spots)!={n.node_id for n in candidate.nodes}:
        raise G.MachineGraphError("CONFIGURATION_LAYOUT_INVALID")
    for spot in spots.values():
        if type(spot) is not dict or set(spot)!={"x","y","params"}:raise G.MachineGraphError("CONFIGURATION_LAYOUT_INVALID")
        if any(type(spot[k]) is not int or not 0<=spot[k]<=limit for k,limit in (("x",2400),("y",1600))):
            raise G.MachineGraphError("CONFIGURATION_POSITION_INVALID")
        if type(spot["params"]) is not dict or set(spot["params"])!={"gain","mix","loops"}:
            raise G.MachineGraphError("CONFIGURATION_PARAMETERS_INVALID")
        for key,number in spot["params"].items():
            if type(number) not in (int,float) or not math.isfinite(number) or not (1 if key=="loops" else 0)<=number<=(3 if key=="loops" else 1 if key=="mix" else 2):
                raise G.MachineGraphError("CONFIGURATION_PARAMETERS_INVALID")
    if type(value["claim_id"]) is not str or len(value["claim_id"])>140:
        raise G.MachineGraphError("CONFIGURATION_CLAIM_INVALID")
    return candidate


def _install_configuration(value):
    global _GRAPH,_LAYOUT,_CLAIM
    candidate=_checked_configuration(value)
    _GRAPH=candidate;_LAYOUT=copy.deepcopy(value["layout"]);_CLAIM=value["claim_id"]


def _runtime_graph():
    owner=_OWNER() if _OWNER else None
    return owner.machine_graph_snapshot() if owner is not None else copy.deepcopy(_WORKBENCH)


def _restore_runtime(saved):
    global _WORKBENCH,_RESTORING
    candidate=_decode_graph(saved)
    owner=_OWNER() if _OWNER else None
    current=_decode_graph(owner.machine_graph_snapshot()) if owner is not None else _decode_graph(_WORKBENCH or saved)
    from dataclasses import replace
    if current.nodes!=candidate.nodes or {e.edge_id:replace(e,enabled=True) for e in current.edges}!={e.edge_id:replace(e,enabled=True) for e in candidate.edges}:
        raise G.MachineGraphError("WORKBENCH_GRAPH_REVISION_CHANGED")
    current_edges={e.edge_id:e for e in current.edges}
    differences=[e for e in candidate.edges if e.enabled!=current_edges[e.edge_id].enabled]
    if any(e.edge_id not in _RUNTIME_EDGES for e in differences):
        raise G.MachineGraphError("WORKBENCH_RUNTIME_BINDING_NOT_SUPPORTED")
    if owner is not None and differences:
        _RESTORING=True
        try:
            owner.apply_machine_graph_patch(G.GraphPatch(current.graph_sha256(),tuple(
                G.GraphOperation(op=G.OP_ENABLE_EDGE if e.enabled else G.OP_DISABLE_EDGE,edge_id=e.edge_id)
                for e in differences)))
        finally:_RESTORING=False
    _WORKBENCH=copy.deepcopy(saved)


def _read_record(db,revision):
    row=db.execute("SELECT * FROM wb_node_revisions WHERE id=?",(revision,)).fetchone()
    if row is None:raise G.MachineGraphError("NODE_REVISION_NOT_FOUND")
    if len(row["payload"].encode("utf-8"))>512*1024:raise G.MachineGraphError("NODE_REVISION_SIZE")
    value=_json.loads(row["payload"])
    if G.digest_json(value)!=revision or value.get("previous")!=row["previous"]:
        raise G.MachineGraphError("NODE_REVISION_CORRUPT")
    if set(value)!={"schema","previous","operation","configuration","before","inputs","control_inputs","workbench_graph"} or value["schema"]!="gg.node-flow.revision.v1":
        raise G.MachineGraphError("NODE_REVISION_SCHEMA")
    _checked_configuration(value["configuration"]);_checked_configuration(value["before"])
    _frozen_inputs(value["inputs"])
    control=value["control_inputs"]
    if type(control) is not dict or control.get("revision")!=G.digest_json({k:v for k,v in control.items() if k!="revision"}):
        raise G.MachineGraphError("CONTROL_INPUT_REVISION_INVALID")
    _decode_graph(value["workbench_graph"])
    return value


def _sync():
    global _HEAD,_NOTICE
    if not _JOURNAL or _IN_MUTATION:return
    with _read_db() as db:
        if not _has_tables(db,"wb_node_head","wb_node_revisions"):
            if _HEAD:raise G.MachineGraphError("NODE_REVISION_HEAD_MISSING")
            return
        row=db.execute("SELECT revision FROM wb_node_head WHERE singleton=1").fetchone()
        head=row["revision"] if row else ""
        if head==_HEAD:return
        if _GESTURE is not None:raise G.MachineGraphError("NODE_REVISION_HEAD_CHANGED")
        if not head:raise G.MachineGraphError("NODE_REVISION_HEAD_MISSING")
        saved=_read_record(db,head)
    _restore_runtime(saved["workbench_graph"])
    _install_configuration(saved["configuration"])
    _HEAD=head;_NOTICE=""


def bind_workbench(owner=None,*,initialize=True):
    """Attach the one Main owner, or reopen a CLI's saved data-only view."""
    global _OWNER,_JOURNAL,_WORKBENCH,_HEAD,_INITIALIZED_ROOT
    with _LOCK:
        if owner is not None:
            _OWNER=_weakref.ref(owner)
            _WORKBENCH=copy.deepcopy(owner.machine_graph_snapshot())
            _HEAD=""
        elif _WORKBENCH is None:
            # Build the same contract graph; do not construct ChatBridge,
            # services, processes, agents, providers or a second runtime.
            from main import _build_workbench_machine_graph
            _WORKBENCH=_build_workbench_machine_graph().as_dict()
        _JOURNAL=True
        # Explicit app initialization / CLI entry, never the poll/read path.
        from backend import research_evidence as evidence, research_desk as desk
        if initialize and _INITIALIZED_ROOT!=desk.ROOT.resolve():
            with _workbench_db(write=True) as db:
                _tables(db);evidence._tables(db);evidence._review_tables(db)
            _INITIALIZED_ROOT=desk.ROOT.resolve()
        _sync()
        if initialize and not _HEAD:
            _save("BASELINE",_configuration(),capture_inputs(),_capture_control())
        return dict(status="NODE_GRAPH_BOUND",head=_HEAD,workbench_graph_sha256=G.digest_json(_runtime_graph()))


def _save(operation,before,inputs,control):
    global _HEAD
    from backend import research_desk as desk
    payload=dict(schema="gg.node-flow.revision.v1",previous=_HEAD,operation=operation,
        configuration=_configuration(),before=before,inputs=inputs,control_inputs=control,
        workbench_graph=_runtime_graph())
    raw=G.canonical_json(payload).decode("utf-8")
    if len(raw.encode("utf-8"))>512*1024:raise G.MachineGraphError("NODE_REVISION_SIZE")
    revision=G.digest_json(payload)
    with _workbench_db(write=True) as db:
        current=db.execute("SELECT revision FROM wb_node_head WHERE singleton=1").fetchone()
        if (current["revision"] if current else "")!=_HEAD:raise G.MachineGraphError("NODE_REVISION_HEAD_CHANGED")
        used=db.execute("SELECT count(*),coalesce(sum(length(cast(payload AS BLOB))),0) FROM wb_node_revisions").fetchone()
        if used[0]>=_LIMIT_REVISIONS or used[1]+len(raw.encode("utf-8"))>_LIMIT_BYTES:
            raise G.MachineGraphError("NODE_REVISION_STORAGE_LIMIT")
        db.execute("INSERT INTO wb_node_revisions VALUES(?,?,?,?)",(revision,_HEAD,raw,desk._now()))
        db.execute("INSERT OR REPLACE INTO wb_node_head VALUES(1,?)",(revision,))
    _HEAD=revision
    return revision


def _mutate(operation,action,*,inputs=None,control=None):
    global _IN_MUTATION
    with _LOCK:
        _sync()
        before=_configuration()
        frozen=_frozen_inputs(_GESTURE["inputs"] if _GESTURE and inputs is None else inputs)
        source=copy.deepcopy(_GESTURE["control"] if _GESTURE and control is None else _capture_control() if control is None else control)
        _IN_MUTATION=True
        try:
            action()
            if _CLAIM!=before["claim_id"] and control is None:source=_capture_control()
            if _JOURNAL and not _GESTURE and (_configuration()!=before or operation.startswith("RESTORE:")):_save(operation,before,frozen,source)
        except Exception:
            _install_configuration(before)
            raise
        finally:_IN_MUTATION=False
        return snapshot()


def begin_edit():
    global _GESTURE
    with _LOCK:
        _sync()
        if _GESTURE is None:
            _GESTURE=dict(before=_configuration(),head=_HEAD,inputs=capture_inputs(),control=_capture_control())
        return snapshot()


def finish_edit():
    global _GESTURE
    with _LOCK:
        gesture=_GESTURE
        if gesture is None:return snapshot()
        try:
            if _HEAD!=gesture["head"]:raise G.MachineGraphError("NODE_REVISION_HEAD_CHANGED")
            if _JOURNAL and _configuration()!=gesture["before"]:
                _save("GESTURE",gesture["before"],gesture["inputs"],gesture["control"])
        except Exception:
            _install_configuration(gesture["before"])
            raise
        finally:_GESTURE=None
        return snapshot()


def reset(*,persist=False):
    def action():
        global _CLAIM
        _original_reset();_CLAIM=""
    if persist:return _mutate("RESET",action)
    action()


def _apply(operation):
    # Original _apply mutates only after GraphPatch validation. Journal once.
    return _mutate(operation.op,lambda:_original_apply(operation))


def move(node_id,x,y):return _mutate("MOVE",lambda:_original_move(node_id,x,y))
def set_param(node_id,key,value):return _mutate("PARAMETER",lambda:_original_set_param(node_id,key,value))


def toggle_node(node_id,enabled):
    # One atomic revision for the node and all affected edges, including undo.
    def action():
        global _GRAPH
        current=graph()
        operations=[]
        if not enabled:
            operations.extend(G.GraphOperation(op=G.OP_DISABLE_EDGE,edge_id=e.edge_id) for e in current.edges
                              if e.enabled and node_id in (e.from_node_id,e.to_node_id))
        operations.append(G.GraphOperation(op=G.OP_ENABLE_NODE if enabled else G.OP_DISABLE_NODE,node_id=node_id))
        _GRAPH=G.apply_patch(current,G.GraphPatch(current.graph_sha256(),tuple(operations))).graph
    return _mutate("ENABLE_NODE" if enabled else "DISABLE_NODE",action)


def _evaluate_configuration(configuration,inputs,control):
    before=_configuration()
    try:
        _install_configuration(configuration)
        return evaluate(frozen_inputs=inputs,frozen_control=control)
    finally:_install_configuration(before)


def revision_history(offset=0,limit=16):
    if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=32:
        raise G.MachineGraphError("NODE_HISTORY_PAGE_INVALID")
    with _LOCK:
        _sync()
        with _read_db() as db:
            if not _has_tables(db,"wb_node_revisions"):
                return dict(status="NODE_HISTORY",head=_HEAD,revisions=[],total=0,offset=offset,truncated=False,authority="NONE")
            total=db.execute("SELECT count(*) FROM wb_node_revisions").fetchone()[0]
            rows=db.execute("SELECT id,previous,created_at FROM wb_node_revisions ORDER BY rowid DESC LIMIT ? OFFSET ?",(limit,offset)).fetchall()
            values=[]
            for row in rows:
                saved=_read_record(db,row["id"])
                values.append(dict(row,operation=saved["operation"],
                    configuration_revision=G.digest_json(saved["configuration"]),
                    input_revision=saved["inputs"]["input_revision"],
                    source_revision=saved["control_inputs"]["revision"],
                    workbench_graph_sha256=G.digest_json(saved["workbench_graph"])))
        return dict(status="NODE_HISTORY",head=_HEAD,revisions=values,total=total,offset=offset,
                    truncated=offset+len(values)<total,authority="NONE")


def compare_revision(revision):
    with _LOCK:
        _sync()
        with _read_db() as db:
            if not _has_tables(db,"wb_node_revisions"):raise G.MachineGraphError("NODE_REVISION_NOT_FOUND")
            saved=_read_record(db,revision)
        before=_evaluate_configuration(saved["before"],saved["inputs"],saved["control_inputs"])
        after=_evaluate_configuration(saved["configuration"],saved["inputs"],saved["control_inputs"])
        return dict(status="NODE_COMPARISON",revision=revision,operation=saved["operation"],
            before=before,after=after,configuration_before=saved["before"],configuration_after=saved["configuration"],
            same_frozen_inputs=True,source_scope="EXACT_RETAINED_REDACTED_TEXT; EXTERNAL_FRESHNESS_NOT_CHECKED",
            configured_source_before=saved["before"]["claim_id"],configured_source_after=saved["configuration"]["claim_id"],
            control_input_basis="This revision's selected-source snapshot is replayed under both configurations; source selection changes are listed separately.",
            workbench_graph_sha256=G.digest_json(saved["workbench_graph"]),authority="NONE")


def restore_revision(revision):
    with _LOCK:
        _sync()
        with _read_db() as db:
            if not _has_tables(db,"wb_node_revisions"):raise G.MachineGraphError("NODE_REVISION_NOT_FOUND")
            saved=_read_record(db,revision)
        before_runtime=_runtime_graph()
        try:
            _restore_runtime(saved["workbench_graph"])
            return _mutate("RESTORE:"+revision,lambda:_install_configuration(saved["configuration"]),
                           inputs=saved["inputs"],control=saved["control_inputs"])
        except Exception:
            _restore_runtime(before_runtime)
            raise


def workbench_command(operation,**payload):
    """Existing gg-research workbench CLI; all branches remain data only."""
    global _CLAIM
    bind_workbench(initialize=operation not in {"node_status","node_history","node_compare"})
    if operation=="node_status":return snapshot()
    if operation=="node_history":return revision_history(**payload)
    if operation=="node_compare":return compare_revision(**payload)
    if operation=="node_restore":return restore_revision(**payload)
    if operation=="node_bind_claim":
        claim=payload.get("claim_id", "")
        from backend.research_evidence import _review_key
        if claim:_review_key(claim)
        def action():
            global _CLAIM
            _CLAIM=claim
        return _mutate("BIND_SOURCE_CLAIM",action)
    if operation=="node_edit":
        edit=payload.pop("edit", "")
        actions={"parameter":set_param,"connect":connect,"disconnect":disconnect,"enable":toggle_node,"move":move}
        if edit not in actions:raise G.MachineGraphError("NODE_EDIT_UNKNOWN")
        return actions[edit](**payload)
    raise G.MachineGraphError("NODE_COMMAND_UNKNOWN")


def snapshot():
    with _LOCK:
        _sync()
        result=_original_snapshot()
        result["revision_head"]=_HEAD
        runtime=_runtime_graph()
        result["workbench_link"]=dict(state="BOUND" if runtime else "UNBOUND",
            graph_sha256=G.digest_json(runtime) if runtime else None,
            runtime_owner="Main.ChatBridge",actual_effect="NONE")
        result["inspection_text"]=("Konfigurationsrevisioner bevarar kablar, aktiva block, gain/mix/loops och samma frysta underlag.\n"
            "Jämför och återställ via befintlig gg-research workbench node_history/node_compare/node_restore.\n"
            "Workbench-koppling: "+result["workbench_link"]["state"]+". "+_NOTICE)
        for block in result["blocks"]:
            branches=[row for row in result["eval"]["branches"].values() if row["node_id"]==block["node_id"]]
            for branch in branches:block["inspection_text"]+="\nKontrollgren: "+branch["selected_outcome"]+" · "+branch["selected_condition"]
        return result
