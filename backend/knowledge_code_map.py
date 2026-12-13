"""Bounded, deterministic Python source maps. No imports or target execution."""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

from backend import knowledge_atlas
from backend.platform_files import atomic_replace, is_link

SCHEMA = "gg.knowledge-code-map.v1"
MAX_FILES = 1000
MAX_ENTRIES = 20000
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_DEFINITIONS = 30000
MAX_IMPORTS = 30000
MAX_OUTPUT_BYTES = 8 * 1024 * 1024
MAX_PART_BYTES = 1_600_000


def _result(status, **values):
    return {"schema": SCHEMA, "status": status, "model_calls": 0,
            "target_executed": False, **values}


class _Structure(ast.NodeVisitor):
    def __init__(self):
        self.definitions = []
        self.imports = []
        self.scope = []
        self.calls = []
        self.bindings = []
        self.frames = []
        self.unknown_lexical_binding = 0
        self.conditional = 0

    def _definition(self, node, kind):
        self.definitions.append({"name": ".".join(self.scope + [node.name]), "kind": kind,
                                 "line": node.lineno, "end_line": node.end_lineno,
                                 "signature": _signature(node), "test_naming": node.name.startswith("test_"),
                                 "patterns": ["ASYNC_WITHOUT_TRY"] if isinstance(node, ast.AsyncFunctionDef) and _without_try(node) else []})
        # Defaults, decorators, bases and annotations belong to the enclosing
        # declaration scope, not the new function/class body namespace.
        expressions=list(node.decorator_list)
        if isinstance(node,ast.ClassDef):
            expressions+=node.bases+[item.value for item in node.keywords]
        else:
            arguments=node.args.posonlyargs+node.args.args+node.args.kwonlyargs+([node.args.vararg] if node.args.vararg else [])+([node.args.kwarg] if node.args.kwarg else [])
            expressions+=node.args.defaults+[item for item in node.args.kw_defaults if item is not None]+[arg.annotation for arg in arguments if arg.annotation is not None]+([node.returns] if node.returns is not None else [])
        for expression in expressions:self.visit(expression)
        self.scope.append(node.name)
        self.frames.append(dict(name=".".join(self.scope),kind=kind))
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            args=node.args.posonlyargs+node.args.args+node.args.kwonlyargs+([node.args.vararg] if node.args.vararg else [])+([node.args.kwarg] if node.args.kwarg else [])
            for arg in args:self.bindings.append(dict(name=arg.arg,scope=".".join(self.scope),line=node.lineno,kind="PARAMETER"))
        for statement in node.body:self.visit(statement)
        self.scope.pop()
        self.frames.pop()

    def visit_ClassDef(self, node):
        self._definition(node, "CLASS")

    def visit_FunctionDef(self, node):
        self._definition(node, "FUNCTION")

    def visit_AsyncFunctionDef(self, node):
        self._definition(node, "ASYNC_FUNCTION")

    def _conditional(self, node):
        self.conditional += 1
        self.generic_visit(node)
        self.conditional -= 1

    visit_If = _conditional
    visit_Try = _conditional
    visit_TryStar = _conditional
    visit_For = _conditional
    visit_AsyncFor = _conditional
    visit_While = _conditional
    visit_Match = _conditional

    def visit_Import(self, node):
        for name in node.names:
            self.imports.append({"module": name.name, "member": "", "level": 0,
                                 "line": node.lineno, "conditional": bool(self.conditional),
                                 "scope": ".".join(self.scope), "form": "IMPORT", "binding": name.asname or name.name.split(".")[0]})

    def visit_ImportFrom(self, node):
        for name in node.names:
            self.imports.append({"module": node.module or "", "member": name.name,
                                 "level": node.level, "line": node.lineno,
                                 "conditional": bool(self.conditional),
                                 "scope": ".".join(self.scope), "form": "FROM", "binding": name.asname or name.name})

    def visit_Call(self, node):
        if len(self.calls)>=MAX_IMPORTS:raise ValueError("CODE_MAP_STRUCTURE_LIMIT")
        self.calls.append(dict(callee=ast.unparse(node.func)[:160],line=node.lineno,end_line=node.end_lineno,scope=".".join(self.scope),lexical_scopes=list(self.frames),lexical_binding_unknown=bool(self.unknown_lexical_binding)))
        self.generic_visit(node)

    def visit_Name(self,node):
        if isinstance(node.ctx,ast.Store):
            if len(self.bindings)>=MAX_IMPORTS:raise ValueError("CODE_MAP_STRUCTURE_LIMIT")
            self.bindings.append(dict(name=node.id,scope=".".join(self.scope),line=node.lineno,kind="ASSIGNMENT"))

    def visit_Lambda(self,node):
        # A lambda introduces another lexical scope. Conservatively expose its
        # calls as unresolved rather than infer a free-name binding.
        self.unknown_lexical_binding+=1
        self.generic_visit(node)
        self.unknown_lexical_binding-=1

    visit_ListComp=visit_Lambda
    visit_SetComp=visit_Lambda
    visit_DictComp=visit_Lambda
    visit_GeneratorExp=visit_Lambda

    def _capture(self,name,node,kind):
        if name:
            if len(self.bindings)>=MAX_IMPORTS:raise ValueError("CODE_MAP_STRUCTURE_LIMIT")
            self.bindings.append(dict(name=name,scope=".".join(self.scope),line=node.lineno,kind=kind))

    def visit_ExceptHandler(self,node):
        self._capture(node.name,node,"EXCEPT_BINDING")
        self.generic_visit(node)

    def visit_MatchAs(self,node):
        self._capture(node.name,node,"MATCH_BINDING")
        self.generic_visit(node)

    def visit_MatchStar(self,node):
        self._capture(node.name,node,"MATCH_BINDING")
        self.generic_visit(node)

    def visit_MatchMapping(self,node):
        self._capture(node.rest,node,"MATCH_BINDING")
        self.generic_visit(node)


def _directory_read_failed(error):
    # os.walk otherwise omits unreadable directories without reporting them.
    raise ValueError("CODE_MAP_DIRECTORY_READ_FAILED") from error


def build(path, *, cancelled=None, previous=None, priority="", on_inventory=None, on_module=None, navigation=False):
    """Map one explicitly selected directory or Python file within hard bounds.

    Edges identify syntactic import statements, not runtime dependencies or
    reachability. External and unresolved imports remain visible on each file.
    """
    try:
        selected = knowledge_atlas._valid_input(path)
        if not selected.is_dir() and (not selected.is_file() or selected.suffix != ".py"):
            raise ValueError("PYTHON_FILE_OR_DIRECTORY_REQUIRED")
        base = selected if selected.is_dir() else selected.parent
        paths = []
        entries = 0
        if selected.is_file():
            paths = [selected]
        else:
            walk = iter(os.walk(base, followlinks=False, onerror=_directory_read_failed))
            while True:
                # Check before advancing: os.walk scans the next directory
                # when its iterator resumes, even if that directory is empty.
                if cancelled and cancelled():
                    return _result("CANCELLED")
                try:
                    directory, dirs, names = next(walk)
                except StopIteration:
                    break
                entries += len(dirs) + len(names)
                if entries > MAX_ENTRIES:
                    raise ValueError("CODE_MAP_DIRECTORY_ENTRY_LIMIT")
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and
                                 d.casefold() not in knowledge_atlas.SKIP_DIRS and
                                 not is_link(Path(directory) / d))
                for name in sorted(names):
                    candidate = Path(directory) / name
                    if candidate.suffix != ".py" or name.startswith(".") or is_link(candidate):
                        continue
                    paths.append(candidate)
                    if len(paths) > MAX_FILES:
                        raise ValueError("CODE_MAP_FILE_LIMIT")
        if not paths:
            raise ValueError("NO_PYTHON_FILES")
        if on_inventory:on_inventory(paths)
        modules = []
        old = {row["file"]: row for row in (previous or {}).get("modules", [])}
        reused = []
        total = definitions = imports = 0
        parse_errors = []
        for source in sorted(paths, key=lambda source:(bool(priority) and not (source.relative_to(base).as_posix()==priority or source.relative_to(base).as_posix().startswith(priority.rstrip("/")+"/")),source.as_posix())):
            if cancelled and cancelled():
                return _result("CANCELLED")
            if is_link(source) or not source.is_relative_to(base):
                raise ValueError("LINKED_INPUT_NOT_ALLOWED")
            if source.stat().st_size > MAX_FILE_BYTES:
                raise ValueError("CODE_MAP_FILE_SIZE_LIMIT")
            data, _ = _raw(base, source.relative_to(base).as_posix())
            if len(data) > MAX_FILE_BYTES:
                raise ValueError("CODE_MAP_FILE_SIZE_LIMIT")
            total += len(data)
            if total > MAX_TOTAL_BYTES:
                raise ValueError("CODE_MAP_TOTAL_SIZE_LIMIT")
            relative = source.relative_to(base).as_posix()
            row = {"file": relative, "revision": hashlib.sha256(data).hexdigest(),
                   "definitions": [], "imports": []}
            cached = old.get(relative)
            try:
                if cached and cached.get("parser_revision") == PARSER_REVISION and cached["revision"] == row["revision"] and not cached.get("parse_error"):
                    row = copy.deepcopy(cached)
                    reused.append(relative)
                    for entry in row["imports"]:
                        entry.pop("resolution", None);entry.pop("resolved_file", None)
                    definitions += len(row["definitions"]);imports += len(row["imports"])
                    modules.append(row)
                    if on_module:on_module(row)
                    continue
                tree = ast.parse(data, filename=relative)
                visitor = _Structure()
                visitor.visit(tree)
                row.update(definitions=visitor.definitions, imports=visitor.imports)
                if navigation:
                    row["calls"]=visitor.calls
                    row["bindings"]=visitor.bindings
                    _facts(row,data)
                else:
                    # Preserve the original v1 map/part-size contract. Rich
                    # navigation evidence is explicit, never inflated imports.
                    row["definitions"]=[{key:item[key] for key in ("name","kind","line","end_line")} for item in row["definitions"]]
                    for entry in row["imports"]:entry.pop("binding",None)
                definitions += len(visitor.definitions)
                imports += len(visitor.imports)
                if definitions > MAX_DEFINITIONS or imports > MAX_IMPORTS:
                    raise ValueError("CODE_MAP_STRUCTURE_LIMIT")
            except (SyntaxError, UnicodeError, RecursionError) as exc:
                row["parse_error"] = type(exc).__name__
                parse_errors.append({"file": relative, "reason": type(exc).__name__,
                                     "line": getattr(exc, "lineno", None)})
            modules.append(row)
            if on_module:on_module(row)
        lookup = {}
        for row in modules:
            parts = Path(row["file"]).with_suffix("").parts
            name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
            row["module"] = name
            lookup[name] = row["file"]
            lookup[base.name + ("." + name if name else "")] = row["file"]
        edges = []
        for row in modules:
            package = row["module"].split(".")
            if Path(row["file"]).stem != "__init__":
                package = package[:-1]
            for entry in row["imports"]:
                module = entry["module"]
                if entry["level"]:
                    level = entry["level"] - 1
                    if level > len(package):
                        entry["resolved_file"] = ""
                        entry["resolution"] = "RELATIVE_IMPORT_OUTSIDE_SCOPE"
                        continue
                    prefix = package[:len(package) - level] if level <= len(package) else []
                    module = ".".join(prefix + ([module] if module else []))
                candidates = [module]
                if entry["form"] == "FROM" and entry["member"] != "*":
                    candidates.insert(0, module + ("." if module else "") + entry["member"])
                target = next((lookup[x] for x in candidates if x in lookup), "")
                entry["resolved_file"] = target
                if target:
                    edges.append({"source": row["file"], "target": target, "line": entry["line"],
                                  "relation_type": "PYTHON_IMPORT", "provenance": "AST_STRUCTURE",
                                  "conditional": entry["conditional"], "scope": entry["scope"]})
        value = _result("MAP_INCOMPLETE" if parse_errors else "MAP_READY", root=str(base),
                        modules=modules, edges=edges, parse_errors=parse_errors, reused_files=reused,
                        counts={"files": len(modules), "definitions": definitions,
                                "imports": imports, "resolved_edges": len(edges)},
                        limitations=["Syntactic structure only; no target imports or execution.",
                                     "Dynamic imports and runtime reachability are not established.",
                                     "Conditional and local imports may never execute."])
        if len(json.dumps(value, ensure_ascii=False).encode("utf-8")) > MAX_OUTPUT_BYTES:
            raise ValueError("CODE_MAP_OUTPUT_LIMIT")
        return value
    except (OSError, ValueError, TypeError) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


def _parts(value):
    by_source = {}
    for edge in value["edges"]:
        by_source.setdefault(edge["source"], []).append(edge)
    groups = []
    group = []
    used = 4096
    for row in value["modules"]:
        size = len(json.dumps([row, by_source.get(row["file"], [])], ensure_ascii=False).encode("utf-8"))
        if size + 4096 > MAX_PART_BYTES:
            raise ValueError("CODE_MAP_MODULE_OUTPUT_LIMIT")
        if group and used + size > MAX_PART_BYTES:
            groups.append(group)
            group, used = [], 4096
        group.append(row)
        used += size
    if group:
        groups.append(group)
    if len(groups) > 32:
        raise ValueError("CODE_MAP_PART_LIMIT")
    values = []
    for index, modules in enumerate(groups, 1):
        files = {m["file"] for m in modules}
        edges = [e for e in value["edges"] if e["source"] in files]
        part = {**value, "modules": modules, "edges": edges, "map_counts": value["counts"],
                "part": index, "parts": len(groups),
                "parse_errors": [e for e in value["parse_errors"] if e["file"] in files],
                "counts": {"files": len(modules),
                           "definitions": sum(len(m["definitions"]) for m in modules),
                           "imports": sum(len(m["imports"]) for m in modules), "resolved_edges": len(edges)}}
        if len(json.dumps(part, ensure_ascii=False).encode("utf-8")) > MAX_PART_BYTES:
            raise ValueError("CODE_MAP_PART_OUTPUT_LIMIT")
        values.append(part)
    return values


def import_map(path, *, root=None, cancelled=None):
    """Build/import stable, bounded parts; retiring a part removes stale terms."""
    value = build(path, cancelled=cancelled)
    return _import_built_map(path,value,root=root,cancelled=cancelled)


def _import_built_map(path,value,*,root=None,cancelled=None):
    if value["status"] not in {"MAP_READY", "MAP_INCOMPLETE"}:
        return value
    if cancelled and cancelled():
        return _result("CANCELLED")
    try:
        store = knowledge_atlas._root(root)
        folder = store / "code-maps"
        if is_link(folder):
            raise ValueError("LINKED_STORE_NOT_ALLOWED")
        folder.mkdir(exist_ok=True)
        selected = knowledge_atlas._valid_input(path)
        key = hashlib.sha256(str(selected).encode("utf-8")).hexdigest()[:24]
        project = folder / key
        if is_link(project):
            raise ValueError("LINKED_STORE_NOT_ALLOWED")
        if not project.exists() and sum(p.is_dir() for p in folder.iterdir()) >= 32:
            raise ValueError("CODE_MAP_CACHE_LIMIT")
        parts = _parts(value)
        project.mkdir(exist_ok=True)
        label = re.sub(r"[^\w-]+", "-", selected.stem, flags=re.UNICODE).strip("-")[:80] or "python"
        targets = {project / (label + f"-code-map-part-{index:02}.json"): part
                   for index, part in enumerate(parts, 1)}
        old = list(project.glob("*-code-map-part-*.json"))
        if len(old) > 32:
            raise ValueError("CODE_MAP_PART_LIMIT")
        for target in old:
            if target not in targets:
                targets[target] = _result("RETIRED_PART", root=value["root"], modules=[], edges=[],
                                          reason="This map now uses fewer parts; its former structure is no longer current.")
        if len(targets) > 32:
            raise ValueError("CODE_MAP_PART_LIMIT")
        for target, part in targets.items():
            if cancelled and cancelled():
                return _result("CANCELLED")
            if is_link(target):
                raise ValueError("LINKED_STORE_NOT_ALLOWED")
            staged = project / (uuid.uuid4().hex + ".tmp")
            try:
                staged.write_text(json.dumps(part, ensure_ascii=False, sort_keys=True), encoding="utf-8")
                atomic_replace(staged, target)
            finally:
                staged.unlink(missing_ok=True)
        imported = knowledge_atlas.import_paths([str(p) for p in targets], root=store, cancelled=cancelled)
        if imported["status"] in {"ERROR", "CANCELLED"}:
            return imported
        return _result("CODE_MAP_IMPORTED", counts=value["counts"], parts=len(parts), parse_errors=value["parse_errors"],
                       map_status=value["status"], imported=imported)
    except (OSError, ValueError) as exc:
        return _result("ERROR", reason=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)


# Source navigation extends this module's original AST parser and code-maps
# cache. There is no target import, execution, language-server or extra DB.
import copy
import time
import tokenize
import io
from backend import research_repository

NAV_SCHEMA='gg.code-navigation.v1'
PARSER_REVISION='python-ast-source-navigation.2'
FORMATS={'Python (.py)':'AST_DEFINITIONS_IMPORTS_CALL_REFERENCES_TEST_NAMING',
         'Python dynamic calls':'UNRESOLVED_NO_RUNTIME_PROOF',
         'JavaScript/TypeScript/QML/C/C++/Rust/Go/other':'NO_AST_NAVIGATION; use RESEARCH repository read set'}

def _without_try(node):
 stack=list(node.body)
 while stack:
  child=stack.pop()
  if isinstance(child,(ast.Try,ast.TryStar)):return False
  if not isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
   stack.extend(ast.iter_child_nodes(child))
 return True

def _signature(node):
 if isinstance(node,ast.ClassDef):return 'class '+node.name+'('+', '.join(ast.unparse(n) for n in node.bases)+')'
 return ('async def ' if isinstance(node,ast.AsyncFunctionDef) else 'def ')+node.name+'('+ast.unparse(node.args)+')'+(' -> '+ast.unparse(node.returns) if node.returns else '')

def _source_copy(text):
 """Existing research redaction, with original line separators preserved.

 Original bytes and their SHA are never rewritten. Multi-line private-key
 blocks are masked before the existing redactor so line numbers cannot shift.
 """
 from backend.research_workbench import _redact
 pattern=r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|$)'
 masked=re.sub(pattern,lambda match:'[PRIVATE KEY REDACTED]'+''.join(re.findall(r'\r\n|\r|\n',match.group())),text,flags=re.I|re.S)
 safe=_redact(masked)
 if re.findall(r'\r\n|\r|\n',safe)!=re.findall(r'\r\n|\r|\n',text):raise ValueError('CODE_NAV_REDACTION_LINE_MISMATCH')
 return safe,dict(redacted=safe!=text,provenance='REDACTED_SOURCE_COPY' if safe!=text else 'EXACT_SOURCE_COPY',
  policy='RESEARCH_WORKBENCH_REDACTION',original_line_numbers_preserved=True,copy_sha256=hashlib.sha256(safe.encode('utf-8')).hexdigest())

def _facts(row,data):
 encoding,_=tokenize.detect_encoding(io.BytesIO(data).readline)
 text,redaction=_source_copy(data.decode(encoding));lines=text.splitlines(keepends=True)
 counts={}
 for definition in row['definitions']:
  identity=definition['kind']+':'+definition['name'];counts[identity]=counts.get(identity,0)+1
  definition['id']='symbol:'+row['file']+':'+identity+':'+str(counts[identity])
  definition['signature'],signature_redaction=_source_copy(definition['signature'])
  definition['excerpt_provenance']=redaction['provenance']
  definition['signature_provenance']=signature_redaction['provenance']
  start=definition['line'];end=min(definition['end_line'],start+7)
  definition['excerpt']=''.join(lines[start-1:end])[:2400]
  definition['excerpt_end_line']=start+definition['excerpt'].count('\n')-int(definition['excerpt'].endswith('\n'))
 row['parser_revision']=PARSER_REVISION
 row['source_copy']=redaction
 row['header']=''.join(lines[:4])[:1200]
 counts={}
 for call in row.get('calls',[]):
  call['callee'],callee_redaction=_source_copy(call['callee'])
  call['excerpt_provenance']=redaction['provenance']
  call['callee_provenance']=callee_redaction['provenance']
  identity=call['scope']+':'+call['callee'];counts[identity]=counts.get(identity,0)+1
  call['id']='call:'+row['file']+':'+identity+':'+str(counts[identity])
  call['excerpt']=''.join(lines[call['line']-1:min(call['end_line'],call['line']+3)])[:1200]
 return row

def _nav_result(status,**values):return dict(schema=NAV_SCHEMA,status=status,target_executed=False,model_calls=0,network='NONE',**values)

def _selected(path):
 selected=knowledge_atlas._valid_input(path)
 if not selected.is_dir():raise ValueError('CODE_NAV_PROJECT_DIRECTORY_REQUIRED')
 return selected

def _cache(path,root,create=False):
 selected=_selected(path);folder=knowledge_atlas._root(root)/'code-maps'
 if is_link(folder):raise ValueError('LINKED_STORE_NOT_ALLOWED')
 key=hashlib.sha256(str(selected).encode()).hexdigest()[:24];project=folder/key
 if is_link(project):raise ValueError('LINKED_STORE_NOT_ALLOWED')
 if create:
  folder.mkdir(exist_ok=True)
  if not project.exists() and sum(p.is_dir() for p in folder.iterdir())>=32:raise ValueError('CODE_MAP_CACHE_LIMIT')
  project.mkdir(exist_ok=True)
 return selected,project/'navigation.json'

def _load(path,root):
 selected,target=_cache(path,root)
 if is_link(target) or not target.is_file() or target.stat().st_size>MAX_OUTPUT_BYTES:raise ValueError('CODE_NAV_INDEX_REQUIRED')
 value=json.loads(target.read_text(encoding='utf-8'))
 if not isinstance(value,dict) or value.get('schema')!=NAV_SCHEMA or value.get('path')!=str(selected):raise ValueError('CODE_NAV_CACHE_INVALID')
 if value.get('parser_revision')!=PARSER_REVISION:raise ValueError('CODE_NAV_PARSER_CHANGED')
 digest=value.pop('cache_digest',None)
 if digest!=hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest():raise ValueError('CODE_NAV_CACHE_CHANGED')
 return selected,target,value

def _write(target,value,root,cancelled=None):
 value=dict(value)
 value['cache_digest']=hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
 raw=json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False).encode('utf-8')
 if len(raw)>MAX_OUTPUT_BYTES:raise ValueError('CODE_NAV_OUTPUT_LIMIT')
 temporary=target.with_name(uuid.uuid4().hex+'.tmp')
 try:
  with knowledge_atlas._LOCK,knowledge_atlas._db(root) as db:
   knowledge_atlas._store_limit(db,knowledge_atlas._root(root),len(raw))
   if cancelled and cancelled():raise ValueError('CODE_NAV_CANCELLED')
   temporary.write_bytes(raw);atomic_replace(temporary,target)
 finally:temporary.unlink(missing_ok=True)

def _raw(base,relative,expected=''):
 if not isinstance(relative,str) or not relative or '\\' in relative or Path(relative).is_absolute() or '..' in Path(relative).parts:raise ValueError('CODE_NAV_FILE_INVALID')
 candidate=base/relative
 if any(part.startswith('.') or part.casefold() in knowledge_atlas.SKIP_DIRS or research_repository.PRIVATE_NAME.search(part) for part in Path(relative).parts):raise ValueError('CODE_NAV_PRIVATE_PATH')
 observed=candidate.stat(follow_symlinks=False)
 data,text=research_repository._read(candidate,base,observed,MAX_FILE_BYTES)
 if expected and hashlib.sha256(data).hexdigest()!=expected:raise ValueError('CODE_NAV_SOURCE_CHANGED')
 return data,text

def _nodes(value):
 nodes=[]
 for row in value['modules']:
  base=dict(file=row['file'],revision=row['revision'],evidence='PYTHON_AST_SOURCE',runtime='NOT_ESTABLISHED',excerpt_provenance=row.get('source_copy',{}).get('provenance','EXACT_SOURCE_COPY'))
  nodes.append(dict(base,id='file:'+row['file'],name=row['file'],kind='FILE',line=1,end_line=max(1,row.get('header','').count('\n')),excerpt=row.get('header',''),signature=''))
  for definition in row['definitions']:nodes.append(dict(base,**definition))
  for call in row.get('calls',[]):nodes.append(dict(base,**call,name=call['callee'],kind='TEST_CALL' if call['scope'].split('.')[-1].startswith('test_') else 'CALL',signature=''))
 return nodes

def _v1_projection(value):
 """Publish through the original importer without inflating its v1 parts."""
 result={k:v for k,v in value.items() if k!='reused_files'}
 result['modules']=[]
 for row in value['modules']:
  projected={k:row[k] for k in ('file','revision','module')}
  projected['definitions']=[{key:item[key] for key in ('name','kind','line','end_line')} for item in row['definitions']]
  projected['imports']=[{key:entry[key] for key in ('module','member','level','line','conditional','scope','form','resolved_file','resolution') if key in entry} for entry in row['imports']]
  result['modules'].append(projected)
 return result

def _links(value):
 modules={m['file']:m for m in value['modules']};definitions={};definition_files={}
 for row in value['modules']:
  for definition in row['definitions']:
   definitions.setdefault((row['file'],definition['name']),[]).append(definition)
   definition_files[definition['id']]=row['file']
 links=[dict(edge,source_id='file:'+edge['source'],target_id='file:'+edge['target'],source_revision=modules[edge['source']]['revision'],target_revision=modules[edge['target']]['revision'],resolution='SOURCE_DECLARED_IMPORT',runtime='NOT_ESTABLISHED') for edge in value['edges']]
 unresolved=[]
 for row in value['modules']:
  for call in row.get('calls',[]):
   callee=call['callee'];candidates=[];scope=call['scope'].split('.') if call['scope'] else []
   frames=call.get('lexical_scopes',[])
   allowed_scopes={frame['name'] for frame in frames if frame['kind']!='CLASS'}|{''}
   if frames and frames[-1]['kind']=='CLASS':allowed_scopes.add(frames[-1]['name'])
   if call.get('lexical_binding_unknown'):
    unresolved.append(dict(source=row['file'],source_revision=row['revision'],line=call['line'],end_line=call['end_line'],callee=callee,scope=call['scope'],runtime='NOT_ESTABLISHED',resolution='LEXICAL_BINDING_UNRESOLVED'))
    continue
   shadowed=any(binding['name']==callee.split('.')[0] and binding['scope'] in allowed_scopes for binding in row.get('bindings',[]))
   if shadowed:
    unresolved.append(dict(source=row['file'],source_revision=row['revision'],line=call['line'],end_line=call['end_line'],callee=callee,scope=call['scope'],runtime='NOT_ESTABLISHED',resolution='ASSIGNED_OR_PARAMETER_BINDING_UNKNOWN'))
    continue
   if re.fullmatch(r'[A-Za-z_]\w*',callee):
    for level in range(len(scope),-1,-1):
     if '.'.join(scope[:level]) not in allowed_scopes:continue
     candidates=definitions.get((row['file'],'.'.join(scope[:level]+[callee])),[])
     if candidates:break
   for entry in row['imports']:
    alias=entry.get('binding','');target=entry.get('resolved_file','')
    if not target or not alias or entry['scope'] not in allowed_scopes:continue
    name=entry['member'] if entry['form']=='FROM' and callee==alias else callee[len(alias)+1:] if callee.startswith(alias+'.') else ''
    if name:candidates+=definitions.get((target,name),[])
   unique={d['id']:d for d in candidates}
   reference=dict(source=row['file'],source_revision=row['revision'],line=call['line'],end_line=call['end_line'],callee=callee,scope=call['scope'],runtime='NOT_ESTABLISHED')
   if len(unique)==1:
    target=next(iter(unique.values()));target_file=definition_files[target['id']]
    links.append(dict(reference,source_id=call['id'],target_id=target['id'],target=target_file,target_revision=modules[target_file]['revision'],target_line=target['line'],relation_type='TEST_CALL_REFERENCE' if call['scope'].split('.')[-1].startswith('test_') else 'CALL_REFERENCE',provenance='AST_SYNTAX_AND_UNAMBIGUOUS_DECLARATION',resolution='SOURCE_REFERENCE_ONLY'))
   else:unresolved.append(dict(reference,resolution='AMBIGUOUS' if unique else 'UNRESOLVED_EXTERNAL_DYNAMIC_OR_BUILTIN'))
 return links,unresolved

def _reference(state,node):
 return dict(project=state['path'],map_revision=state['revision'],node_id=node['id'],file=node['file'],revision=node['revision'],line=node['line'],end_line=node['end_line'])

def _query(state,query='',scope='',budget=12000,pattern=''):
 if not isinstance(query,str) or len(query)>160 or not isinstance(scope,str) or len(scope)>500 or type(budget) is not int or not 512<=budget<=32000:raise ValueError('CODE_NAV_QUERY_INVALID')
 if pattern not in {'','ASYNC_WITHOUT_TRY','ASYNC_FUNCTION','FUNCTION','CLASS'}:raise ValueError('CODE_NAV_PATTERN_UNSUPPORTED')
 if scope and (Path(scope).is_absolute() or '..' in Path(scope).parts):raise ValueError('CODE_NAV_SCOPE_INVALID')
 selected=[]
 for node in state['nodes']:
  if scope and not(node['file']==scope or node['file'].startswith(scope.rstrip('/')+'/')):continue
  if pattern=='ASYNC_WITHOUT_TRY' and pattern not in node.get('patterns',[]):continue
  if pattern and pattern!='ASYNC_WITHOUT_TRY' and node['kind']!=pattern:continue
  if query.casefold() not in (node['name']+' '+node.get('signature','')+' '+node['file']).casefold():continue
  selected.append(node)
 selected.sort(key=lambda n:(n['kind']=='FILE',n['kind'] in {'CALL','TEST_CALL'},not n.get('test_naming',False),n['file'],n['line']))
 evidence=[];used=0
 for node in selected:
  relations=[link for link in state.get('links',[]) if link['source_id']==node['id'] or link['target_id']==node['id']]
  item=dict(reference=_reference(state,node),name=node['name'],kind=node['kind'],signature=node.get('signature',''),excerpt=node['excerpt'],excerpt_provenance=node.get('excerpt_provenance','EXACT_SOURCE_COPY'),signature_provenance=node.get('signature_provenance','EXACT_SOURCE_COPY'),syntax_match=pattern or 'SYMBOL_OR_PATH',parser_fact=True,relations=relations[:4],relations_omitted=max(0,len(relations)-4))
  size=len(json.dumps(item,ensure_ascii=False).encode('utf-8'))
  if used+size>budget:continue
  evidence.append(item);used+=size
 return dict(evidence=evidence,matches=len(selected),omitted=len(selected)-len(evidence),budget_bytes=budget,used_bytes=used,
  planning_summary=dict(text=str(len(selected))+' matching source declarations; use exact references for an answer.',role='SEARCH_PLANNING_ONLY',source_evidence=False),format_matrix=FORMATS)

def _impact(old,new):
 before={m['file']:m['revision'] for m in old.get('map',{}).get('modules',[])};after={m['file']:m['revision'] for m in new['map']['modules']}
 changed={f for f in before.keys()|after.keys() if before.get(f)!=after.get(f)}
 reverse={}
 for link in old.get('links',[])+new['links']:
  reverse.setdefault(link['target'],set()).add(link['source'])
 affected=set(changed);queue=list(changed)
 while queue:
  for item in reverse.get(queue.pop(),()):
   if item not in affected:affected.add(item);queue.append(item)
 previous=[dict(_reference(old,n),state='STALE_DEPENDENCY' if n['file'] not in changed else 'CHANGED_OR_REMOVED_SOURCE') for n in old.get('nodes',[]) if n['file'] in affected]
 oldids={n['id'] for n in old.get('nodes',[])};newids={n['id'] for n in new['nodes']}
 return dict(changed_files=sorted(changed),affected_files=sorted(affected),unchanged_files=sorted(set(after)-changed),removed_files=sorted(set(before)-set(after)),previous_results=previous,
  graph_effect=dict(nodes_before=len(oldids),nodes_after=len(newids),added_node_ids=sorted(newids-oldids),removed_node_ids=sorted(oldids-newids),links_before=len(old.get('links',[])),links_after=len(new['links'])),
  scope='Exact reverse closure of retained source-declared import/call references; dynamic/unresolved dependencies are UNKNOWN')

def navigation_update(path,*,root=None,scope='',query='',budget=12000,focus='',cancelled=None,progress=None):
 started=time.perf_counter();publication=None;cache_published=False
 try:
  selected,target=_cache(path,root,True)
  try:_,_,old=_load(path,root)
  except ValueError as exc:
   if str(exc) not in {'CODE_NAV_INDEX_REQUIRED','CODE_NAV_PARSER_CHANGED'}:raise
   old={}
  inventory=[None];first=[None]
  def inventoried(_paths):inventory[0]=time.perf_counter()
  def parsed(row):
   if first[0] is not None:return
   temporary=dict(path=str(selected),revision='PREVIEW',nodes=_nodes(dict(modules=[row])))
   result=_query(temporary,query,scope,budget)
   if result['evidence']:
    first[0]=time.perf_counter()
    if progress:progress(_nav_result('CODE_NAV_FIRST_USABLE',phase='PREVIEW_ONLY',**result))
  value=build(selected,cancelled=cancelled,previous=old.get('map'),priority=scope,on_inventory=inventoried,on_module=parsed,navigation=True)
  parsed_at=time.perf_counter()
  if value['status'] not in {'MAP_READY','MAP_INCOMPLETE'}:return value
  links,unresolved=_links(value)
  revision=hashlib.sha256(json.dumps([PARSER_REVISION,{k:v for k,v in value.items() if k!='reused_files'}],sort_keys=True).encode()).hexdigest()
  new=dict(schema=NAV_SCHEMA,parser_revision=PARSER_REVISION,path=str(selected),revision=revision,map=value,nodes=_nodes(value),links=links,unresolved=unresolved,focus=focus or old.get('focus',''),tour=old.get('tour'),documentation_receipts=old.get('documentation_receipts',{}))
  new['impact']=_impact(old,new);ids={n['id'] for n in new['nodes']}
  documentation_results=[]
  for module,receipt in new['documentation_receipts'].items():
   try:
    _raw(selected,receipt['document']['file'],receipt['document']['revision']);_raw(selected,receipt['dependency']['file'],receipt['dependency']['revision']);status='CURRENT'
   except (ValueError,OSError):status='STALE_DOCUMENTATION_OR_DEPENDENCY'
   documentation_results.append(dict(module=module,status=status,**receipt))
  new['impact']['documentation_results']=documentation_results
  new['focus_state']='RESOLVED' if new['focus'] in ids else 'UNRESOLVED' if new['focus'] else 'NONE'
  for row in value['modules']:_raw(selected,row['file'],row['revision'])
  dependency_at=time.perf_counter();inventory_end=inventory[0] or started
  new['timings']=dict(inventory_ms=round((inventory_end-started)*1000,3),parsing_ms=round((parsed_at-inventory_end)*1000,3),dependency_ms=round((dependency_at-parsed_at)*1000,3),first_usable_ms=None if first[0] is None else round((first[0]-started)*1000,3),complete_ms=round((dependency_at-started)*1000,3))
  publication=_import_built_map(selected,_v1_projection(value),root=root,cancelled=cancelled)
  if publication.get('status')!='CODE_MAP_IMPORTED' or publication.get('imported',{}).get('errors',0):
   return _nav_result('ERROR',reason='CODE_NAV_ATLAS_PUBLICATION_FAILED',atlas_publication=publication,nav_cache_published=False)
  new['atlas_publication']=publication
  _write(target,new,root,cancelled)
  cache_published=True
  return _nav_result('CODE_NAV_READY',state=new,context=_query(new,query,scope,budget),limitations=value['limitations']+['Call links are source references, not executed calls. Test roles follow naming, not test results.'])
 except (OSError,ValueError,TypeError,KeyError,UnicodeError,RecursionError) as exc:return _nav_result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__,atlas_publication=publication,nav_cache_published=cache_published)

def navigation_query(path,*,root=None,query='',scope='',budget=12000,pattern=''):
 try:
  _,_,state=_load(path,root)
  return _nav_result('CODE_NAV_QUERY',map_revision=state['revision'],**_query(state,query,scope,budget,pattern))
 except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:return _nav_result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__)

def navigation_open(reference,*,root=None):
 try:
  if not isinstance(reference,dict):raise ValueError('CODE_NAV_REFERENCE_INVALID')
  selected,_,state=_load(reference.get('project'),root)
  node=next((n for n in state['nodes'] if n['id']==reference.get('node_id')),None)
  if node is None or reference!=_reference(state,node):raise ValueError('CODE_NAV_REFERENCE_STALE')
  _,text=_raw(selected,node['file'],node['revision']);text,copy_provenance=_source_copy(text)
  document=dict(source=str(selected/node['file']),label=node['file'],text=text,revision=node['revision'],editable=False,links=[],codeMapReference=reference,source_copy=copy_provenance)
  return _nav_result('CODE_NAV_SOURCE',document=document,reference=reference)
 except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:return _nav_result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__)

def navigation_docs(path,module,*,root=None):
 try:
  selected,target,state=_load(path,root)
  if not isinstance(module,str) or not re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*',module):raise ValueError('CODE_NAV_MODULE_INVALID')
  _,text=_raw(selected,'code-map-docs.json');manifest=json.loads(text)
  if not isinstance(manifest,dict) or manifest.get('schema')!='gg.code-map-docs.v1' or not isinstance(manifest.get('entries'),list) or len(manifest['entries'])>128 or any(not isinstance(item,dict) for item in manifest['entries']):raise ValueError('CODE_NAV_DOC_MANIFEST_INVALID')
  entries=[v for v in manifest['entries'] if v.get('module')==module]
  if len(entries)!=1:raise ValueError('CODE_NAV_DOC_MODULE_UNKNOWN_OR_AMBIGUOUS')
  item=entries[0];version=item.get('version','');package=item.get('package','')
  if not isinstance(version,str) or not re.fullmatch(r'[A-Za-z0-9_.+-]{1,80}',version) or not isinstance(package,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',package):raise ValueError('CODE_NAV_DOC_VERSION_INVALID')
  if any(not isinstance(item.get(key),str) or re.fullmatch(r'[0-9a-f]{64}',item[key]) is None for key in ('dependency_revision','document_revision')):raise ValueError('CODE_NAV_DOC_REVISION_REQUIRED')
  dep,declared=_raw(selected,item['dependency_file'],item['dependency_revision'])
  if not any(line.strip()==package+'=='+version for line in declared.splitlines()):raise ValueError('CODE_NAV_DOC_DEPENDENCY_VERSION_UNPROVEN')
  data,content=_raw(selected,item['document'],item['document_revision'])
  content,copy_provenance=_source_copy(content)
  document=dict(file=item['document'],revision=hashlib.sha256(data).hexdigest(),text=content,source_copy=copy_provenance);dependency=dict(file=item['dependency_file'],revision=hashlib.sha256(dep).hexdigest())
  state.setdefault('documentation_receipts',{})[module]=dict(package=package,version=version,document={k:document[k] for k in ('file','revision')},dependency=dependency)
  _write(target,state,root)
  return _nav_result('CODE_NAV_DOCUMENTATION',module=module,package=package,version=version,version_basis='EXACT_LOCAL_REQUIREMENTS_PIN_NOT_INSTALLED_RUNTIME',document=document,dependency=dependency,map_revision=state['revision'],authority='SOURCE_REFERENCE_ONLY')
 except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:return _nav_result('CODE_NAV_DOCUMENTATION_UNKNOWN',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__,module=module)

def navigation_tour(path,*,root=None,start='',move=0,summary=''):
 try:
  _,target,state=_load(path,root)
  if type(move) is not int or move not in {-1,0,1} or not isinstance(summary,str) or len(summary)>2000:raise ValueError('CODE_NAV_TOUR_INVALID')
  summary,summary_copy=_source_copy(summary)
  if start:
   selected=next((n for n in state['nodes'] if n['id']==start),None)
   if selected is None:raise ValueError('CODE_NAV_TOUR_START_UNKNOWN')
   deps={row['file']:set() for row in state['map']['modules']}
   for link in state['links']:
    if link['source']!=link['target']:deps[link['source']].add(link['target'])
   order=[];cycles=[];visited=set();active=[];omitted=[0]
   def visit(file):
    if file in visited:return
    active.append(file);stack=[(file,iter(sorted(deps[file])))]
    while stack:
     current,children=stack[-1]
     try:child=next(children)
     except StopIteration:
      stack.pop();active.pop();visited.add(current);order.append(current);continue
     if child in active:
      cycle=active[active.index(child):]+[child]
      if len(cycles)<64:
       if cycle not in cycles:cycles.append(cycle)
      else:omitted[0]+=1
     elif child not in visited:
      active.append(child);stack.append((child,iter(sorted(deps[child]))))
   visit(selected['file'])
   for link in state['links']:
    if link['relation_type']=='TEST_CALL_REFERENCE' and link['target']==selected['file']:visit(link['source'])
   steps=[]
   for file in order:
    node=next((n for n in state['nodes'] if n['file']==file and n['id']==start),None) or next(n for n in state['nodes'] if n['id']=='file:'+file)
    steps.append(dict(reference=_reference(state,node),parser_facts=[dict(relation=e['relation_type'],line=e['line'],target=e['target'],target_revision=e['target_revision']) for e in state['links'] if e['source']==file],summary=dict(text=summary if file==selected['file'] else '',role='AUTHOR_SUMMARY_NOT_EVIDENCE',redacted=summary_copy['redacted']),deepening='Open complete revision-bound source copy; redactions are explicit and unresolved calls remain unknown.'))
   state['tour']=dict(map_revision=state['revision'],steps=steps,index=0,cycles=cycles,cycles_omitted=omitted[0],basis='SOURCE_DECLARED_DEPENDENCIES_NOT_RUNTIME',unresolved_calls=state['unresolved'])
  tour=state.get('tour')
  if not tour:raise ValueError('CODE_NAV_TOUR_REQUIRED')
  if tour['map_revision']!=state['revision']:raise ValueError('CODE_NAV_TOUR_STALE_REBUILD_REQUIRED')
  tour['index']=max(0,min(len(tour['steps'])-1,tour['index']+move));state['focus']=tour['steps'][tour['index']]['reference']['node_id']
  _write(target,state,root)
  return _nav_result('CODE_NAV_TOUR',tour=tour,step=tour['steps'][tour['index']])
 except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:return _nav_result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__)

def navigation_compare(path,query,target_id,*,root=None,budget=12000):
 try:
  _,_,state=_load(path,root);nodes=state['nodes'];digest=hashlib.sha256(json.dumps([state['revision'],query,target_id,budget]).encode()).hexdigest()
  _query(state,query,'',budget)
  if not isinstance(target_id,str):raise ValueError('CODE_NAV_QUERY_INVALID')
  results=[]
  for component in ('SOURCE_TEXT_SCAN','DEFINITION_SIGNATURE_PRIORITY'):
   started=time.perf_counter()
   chosen=([n for n in nodes if query.casefold() in (n['file']+' '+n['excerpt']).casefold()] if component=='SOURCE_TEXT_SCAN' else [n for n in nodes if query.casefold() in (n['name']+' '+n.get('signature','')+' '+n['file']).casefold()])
   if component!='SOURCE_TEXT_SCAN':chosen.sort(key=lambda n:(n['kind']=='FILE',n['file'],n['line']))
   refs=[];used=0
   for node in chosen:
    item=dict(reference=_reference(state,node),excerpt=node['excerpt'],excerpt_provenance=node.get('excerpt_provenance','EXACT_SOURCE_COPY'));cost=len(json.dumps(item).encode())
    if used+cost<=budget:refs.append(item);used+=cost
   ids=[r['reference']['node_id'] for r in refs]
   results.append(dict(component=component,input_digest=digest,map_revision=state['revision'],target_rank=ids.index(target_id)+1 if target_id in ids else None,evidence=refs,used_bytes=used,complete_ms=round((time.perf_counter()-started)*1000,3)))
  return _nav_result('CODE_NAV_COMPARISON',input_digest=digest,task=dict(query=query,target_id=target_id,budget=budget),components=results,scope='Same frozen AST map, source excerpts, exact open references and declared navigation target; no model-quality or speed superiority claim.')
 except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:return _nav_result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__)

def navigation_command(request,*,root=None,cancelled=None,progress=None):
 if not isinstance(request,dict):return _nav_result('ERROR',reason='CODE_NAV_REQUEST_INVALID')
 op=request.get('op');path=request.get('path')
 if op=='update':return navigation_update(path,root=root,scope=request.get('scope',''),query=request.get('query',''),budget=request.get('budget',12000),focus=request.get('focus',''),cancelled=cancelled,progress=progress)
 if op=='query':return navigation_query(path,root=root,query=request.get('query',''),scope=request.get('scope',''),budget=request.get('budget',12000),pattern=request.get('pattern',''))
 if op=='open':return navigation_open(request.get('reference'),root=root)
 if op=='tour':return navigation_tour(path,root=root,start=request.get('start',''),move=request.get('move',0),summary=request.get('summary',''))
 if op=='docs':return navigation_docs(path,request.get('module'),root=root)
 if op=='compare':return navigation_compare(path,request.get('query',''),request.get('target_id',''),root=root,budget=request.get('budget',12000))
 return _nav_result('ERROR',reason='CODE_NAV_OPERATION_INVALID')
