"""Finite GG component data, pure interactions and complete streamed fragments.

No QML, scripts, URLs, paths, tools or effects are executed from a document.
The saved document is an ordinary CODE buffer; this module never opens files.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import re

SCHEMA = "gg.desktop-panel.v1"
CATALOG = "gg.desktop-components.v1"
ENGINE = "1"
OPERATIONS = ("catalog", "open", "input", "extract", "apply_candidate", "update", "export")
MAX_BYTES = 262144
MAX_COMPONENTS = 32
MAX_ROWS = 512
KINDS = {"FORM", "SLIDER", "TABLE", "MAP", "RESULT"}
FUNCTIONS = {"ADD": 2, "SUB": 2, "MUL": 2, "DIV": 2, "SUM": None}
_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _label(value, maximum=300, empty=False):
    if not isinstance(value, str) or len(value) > maximum or "\0" in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value) or not empty and not value.strip():
        raise ValueError("PANEL_TEXT_INVALID")
    return value


def _id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("PANEL_ID_INVALID")
    return value


def _number(value):
    if type(value) not in (int, float) or abs(value) > 10**12 or not math.isfinite(value):
        raise ValueError("PANEL_NUMBER_INVALID")
    return value


def _bounded(value):
    nodes, stack = 0, [(value, 0)]
    while stack:
        item, depth = stack.pop(); nodes += 1
        if depth > 24 or nodes > 32768:
            raise ValueError("PANEL_STRUCTURE_LIMIT")
        if isinstance(item, dict):
            if any(not isinstance(k, str) for k in item):
                raise ValueError("PANEL_OBJECT_KEYS")
            stack.extend((v, depth+1) for v in item.values())
        elif isinstance(item, list):
            stack.extend((v, depth+1) for v in item)
        elif isinstance(item, str):
            _label(item, MAX_BYTES, empty=True)
        elif item is not None and type(item) not in (bool, int, float):
            raise ValueError("PANEL_JSON_REQUIRED")
    if len(_json(value).encode("utf-8")) > MAX_BYTES:
        raise ValueError("PANEL_BYTE_LIMIT")


def catalog():
    support=_support_schema()
    descriptions={"FORM":{"fields":"Stable named typed parameters; input validation never replaces unrelated fields."},
        "SLIDER":{"min":"Inclusive lower bound.","max":"Inclusive upper bound.","step":"Positive local slider step.","default":"Initial value inside min/max."},
        "TABLE":{"data_key":"Named embedded source row array.","columns":"Stable source keys and plain-text headings."},
        "MAP":{"data_key":"Named embedded source row array.","latitude":"Numeric WGS84 latitude key, -90..90.","longitude":"Numeric WGS84 longitude key, -180..180."},
        "RESULT":{"expression":"Finite local numeric expression from the versioned function catalog; no script."}}
    return dict(schema=SCHEMA, catalog_id=CATALOG, engine_version=ENGINE,
                components=[dict(kind=k, renderer={"FORM":"GgField/GgCheck/GG-styled ComboBox", "SLIDER":"GgSlider", "TABLE":"GGText/ListView", "MAP":"GG Canvas local coordinates", "RESULT":"GGText"}[k],
                                 parameters=[dict(name=name,description=text,required=True) for name,text in descriptions[k].items()]) for k in sorted(KINDS)],
                functions=[dict(name=k, version=ENGINE, arity=v, signature="finite numeric values; abs<=1e12",
                                parameters=[dict(name="args", type="array of numeric expressions", minimum=1 if v is None else v,
                                                 maximum=32 if v is None else v, description="Ordered operands; DIV rejects a zero divisor.")]) for k,v in FUNCTIONS.items()],
                operations=list(OPERATIONS), document_schema=support,
                semantic_constraints=["Numeric defaults and values must lie inside their declared min/max; slider min<max and step>0.",
                                      "CHOICE defaults and inputs must be members of the declared unique choices.",
                                      "Component, field, column and source-row IDs are unique in their containing list.",
                                      "Expression evaluation has depth12/node128 limits, validates field references and rejects division by zero or nonfinite/out-of-range results.",
                                      "Unknown/invalid components become inert local reserve views; supported-schema validation never executes their extra input."],
                expression_schema="literal | field(component.field) | fn(name,args). No scripts or dynamic functions.",
                action_authority="NONE", effects="LOCAL_DATA_ONLY")


def _support_schema():
    """Published structural JSON Schema, plus the catalog's semantic checks.

    This data is read by GUI/API/CLI from the same versioned catalog. References
    describe local shapes only; no schema or renderer is fetched from a URL.
    """
    ref=lambda name:{"$ref":"#/$defs/"+name}
    obj=lambda properties,required:dict(type="object",properties=properties,required=required,additionalProperties=False)
    # JSON Schema uses regex search semantics; $ also admits a final newline.
    # An anchored start plus a negative any-character lookahead is a strict
    # end in both ECMAScript and the schema consumer's ordinary regex search.
    identifier=dict(type="string",pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,63}(?![\s\S])",maxLength=64)
    text=dict(type="string",maxLength=300,minLength=1)
    number=dict(type="number",minimum=-10**12,maximum=10**12)
    fields=[]
    for kind in ("NUMBER","TEXT","BOOLEAN","CHOICE"):
        props=dict(id=ref("id"),label=ref("label"),type={"const":kind},default=number if kind=="NUMBER" else
                   dict(type="string",maxLength=2048) if kind=="TEXT" else dict(type="boolean") if kind=="BOOLEAN" else ref("label"),
                   min=number,max=number,choices=dict(type="array",items=ref("label"),minItems=1,maxItems=32,uniqueItems=True))
        for name in ({"min","max","choices"}-({"min","max"} if kind=="NUMBER" else {"choices"} if kind=="CHOICE" else set())):props.pop(name)
        fields.append(obj(props,["id","label","type","default"]+(["choices"] if kind=="CHOICE" else [])))
    component=[]
    extras={"FORM":dict(fields=dict(type="array",items=ref("field"),minItems=1,maxItems=32)),
            "SLIDER":dict(min=number,max=number,step=number,default=number),
            "TABLE":dict(data_key=ref("id"),columns=dict(type="array",minItems=1,maxItems=8,
                items=obj(dict(key=ref("id"),label=ref("label")),["key","label"]))),
            "MAP":dict(data_key=ref("id"),latitude=ref("id"),longitude=ref("id")),
            "RESULT":dict(expression=ref("expression"))}
    for kind,props in extras.items():
        component.append(obj(dict(id=ref("id"),kind={"const":kind},label=ref("label"),**props),["id","kind",*props]))
    component.append(dict(type="object",required=["id","kind"],properties=dict(id=ref("id"),label=ref("label"),
                         kind=dict(type="string",not_={"enum":sorted(KINDS)})),additionalProperties=True))
    component[-1]["properties"]["kind"]["not"]=component[-1]["properties"]["kind"].pop("not_")
    expression=dict(oneOf=[obj(dict(literal=ref("number")),["literal"]),
        obj(dict(field=dict(type="string",pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,63}\.[A-Za-z][A-Za-z0-9_-]{0,63}(?![\s\S])")),["field"]),
        *[obj(dict(fn={"const":name},args=dict(type="array",items=ref("expression"),minItems=arity or 1,maxItems=arity or 32)),["fn","args"]) for name,arity in FUNCTIONS.items()]])
    row=dict(type="object",required=["id"],properties=dict(id=ref("id")),additionalProperties=dict(oneOf=[number,dict(type="string",maxLength=2048),dict(type="boolean"),dict(type="null")]))
    props=dict(schema={"const":SCHEMA},catalog_id={"const":CATALOG},id=ref("id"),title=ref("label"),
        source=obj(dict(id=ref("label"),version=dict(type="string",minLength=1,maxLength=128),
                        data_revision=dict(type="string",pattern=r"^[a-f0-9]{64}(?![\s\S])"),
                        data=dict(type="object",additionalProperties=dict(type="array",items=ref("row"),maxItems=MAX_ROWS))),["id","version","data"]),
        components=dict(type="array",items=ref("component"),minItems=1,maxItems=MAX_COMPONENTS),
        state=dict(type="object"),saved_binding=dict(type="string",pattern=r"^(|[a-f0-9]{64})(?![\s\S])"),
        sequence=dict(type="integer",minimum=0,maximum=1000000),last_patch=dict(type="string",pattern=r"^(|[a-f0-9]{64})(?![\s\S])"),
        last_results=dict(type="object",additionalProperties=number),candidates=dict(type="array",maxItems=32,
            items=obj(dict(component_id=ref("id"),field=ref("id"),raw_value={},origin=ref("label")),["component_id","field","raw_value","origin"])),
        events=dict(type="array",maxItems=64,items=obj(dict(component_id=ref("id"),field=dict(type="string",maxLength=64),kind=dict(type="string",minLength=1,maxLength=40)),["component_id","field","kind"])))
    return {"$schema":"https://json-schema.org/draft/2020-12/schema",**obj(props,["schema","catalog_id","id","title","source","components"]),
            "$defs":dict(id=identifier,label=text,number=number,field={"oneOf":fields},component={"oneOf":component},expression=expression,row=row),
            "description":"Supported input shapes; the same backend also applies the catalog semantic constraints and total256KiB/depth24/node32768/total512row limits."}


def _field(field):
    if not isinstance(field, dict) or set(field)-{"id","label","type","default","min","max","choices"}:
        raise ValueError("PANEL_FIELD_SCHEMA")
    result=dict(id=_id(field.get("id")),label=_label(field.get("label")),type=field.get("type"))
    if result["type"] not in ("NUMBER","TEXT","BOOLEAN","CHOICE"):
        raise ValueError("PANEL_FIELD_TYPE")
    if set(field)-{"id","label","type","default"}-({"min","max"} if result["type"]=="NUMBER" else {"choices"} if result["type"]=="CHOICE" else set()):
        raise ValueError("PANEL_FIELD_SCHEMA")
    if result["type"] == "NUMBER":
        result.update(min=_number(field.get("min",-10**12)),max=_number(field.get("max",10**12)))
        if result["min"] > result["max"]:
            raise ValueError("PANEL_FIELD_RANGE")
    if result["type"] == "CHOICE":
        choices=field.get("choices")
        if not isinstance(choices,list) or not 1<=len(choices)<=32 or any(not isinstance(x,str) for x in choices) or len(set(choices))!=len(choices):
            raise ValueError("PANEL_CHOICES")
        result["choices"]=[_label(x) for x in choices]
    result["default"]=_value(result,field.get("default"))
    return result


def _value(field,value):
    kind=field["type"]
    if kind=="NUMBER":
        value=_number(value)
        if not field["min"]<=value<=field["max"]:
            raise ValueError("PANEL_VALUE_OUT_OF_RANGE")
    elif kind=="TEXT":
        value=_label(value,2048,empty=True)
    elif kind=="BOOLEAN" and type(value) is not bool:
        raise ValueError("PANEL_BOOLEAN_REQUIRED")
    elif kind=="CHOICE" and (not isinstance(value,str) or value not in field["choices"]):
        raise ValueError("PANEL_CHOICE_INVALID")
    return value


def _component(value):
    if not isinstance(value,dict):
        raise ValueError("PANEL_COMPONENT_REQUIRED")
    common={"id","kind","label"};kind=value.get("kind")
    allowed={"FORM":{"fields"},"SLIDER":{"min","max","step","default"},"TABLE":{"data_key","columns"},"MAP":{"data_key","latitude","longitude"},"RESULT":{"expression"}}
    key=_id(value.get("id"));label=_label(value.get("label",key))
    if not isinstance(kind,str) or kind not in KINDS:
        return dict(id=key,kind="UNSUPPORTED",label=label,requested_kind=_label(str(value.get("requested_kind",kind)),100))
    if set(value)-common-allowed[kind]:
        raise ValueError("PANEL_COMPONENT_SCHEMA")
    out=dict(id=key,kind=kind,label=label)
    if kind=="FORM":
        fields=value.get("fields")
        if not isinstance(fields,list) or not 1<=len(fields)<=32:
            raise ValueError("PANEL_FIELDS_LIMIT")
        out["fields"]=[_field(f) for f in fields]
        if len({f["id"] for f in out["fields"]})!=len(fields):
            raise ValueError("PANEL_DUPLICATE_FIELD")
    elif kind=="SLIDER":
        out.update(min=_number(value.get("min")),max=_number(value.get("max")),step=_number(value.get("step")),default=_number(value.get("default")))
        if not out["min"]<out["max"] or out["step"]<=0 or not out["min"]<=out["default"]<=out["max"]:
            raise ValueError("PANEL_SLIDER_RANGE")
    elif kind in ("TABLE","MAP"):
        out["data_key"]=_id(value.get("data_key"))
        if kind=="TABLE":
            columns=value.get("columns")
            if not isinstance(columns,list) or not 1<=len(columns)<=8:
                raise ValueError("PANEL_COLUMN_LIMIT")
            out["columns"]=[dict(key=_id(c.get("key")),label=_label(c.get("label"))) for c in columns if isinstance(c,dict) and set(c)=={"key","label"}]
            if len(out["columns"])!=len(columns) or len({c["key"] for c in out["columns"]})!=len(columns):
                raise ValueError("PANEL_COLUMNS_INVALID")
        else:
            out.update(latitude=_id(value.get("latitude")),longitude=_id(value.get("longitude")))
    else:
        out["expression"]=deepcopy(value.get("expression"))
    return out


def _document(value):
    if not isinstance(value,dict) or set(value)-{"schema","catalog_id","id","title","source","components","state","saved_binding","sequence","last_patch","last_results","candidates","events"}:
        raise ValueError("PANEL_DOCUMENT_SCHEMA")
    _bounded(value)
    if value.get("schema")!=SCHEMA:
        raise ValueError("PANEL_SCHEMA_UNSUPPORTED")
    if value.get("catalog_id")!=CATALOG:
        raise ValueError("PANEL_CATALOG_UNSUPPORTED")
    source=value.get("source")
    if not isinstance(source,dict) or set(source)-{"id","version","data","data_revision"} or not {"id","version","data"}<=set(source) or not isinstance(source["data"],dict):
        raise ValueError("PANEL_SOURCE_SCHEMA")
    _label(source["id"]);_label(source["version"],128)
    source=deepcopy(source)
    revision=source.setdefault("data_revision",_hash(source["data"]))
    if not isinstance(revision,str) or not re.fullmatch("[a-f0-9]{64}",revision):raise ValueError("PANEL_SOURCE_REVISION")
    count=0
    for key,rows in source["data"].items():
        _id(key)
        if not isinstance(rows,list):raise ValueError("PANEL_DATA_ROWS")
        count+=len(rows)
        if count>MAX_ROWS:raise ValueError("PANEL_ROW_LIMIT")
        ids=set()
        for row in rows:
            if not isinstance(row,dict):raise ValueError("PANEL_DATA_ROW")
            rid=_id(row.get("id"))
            if rid in ids:raise ValueError("PANEL_DUPLICATE_ROW")
            ids.add(rid)
            for name,cell in row.items():
                _id(name)
                if type(cell) in (int,float):_number(cell)
                elif isinstance(cell,str):_label(cell,2048,empty=True)
                elif cell is not None and type(cell) is not bool:raise ValueError("PANEL_SCALAR_CELL_REQUIRED")
    components=value.get("components")
    if not isinstance(components,list) or not 1<=len(components)<=MAX_COMPONENTS:
        raise ValueError("PANEL_COMPONENT_LIMIT")
    state=value.get("state",{});last_results=value.get("last_results",{})
    if not isinstance(state,dict) or not isinstance(last_results,dict):raise ValueError("PANEL_STATE_SCHEMA")
    for key,fields in state.items():
        _id(key)
        if not isinstance(fields,dict):raise ValueError("PANEL_STATE_SCHEMA")
        for field in fields:_id(field)
    for key,result in last_results.items():_id(key);_number(result)
    out=dict(schema=SCHEMA,catalog_id=CATALOG,id=_id(value.get("id")),title=_label(value.get("title")),source=deepcopy(source),components=[],state=deepcopy(state),
             saved_binding=value.get("saved_binding",""),sequence=value.get("sequence",0),last_patch=value.get("last_patch",""),last_results=deepcopy(last_results),candidates=[],events=[])
    if type(out["sequence"]) is not int or not 0<=out["sequence"]<=1000000:
        raise ValueError("PANEL_SEQUENCE")
    for name in ("saved_binding","last_patch"):
        if not isinstance(out[name],str) or out[name] and not re.fullmatch("[a-f0-9]{64}",out[name]):raise ValueError("PANEL_BINDING")
    errors=[];seen=set()
    for index,raw in enumerate(components):
        try:comp=_component(raw)
        except ValueError as exc:
            key=raw.get("id") if isinstance(raw,dict) else None
            key=_id(key) if isinstance(key,str) and _ID.fullmatch(key) else "invalid"+str(index+1)
            comp=dict(id=key,kind="UNSUPPORTED",label="Ogiltig komponent",requested_kind="INVALID")
            errors.append(dict(id=key,reason=str(exc)))
        key=comp["id"]
        if key in seen:raise ValueError("PANEL_DUPLICATE_COMPONENT")
        seen.add(key);out["components"].append(comp)
        supplied=out["state"].get(key,{})
        if comp["kind"]=="FORM":
            state=deepcopy(supplied)
            for f in comp["fields"]:
                # Defaults initialize new identities. Existing saved values are
                # retained as data even when a changed declaration rejects them.
                if f["id"] not in state:state[f["id"]]=f["default"]
            out["state"][key]=state
        elif comp["kind"]=="SLIDER":
            out["state"][key]=deepcopy(supplied) if supplied else dict(value=comp["default"])
        elif comp["kind"] in ("TABLE","MAP"):
            out["state"][key]=deepcopy(supplied)
            out["state"][key].setdefault("selected_id","")
    # Saved candidates/events are attributed data, never a tool/user authority.
    candidates=value.get("candidates",[])
    if not isinstance(candidates,list) or len(candidates)>32:raise ValueError("PANEL_CANDIDATE_LIMIT")
    for item in candidates:
        if not isinstance(item,dict) or set(item)!={"component_id","field","raw_value","origin"}:raise ValueError("PANEL_CANDIDATE_SCHEMA")
        out["candidates"].append(dict(component_id=_id(item["component_id"]),field=_id(item["field"]),raw_value=deepcopy(item["raw_value"]),origin=_label(item["origin"])))
    events=value.get("events",[])
    if not isinstance(events,list) or len(events)>64:raise ValueError("PANEL_EVENT_LIMIT")
    for event in events:
        if not isinstance(event,dict) or set(event)!={"component_id","field","kind"}:raise ValueError("PANEL_EVENT_SCHEMA")
        out["events"].append(dict(component_id=_id(event["component_id"]),field=_label(event["field"],64,empty=True),kind=_label(event["kind"],40)))
    return out,errors+_state_errors(out)


def _state_errors(doc):
    """Retained source data is not automatically valid input to a new schema."""
    errors=[]
    for comp in doc["components"]:
        state=doc["state"].get(comp["id"],{})
        fields=comp["fields"] if comp["kind"]=="FORM" else [dict(id="value",type="NUMBER",min=comp["min"],max=comp["max"])] if comp["kind"]=="SLIDER" else []
        for field in fields:
            try:_value(field,state.get(field["id"]))
            except ValueError as exc:errors.append(dict(id=comp["id"],field=field["id"],reason=str(exc)))
        if comp["kind"] in ("TABLE","MAP"):
            selection=state.get("selected_id","")
            if not isinstance(selection,str) or selection and not _ID.fullmatch(selection):
                errors.append(dict(id=comp["id"],field="selected_id",reason="PANEL_ID_INVALID"))
    return errors


def _binding(doc):
    return _hash([SCHEMA,CATALOG,ENGINE,doc["components"],doc["source"]])


def _expression(value,state,depth=0,budget=None,invalid_fields=frozenset()):
    budget=budget if budget is not None else [0];budget[0]+=1
    if depth>12 or budget[0]>128 or not isinstance(value,dict):raise ValueError("PANEL_EXPRESSION_LIMIT")
    if set(value)=={"literal"}:return _number(value["literal"])
    if set(value)=={"field"}:
        ref=value["field"]
        if not isinstance(ref,str) or ref.count(".")!=1:raise ValueError("PANEL_FIELD_REFERENCE")
        component,field=ref.split(".");_id(component);_id(field)
        if (component,field) in invalid_fields:raise ValueError("PANEL_SAVED_STATE_INCOMPATIBLE")
        if component not in state or field not in state[component]:raise ValueError("PANEL_FIELD_UNAVAILABLE")
        return _number(state[component][field])
    if set(value)!={"fn","args"} or not isinstance(value["fn"],str) or value["fn"] not in FUNCTIONS or not isinstance(value["args"],list):raise ValueError("PANEL_FUNCTION_UNSUPPORTED")
    op=value["fn"];args=value["args"]
    if not 1<=len(args)<=32 or FUNCTIONS[op] is not None and len(args)!=FUNCTIONS[op]:raise ValueError("PANEL_FUNCTION_ARITY")
    args=[_expression(v,state,depth+1,budget,invalid_fields) for v in args]
    if op=="DIV" and args[1]==0:raise ValueError("PANEL_DIVISION_BY_ZERO")
    return _number(sum(args) if op=="SUM" else args[0]+args[1] if op=="ADD" else args[0]-args[1] if op=="SUB" else args[0]*args[1] if op=="MUL" else args[0]/args[1])


def _view(doc,errors=(),*,recalculate=False):
    doc=deepcopy(doc);rows=[];errors=list(errors)
    state_errors=_state_errors(doc)
    invalid_fields=frozenset((e["id"],e["field"]) for e in state_errors)
    binding=_binding(doc)
    stale_binding=bool(doc["saved_binding"] and doc["saved_binding"]!=binding)
    # Orphaned saved values remain review data, never an implicit declaration
    # that a current expression may bind to after the field was removed.
    expression_state={}
    for declared in doc["components"]:
        names=[f["id"] for f in declared["fields"]] if declared["kind"]=="FORM" else ["value"] if declared["kind"]=="SLIDER" else []
        expression_state[declared["id"]]={name:doc["state"][declared["id"]][name] for name in names if name in doc["state"].get(declared["id"],{})}
    for comp in doc["components"]:
        row=deepcopy(comp);row.update(status="CURRENT",state=deepcopy(doc["state"].get(comp["id"],{})),
                                    read_only=any(e["id"]==comp["id"] for e in state_errors))
        try:
            if comp["kind"]=="UNSUPPORTED":raise ValueError("PANEL_COMPONENT_UNSUPPORTED")
            if comp["kind"]=="RESULT":
                result=_expression(comp["expression"],expression_state,invalid_fields=invalid_fields)
                if stale_binding and not recalculate and comp["id"] in doc["last_results"] and result!=doc["last_results"][comp["id"]]:
                    raise ValueError("PANEL_SAVED_RESULT_STALE")
                doc["last_results"][comp["id"]]=result;row["value"]=result
            if comp["kind"] in ("TABLE","MAP"):
                if comp["data_key"] not in doc["source"]["data"]:raise ValueError("PANEL_DATA_UNAVAILABLE")
                row["rows"]=deepcopy(doc["source"]["data"][comp["data_key"]])
                selected=row["state"].get("selected_id","")
                row["selected_row"]=next((r for r in row["rows"] if r["id"]==selected),None)
                row["selection_status"]="CURRENT" if row["selected_row"] else "MISSING" if selected else "UNSELECTED"
                if comp["kind"]=="MAP":
                    for point in row["rows"]:
                        if not -90<=_number(point.get(comp["latitude"]))<=90 or not -180<=_number(point.get(comp["longitude"]))<=180:raise ValueError("PANEL_COORDINATES_INVALID")
        except ValueError as exc:
            row.update(status="ERROR_RETAINED",reason=str(exc))
            if comp["kind"]=="RESULT":row["value"]=doc["last_results"].get(comp["id"]);row["read_only"]=True
            errors.append(dict(id=comp["id"],reason=str(exc)))
        local=next((e for e in errors if e.get("id")==comp["id"]),None)
        if local and row["status"]=="CURRENT":row.update(status="ERROR_RETAINED",reason=local["reason"])
        rows.append(row)
    if not doc["saved_binding"]:doc["saved_binding"]=binding
    data_revision=_hash(doc["source"]["data"])
    source_matches=doc["source"]["data_revision"]==data_revision
    return dict(schema=SCHEMA,status="PARTIAL" if errors else "READY",catalog_id=CATALOG,engine_version=ENGINE,document=doc,
                revision=_hash(doc),binding=binding,stale=bool(state_errors or doc["saved_binding"] and doc["saved_binding"]!=binding or not source_matches),
                read_only=bool(state_errors),components=rows,errors=errors,
                source=dict(id=doc["source"]["id"],version=doc["source"]["version"],data_revision=data_revision,
                            captured_data_revision=doc["source"]["data_revision"],revision_matches=source_matches,provenance="DECLARED_INPUT_DATA"),
                action_authority="NONE",model_calls=0)


def command(request):
    if not isinstance(request,dict):raise ValueError("PANEL_REQUEST_REQUIRED")
    _bounded(request)
    op=request.get("op")
    if op not in OPERATIONS:raise ValueError("PANEL_OPERATION_UNSUPPORTED")
    if op=="catalog" and set(request)=={"op"}:return catalog()
    doc,errors=_document(request.get("document"))
    current=_view(doc,errors)
    if op=="open" and set(request)=={"op","document"}:return current
    if request.get("expected_revision")!=current["revision"]:
        return dict(current,status="STALE",reason="PANEL_DOCUMENT_CHANGED")
    comp=None
    if op in ("input","extract","apply_candidate"):
        comp=next((c for c in doc["components"] if c["id"]==request.get("component_id")),None)
        if comp is None:raise ValueError("PANEL_COMPONENT_NOT_FOUND")
        field=request.get("field")
        if comp["kind"]=="FORM":
            spec=next((f for f in comp["fields"] if f["id"]==field),None)
        elif comp["kind"]=="SLIDER" and field=="value":spec=dict(type="NUMBER",min=comp["min"],max=comp["max"])
        elif comp["kind"] in ("TABLE","MAP") and field=="selected_id":spec=dict(type="CHOICE",choices=[r["id"] for r in doc["source"]["data"].get(comp["data_key"],[])])
        else:spec=None
        if spec is None:raise ValueError("PANEL_FIELD_NOT_FOUND")
        allowed={"op","document","expected_revision","component_id","field"}
        if op=="extract":
            if set(request)!=allowed|{"raw_value","origin"}:raise ValueError("PANEL_REQUEST_SCHEMA")
            candidate=dict(component_id=comp["id"],field=field,raw_value=deepcopy(request["raw_value"]),origin=_label(request["origin"]))
            doc["candidates"]=[c for c in doc["candidates"] if (c["component_id"],c["field"])!=(comp["id"],field)]+[candidate]
        else:
            candidate=None
            if op=="apply_candidate":
                if set(request)!=allowed:raise ValueError("PANEL_REQUEST_SCHEMA")
                candidate=next((c for c in doc["candidates"] if (c["component_id"],c["field"])==(comp["id"],field)),None)
                if candidate is None:raise ValueError("PANEL_CANDIDATE_NOT_FOUND")
                value=candidate["raw_value"]
            else:
                if set(request)!=allowed|{"value"}:raise ValueError("PANEL_REQUEST_SCHEMA")
                value=request["value"]
            try:value=_value(spec,value)
            except ValueError as exc:return dict(current,status="ERROR_RETAINED",reason=str(exc))
            doc["state"][comp["id"]][field]=value
            if candidate:doc["candidates"].remove(candidate)
        doc["events"]=(doc["events"]+[dict(component_id=comp["id"],field=field,kind=op.upper())])[-64:]
    elif op=="update":
        if set(request)!={"op","document","expected_revision","sequence","patch"}:raise ValueError("PANEL_REQUEST_SCHEMA")
        patch=request["patch"];seq=request["sequence"];digest=_hash([seq,patch])
        if type(seq) is not int:raise ValueError("PANEL_SEQUENCE")
        if seq==doc["sequence"] and digest==doc["last_patch"]:return current
        if seq!=doc["sequence"]+1:return dict(current,status="ERROR_RETAINED",reason="PANEL_SEQUENCE_CONFLICT")
        if not isinstance(patch,dict) or set(patch)-{"components","source","title"}:raise ValueError("PANEL_PATCH_SCHEMA")
        if "components" in patch:
            if not isinstance(patch["components"],list):raise ValueError("PANEL_COMPLETE_COMPONENTS_REQUIRED")
            positions={c["id"]:i for i,c in enumerate(doc["components"])};seen=set()
            raw_ids=[c.get("id") for c in patch["components"] if isinstance(c,dict) and isinstance(c.get("id"),str)]
            if len(set(raw_ids))!=len(raw_ids):raise ValueError("PANEL_DUPLICATE_COMPONENT")
            for incoming in patch["components"]:
                try:
                    new=_component(incoming)
                    if new["id"] in seen:raise ValueError("PANEL_DUPLICATE_COMPONENT")
                    if new["kind"]=="UNSUPPORTED" and new["id"] in positions and doc["components"][positions[new["id"]]]["kind"]!="UNSUPPORTED":
                        raise ValueError("PANEL_COMPONENT_UNSUPPORTED")
                    if new["id"] in positions and doc["components"][positions[new["id"]]]["kind"] not in (new["kind"],"UNSUPPORTED"):
                        raise ValueError("PANEL_COMPONENT_KIND_CHANGED")
                    state=doc["state"].get(new["id"],{})
                    if new["kind"]=="FORM":
                        for field in new["fields"]:
                            if field["id"] in state:_value(field,state[field["id"]])
                    elif new["kind"]=="SLIDER" and "value" in state:
                        _value(dict(type="NUMBER",min=new["min"],max=new["max"]),state["value"])
                    seen.add(new["id"])
                    if new["id"] in positions:doc["components"][positions[new["id"]]]=new
                    else:positions[new["id"]]=len(doc["components"]);doc["components"].append(new)
                except ValueError as exc:errors.append(dict(id=incoming.get("id","") if isinstance(incoming,dict) else "",reason=str(exc)))
        for key in ("source","title"):
            if key in patch:doc[key]=deepcopy(patch[key])
        doc.update(sequence=seq,last_patch=digest)
        doc["events"]=(doc["events"]+[dict(component_id=doc["id"],field="",kind="UPDATE")])[-64:]
    elif op=="export":
        if set(request)!={"op","document","expected_revision"}:raise ValueError("PANEL_REQUEST_SCHEMA")
        # A save preserves incompatible original state/results and its stale
        # binding. Only explicit valid corrections can make this rebindable.
        if not _state_errors(doc):
            doc["source"]["data_revision"]=_hash(doc["source"]["data"])
            doc["saved_binding"]=_binding(doc)
    else:raise ValueError("PANEL_OPERATION_UNSUPPORTED")
    doc,validation=_document(doc)
    result=_view(doc,errors+validation,recalculate=op in ("input","apply_candidate","update","export"))
    if op=="export":result["json"]=_json(result["document"])
    return result


def json_command(raw):
    def pairs(items):
        out={}
        for key,value in items:
            if key in out:raise ValueError("PANEL_DUPLICATE_KEY")
            out[key]=value
        return out
    try:
        if not isinstance(raw,str) or len(raw.encode("utf-8"))>MAX_BYTES:raise ValueError("PANEL_BYTE_LIMIT")
        result=command(json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("PANEL_NUMBER_INVALID"))))
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError,UnicodeError) as exc:
        reason=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[A-Z][A-Z0-9_]{1,90}",str(exc)) else type(exc).__name__
        result=dict(schema=SCHEMA,status="ERROR_RETAINED",reason=reason,action_authority="NONE",model_calls=0)
    return _json(result)
