"""Lazy Qt bridge for local material import, search and cached raster pages."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, QUrl, Signal


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _nonblocking_context(method):
    def call(self, *args, **kwargs):
        from backend import knowledge_atlas

        with knowledge_atlas.defer_context_render() as pending:
            result = method(self, *args, **kwargs)
        self._schedule_context_checks(pending)
        return result
    return call


class KnowledgeHost(QObject):
    updated = Signal(str)
    importFinished = Signal(str)
    pageReady = Signal(str)
    comparisonReady = Signal(str)
    contextReady = Signal(str)
    fieldReady = Signal(str)
    graphReady = Signal(str)
    navigationReady = Signal(str)
    pageTextReady = Signal(str)
    webReceiptReady = Signal(str)

    def __init__(self, parent: QObject | None = None, *, root=None) -> None:
        super().__init__(parent)
        self.root = root
        self._lock = threading.RLock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gg-knowledge")
        self._closed = False
        self._busy = False
        self._cancelled = threading.Event()
        self._query = ""
        self._kind = "ALL"
        self._context_pending = {}
        self._context_generation = 0
        from backend.application_paths import STATE_ROOT

        folder = Path(root) if root is not None else STATE_ROOT / "knowledge-atlas"
        folder.mkdir(parents=True, exist_ok=True)
        scenes = folder / "scenes"
        scenes.mkdir(exist_ok=True)
        # Migrate an existing store before attaching file watchers. Reads from
        # the initial snapshot must not establish a new project identity.
        from backend import knowledge_atlas
        with knowledge_atlas._LOCK, knowledge_atlas._db(self.root):
            pass
        # Watching the store directory also observes SQLite's temporary WAL
        # files. A read would then trigger another read indefinitely.
        self._watcher = QFileSystemWatcher([str(scenes)], self)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(250)
        self._watcher.directoryChanged.connect(lambda _path: self._refresh_timer.start())
        self._watcher.fileChanged.connect(lambda _path: self._refresh_timer.start())
        self._refresh_timer.timeout.connect(self._refresh_external)
        self._watch_database()
        QTimer.singleShot(0, self._watch_database)

    def _watch_database(self) -> None:
        if self._closed:
            return
        from backend.application_paths import STATE_ROOT

        folder = Path(self.root) if self.root is not None else STATE_ROOT / "knowledge-atlas"
        database = folder / "atlas.sqlite3"
        if database.is_file() and str(database) not in self._watcher.files():
            self._watcher.addPath(str(database))

    def _refresh_external(self) -> None:
        if self._closed:
            return
        self._watch_database()
        self.updated.emit(self.snapshot(self._query, self._kind))

    @_nonblocking_context
    def snapshot(self, query: str = "", kind: str = "ALL") -> str:
        from backend import knowledge_atlas, knowledge_objects, knowledge_scenes

        with self._lock:
            if self._closed:
                return _json({"status": "CLOSED"})
            self._query, self._kind = str(query)[:240], str(kind)[:24]
        try:
            value = knowledge_atlas.snapshot(self._query, self._kind, root=self.root)
            value["scenes"] = knowledge_scenes.list_scenes(root=self.root)
            if self._kind.upper() in {"ALL", "OBJECT"}:
                value["objects"] = knowledge_objects.search(self._query, root=self.root)
            return _json(value)
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            return _json({"status": "ERROR", "reason": type(exc).__name__})

    @_nonblocking_context
    def detail(self, node_id: str) -> str:
        from backend import knowledge_atlas

        try:
            return _json(knowledge_atlas.detail(str(node_id)[:160], root=self.root))
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            return _json({"status": "ERROR", "reason": type(exc).__name__})

    @_nonblocking_context
    def scene(self, scene_id: str) -> str:
        from backend import knowledge_scenes

        return _json(knowledge_scenes.read(str(scene_id), root=self.root))

    @_nonblocking_context
    def object_detail(self, key: str) -> str:
        from backend import knowledge_objects

        try:
            return _json(knowledge_objects.detail(key, root=self.root))
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            return _json({"status": "ERROR", "reason": type(exc).__name__})

    def _body_explorer(self):
        explorer = getattr(self, "_body", None)
        if explorer is None:
            from backend.knowledge_body import BodyExplorer

            explorer = BodyExplorer(root=self.root)
            self._body = explorer
        return explorer

    def body(self) -> str:
        with self._lock:
            if self._closed:
                return _json({"status": "CLOSED"})
            return _json(self._body_explorer().snapshot())

    def body_evaluate(self, raw: str) -> str:
        with self._lock:
            if self._closed:
                return _json({"status": "CLOSED"})
            return _json(self._body_explorer().evaluate(raw))

    def _queue(self, work, signal: Signal, *, refresh: bool = False) -> bool:
        with self._lock:
            if self._closed or self._busy:
                return False
            self._busy = True
            try:
                future = self._pool.submit(work)
            except RuntimeError:
                self._busy = False
                return False

        def complete(result):
            try:
                payload = result.result()
            except Exception as exc:
                payload = {"status": "ERROR", "reason": type(exc).__name__}
            with self._lock:
                self._busy = False
                if self._closed:
                    return
                # Holding the lock prevents a shutdown from deleting this
                # QObject between its state check and signal delivery.
                try:
                    signal.emit(_json(payload))
                    if refresh:
                        self.updated.emit(self.snapshot(self._query, self._kind))
                except RuntimeError:
                    pass
                self._schedule_context_checks([])

        future.add_done_callback(complete)
        return True

    def import_paths(self, raw: str) -> bool:
        from backend import knowledge_atlas

        try:
            if len(raw) > 32768:
                return False
            values = json.loads(raw)
            if not isinstance(values, list) or not 1 <= len(values) <= 32:
                return False
            paths = []
            for value in values:
                if not isinstance(value, str) or not value or len(value) > 4096:
                    return False
                url = QUrl(value)
                if url.isLocalFile():
                    value = url.toLocalFile()
                elif url.scheme() and not (len(url.scheme()) == 1 and value[1:3] in (":/", ":\\")):
                    return False
                paths.append(value)
        except (ValueError, TypeError):
            return False
        return self._queue(
            lambda: knowledge_atlas.import_paths(paths, root=self.root, cancelled=self._cancelled.is_set),
            self.importFinished,
            refresh=True,
        )

    def page(self, source_id: str, page: int = 1, *, revision: str = "", selection=None) -> bool:
        from backend import knowledge_atlas

        if not isinstance(page, int) or not 1 <= page <= 1000:
            return False
        if not isinstance(revision, str) or len(revision) > 160:
            return False
        def work():
            layer_ocr=isinstance(selection,dict) and selection.get('text_layer')=='OCR'
            text_getter=knowledge_atlas.ocr_source_page if layer_ocr else knowledge_atlas.source_page
            image_getter=knowledge_atlas.ocr_page if layer_ocr else knowledge_atlas.page_image
            # Text becomes usable before a cold raster worker finishes. Both
            # replies carry the exact same immutable page revision.
            text=text_getter(str(source_id)[:160],page,root=self.root,
                                             revision=revision or None,selection=selection)
            if text.get('status')!='PAGE_TEXT':return text
            with self._lock:
                if self._closed:return {'status':'CLOSED'}
                self.pageTextReady.emit(_json({**text,'status':'TEXT_PROGRESS'}))
            return image_getter(str(source_id)[:160],page,root=self.root,
                                revision=text['revision'],selection=selection,cancelled=self._cancelled.is_set)
        return self._queue(work,self.pageReady)

    def code_map(self, path: str) -> bool:
        """Build/import selected local source on the existing bounded worker."""
        from backend import knowledge_code_map

        if not isinstance(path, str) or not path or len(path) > 4096:
            return False

        def work():
            value = knowledge_code_map.import_map(path, root=self.root,
                                                  cancelled=self._cancelled.is_set)
            imported = value.get("imported")
            if isinstance(imported, dict):
                value = {**value, "source_import": imported,
                         **{key: imported.get(key, [] if key == "results" else 0)
                            for key in ("imported", "cached", "errors", "results")}}
            return value

        return self._queue(
            work,
            self.importFinished,
            refresh=True,
        )


    def _register_web_download(self, raw, *, directory):
        """Freeze the completed browser file identity before a later Open click."""
        from backend import knowledge_atlas as atlas
        try:
            if not isinstance(raw,str) or len(raw)>16384:raise ValueError('WEB_PDF_RECEIPT_INVALID')
            receipt=json.loads(raw)
            if not isinstance(receipt,dict) or receipt.get('state')!='completed' or receipt.get('stale') is True:
                raise ValueError('WEB_PDF_DOWNLOAD_FAILED')
            ident=receipt.get('download_id')
            if not isinstance(ident,str) or not 1<=len(ident)<=160:raise ValueError('WEB_PDF_RECEIPT_INVALID')
            known=getattr(self,'_web_receipts',{})
            if ident in known:
                if receipt!=known[ident] and {**receipt,'download_digest':known[ident]['download_digest']}!=known[ident]:
                    raise ValueError('WEB_PDF_RECEIPT_CHANGED')
                return _json({'status':'WEB_PDF_RECEIPT','receipt':known[ident]})
            if len(known)>=128:raise ValueError('WEB_PDF_RECEIPT_LIMIT')
            local=atlas._valid_input(receipt.get('path'));allowed=Path(directory).resolve(strict=True)
            if local.parent!=allowed or local.suffix.lower()!='.pdf':raise ValueError('WEB_PDF_RECEIPT_INVALID')
            with local.open('rb') as handle:
                before=__import__('os').fstat(handle.fileno());data=handle.read(atlas.MAX_FILE_BYTES+1);after=__import__('os').fstat(handle.fileno())
            if not 0<len(data)<=atlas.MAX_FILE_BYTES or len(data)!=receipt.get('received_bytes'):raise ValueError('WEB_PDF_RECEIPT_SIZE_CHANGED')
            if not data.startswith(b'%PDF-'):raise ValueError('WEB_PDF_RECEIPT_NOT_PDF')
            if [before.st_size,str(before.st_mtime_ns),str(before.st_dev),str(before.st_ino)]!=receipt.get('completion_stat'):raise ValueError('WEB_PDF_RECEIPT_METADATA_CHANGED')
            if (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):raise ValueError('WEB_PDF_RECEIPT_CHANGED_DURING_READ')
            receipt={**receipt,'download_digest':__import__('hashlib').sha256(data).hexdigest()}
            known[ident]=receipt;self._web_receipts=known
            return _json({'status':'WEB_PDF_RECEIPT','receipt':receipt})
        except (OSError,ValueError,TypeError) as exc:
            return _json({'status':'ERROR','reason':str(exc) if isinstance(exc,ValueError) else 'WEB_PDF_RECEIPT_INVALID'})

    def register_web_download(self, raw, *, directory):
        """Stat on the caller; bounded reads/hash run on the existing one worker."""
        from backend import knowledge_atlas as atlas
        try:
            if not isinstance(raw,str) or len(raw)>16384:raise ValueError('WEB_PDF_RECEIPT_INVALID')
            receipt=json.loads(raw)
            if not isinstance(receipt,dict) or receipt.get('state')!='completed' or receipt.get('stale') is True:raise ValueError('WEB_PDF_DOWNLOAD_FAILED')
            ident=receipt.get('download_id')
            if not isinstance(ident,str) or not 1<=len(ident)<=160:raise ValueError('WEB_PDF_RECEIPT_INVALID')
            local=atlas._valid_input(receipt.get('path'));allowed=Path(directory).resolve(strict=True)
            info=local.stat()
            if local.parent!=allowed or local.suffix.lower()!='.pdf' or not 0<info.st_size<=atlas.MAX_FILE_BYTES or info.st_size!=receipt.get('received_bytes'):
                raise ValueError('WEB_PDF_RECEIPT_INVALID')
            with self._lock:
                known=getattr(self,'_web_receipts',{}).get(ident)
                if known:
                    original={k:v for k,v in known.items() if k not in {'download_digest','completion_stat'}}
                    if original!=receipt:raise ValueError('WEB_PDF_RECEIPT_CHANGED')
                    return _json({'status':'WEB_PDF_RECEIPT','receipt':known})
                pending=getattr(self,'_web_receipt_pending',set())
                if self._closed or len(pending)>=16 or ident in pending:raise ValueError('WEB_PDF_RECEIPT_BUSY')
                pending.add(ident);self._web_receipt_pending=pending
                # Windows path-stat and fd-stat expose different ctime semantics
                # after QtPdf creates a file; use identity+mtime, then exact hash.
                receipt={**receipt,'completion_stat':[info.st_size,str(info.st_mtime_ns),str(info.st_dev),str(info.st_ino)]}
                try:future=self._pool.submit(lambda:json.loads(self._register_web_download(_json(receipt),directory=directory)))
                except RuntimeError:pending.discard(ident);raise ValueError('WEB_PDF_RECEIPT_BUSY')
            def complete(done):
                try:result=done.result()
                except Exception as exc:result={'status':'ERROR','reason':'WEB_PDF_RECEIPT_'+type(exc).__name__}
                with self._lock:
                    self._web_receipt_pending.discard(ident)
                    if not self._closed:
                        try:self.webReceiptReady.emit(_json({**result,'download_id':ident}))
                        except RuntimeError:pass
            future.add_done_callback(complete)
            return _json({'status':'WEB_PDF_RECEIPT_PENDING','download_id':ident})
        except (OSError,ValueError,TypeError) as exc:
            return _json({'status':'ERROR','reason':str(exc) if isinstance(exc,ValueError) else 'WEB_PDF_RECEIPT_INVALID'})

    def reader(self, raw):
        from backend import knowledge_atlas as atlas
        try:
            if not isinstance(raw,str) or len(raw)>16384:raise ValueError('READER_REQUEST_INVALID')
            value=json.loads(raw)
            if not isinstance(value,dict):raise ValueError('READER_REQUEST_INVALID')
            op=value.get('op')
            if op=='state':
                result=atlas.reader_state(value.get('source_id'),value.get('revision'),root=self.root,
                                          position=value.get('position'),read=value.get('read'))
            elif op=='pending-web':
                result=getattr(self,'_pending_web',None) or {'status':'NO_PENDING_WEB_PDF'}
                if value.get('consume') is True:self._pending_web=None
            else:raise ValueError('READER_OPERATION_UNKNOWN')
            return _json(result)
        except (ValueError,TypeError,OSError) as exc:
            return _json({'status':'ERROR','reason':str(exc) if isinstance(exc,ValueError) else 'READER_REQUEST_INVALID'})

    def reader_action(self, raw):
        from backend import knowledge_atlas as atlas
        try:
            if not isinstance(raw,str) or len(raw)>512*1024:return False
            value=json.loads(raw)
            if not isinstance(value,dict):return False
            if value.get('op') in {'study-library','study-draft','study-save','study-open','study-learner','study-progress','study-markdown','study-source'}:
                from backend import knowledge_study
                request_id=value.get('request_id','')
                if not isinstance(request_id,str) or len(request_id)>128:return False
                def study_work():
                    try:result=knowledge_study.command(value['op'],value.get('payload',{}),root=self.root)
                    except (ValueError,TypeError,RuntimeError,OSError,sqlite3.Error):result={'status':'ERROR','reason':'STUDY_RESULT_UNCERTAIN_CHECK_LIBRARY_BEFORE_RETRY'}
                    return dict(result,study_response=True,request_id=request_id)
                return self._queue(study_work,self.importFinished)
            if len(raw)>16384:return False
            if value.get('op') in {'collection-preview','collection-import','collection-history','collection-save','collection-catalog'}:
                from backend import knowledge_collections
                request_id=value.get('request_id','')
                if not isinstance(request_id,str) or len(request_id)>128:return False
                def response(work):
                    try: payload=work()
                    except (OSError,ValueError,TypeError,RuntimeError,sqlite3.Error): payload={'status':'ERROR','reason':'COLLECTION_OPERATION_FAILED'}
                    return dict(payload,collection_response=True,request_id=request_id)
                if value['op']=='collection-preview':
                    return self._queue(lambda:response(lambda:knowledge_collections.preview(value.get('path'),value.get('selected',[]))),self.importFinished)
                if value['op']=='collection-import':
                    return self._queue(lambda:response(lambda:knowledge_collections.import_selected(value.get('path'),value.get('selected'),
                        value.get('review_revision'),root=self.root,cancelled=self._cancelled.is_set)),self.importFinished,refresh=True)
                if value['op']=='collection-save':
                    return self._queue(lambda:response(lambda:knowledge_collections.save(value.get('path'),
                        value.get('manifest_revision'),root=self.root)),self.importFinished)
                if value['op']=='collection-catalog':
                    return self._queue(lambda:response(lambda:knowledge_collections.catalog(value.get('query',''),
                        root=self.root,offset=value.get('offset',0),limit=value.get('limit',32))),self.importFinished)
                return self._queue(lambda:response(lambda:knowledge_collections.history(value.get('batch_id'),root=self.root,cursor=value.get('cursor'))),self.importFinished)
            if value.get('op')=='zip-list':
                return self._queue(lambda:atlas.zip_list(value.get('path')),self.importFinished)
            if value.get('op')=='zip-import':
                return self._queue(lambda:atlas.import_zip(value.get('path'),value.get('selected'),value.get('digest'),
                    root=self.root,cancelled=self._cancelled.is_set),self.importFinished,refresh=True)
        except (ValueError,TypeError,RecursionError):return False
        return False

    def reader_page(self, raw):
        try:
            if not isinstance(raw,str) or len(raw)>8192:return False
            request=json.loads(raw)
            if not isinstance(request,dict) or not isinstance(request.get('source_id'),str):return False
            return self.page(request['source_id'],request.get('page'),revision=request.get('revision',''),selection=request.get('selection'))
        except (ValueError,TypeError):return False

    def web_download(self, raw, *, directory):
        from backend import knowledge_atlas as atlas
        try:
            if not isinstance(raw,str) or len(raw)>16384:return False
            receipt=json.loads(raw)
            if not isinstance(receipt,dict):return False
            if receipt.get('state')!='completed' or receipt.get('stale') is True:
                self.importFinished.emit(_json({'status':'ERROR','reason':'WEB_PDF_DOWNLOAD_FAILED','results':[]}))
                return False
            ident=receipt.get('download_id')
            if not isinstance(ident,str) or not 1<=len(ident)<=160:return False
            handled=getattr(self,'_web_downloads',set())
            if ident in handled or len(handled)>=128:return False
            registered=getattr(self,'_web_receipts',{}).get(ident)
            if not registered or receipt!=registered:return False
            local=atlas._valid_input(receipt.get('path'))
            allowed=Path(directory).resolve(strict=True)
            if not local.is_relative_to(allowed) or local.parent!=allowed:return False
            size=local.stat().st_size
            if not 0<size<=atlas.MAX_FILE_BYTES or receipt.get('received_bytes')!=size:return False
            if local.suffix.lower()!='.pdf':return False
            original=receipt.get('requested_url') or receipt.get('url')
            final=receipt.get('url')
            def work():
                result=atlas.import_web_pdf(local,original,final,root=self.root,cancelled=self._cancelled.is_set,expected_digest=registered['download_digest'])
                if result.get('status')=='IMPORTED' and result.get('results'):
                    item=result['results'][0]
                    page=atlas.source_page(item['source_id'],root=self.root)
                    result['web_pdf']={'source_id':item['source_id'],'revision':page.get('revision',''),'page':1}
                    self._pending_web={'status':'WEB_PDF_IMPORTED',**result['web_pdf']}
                return result
            queued=self._queue(work,self.importFinished,refresh=True)
            if queued:
                handled.add(ident);self._web_downloads=handled
            return queued
        except (OSError,ValueError,TypeError,RuntimeError):return False


    def _schedule_context_checks(self, pending):
        from backend import knowledge_atlas

        with self._lock:
            if self._closed:
                return
            for citation in pending:
                key = (citation["source_id"], citation["revision"], citation["page"], citation["current_revision"])
                if len(self._context_pending) < 512 or key in self._context_pending:
                    self._context_pending[key] = citation
            if self._busy or not self._context_pending:
                return
            batch = list(self._context_pending.values())
            self._context_pending.clear()
            self._context_generation += 1
            generation = self._context_generation

        def work():
            result = knowledge_atlas.verify_contexts(batch, root=self.root, cancelled=self._cancelled.is_set)
            return {**result, "generation": generation}

        if not self._queue(work, self.contextReady, refresh=True):
            with self._lock:
                for citation in batch:
                    key = (citation["source_id"], citation["revision"], citation["page"], citation["current_revision"])
                    if len(self._context_pending) < 512:
                        self._context_pending[key] = citation

    def compare(self, raw: str) -> bool:
        from backend import knowledge_atlas

        try:
            if not isinstance(raw, str) or len(raw) > 32768:
                return False
            request = json.loads(raw)
            if not isinstance(request, dict) or not isinstance(request.get("request_id"), str) or len(request["request_id"]) > 160:
                return False
        except (ValueError, TypeError):
            return False

        def work():
            result = knowledge_atlas.compare_revisions(request, root=self.root)
            return {**result, "request_id": request["request_id"]}

        return self._queue(work, self.comparisonReady)

    @_nonblocking_context
    def derivation_command(self, raw: str) -> str:
        from backend import knowledge_atlas

        try:
            if not isinstance(raw, str) or len(raw) > 8 * 1024 * 1024:
                raise ValueError("DERIVATION_REQUEST_LIMIT")
            request = json.loads(raw)
            if not isinstance(request, dict):
                raise ValueError("DERIVATION_REQUEST_INVALID")
            with self._lock:
                if self._closed:
                    return _json({"status": "CLOSED"})
            operation = request.get("op")
            if operation == "list":
                result = knowledge_atlas.derivations(request.get("source_id", ""), root=self.root)
            elif operation == "save":
                result = knowledge_atlas.add_derivation(request.get("payload"), root=self.root)
            elif operation == "export":
                result = knowledge_atlas.export_derivations(root=self.root)
            elif operation == "import":
                result = knowledge_atlas.import_derivations(request.get("bundle"), root=self.root)
            else:
                raise ValueError("DERIVATION_OPERATION_INVALID")
            if result.get("status") in {"DERIVATION_ADDED", "PROVENANCE_IMPORTED"}:
                self.updated.emit(self.snapshot(self._query, self._kind))
            return _json(result)
        except (ValueError, TypeError, OSError, RuntimeError, sqlite3.Error) as exc:
            return _json({"status": "ERROR", "reason": str(exc) if isinstance(exc, ValueError) else type(exc).__name__})

    def ocr(self,raw):
        from backend import knowledge_atlas
        try:
            if not isinstance(raw,str) or len(raw)>8192:return False
            value=json.loads(raw)
            if not isinstance(value,dict) or not isinstance(value.get('source_id'),str) or not isinstance(value.get('revision'),str):return False
            page=value.get('page');language=value.get('language','')
            if type(page) is not int or not 1<=page<=512 or not isinstance(language,str) or len(language)>40:return False
            with self._lock:
                if self._closed or self._busy:return False
                cancel=threading.Event();self._ocr_cancelled=cancel
            return self._queue(lambda:knowledge_atlas.recognize_ocr(value['source_id'],page,revision=value['revision'],language=language,
                root=self.root,cancelled=lambda:self._cancelled.is_set() or cancel.is_set()),self.importFinished,refresh=True)
        except (ValueError,TypeError):return False

    def cancel_ocr(self):
        with self._lock:
            cancel=getattr(self,'_ocr_cancelled',None)
            if cancel is None:return False
            cancel.set();return True


    @_nonblocking_context
    def graph_command(self, raw):
        from backend import knowledge_atlas, knowledge_graph
        try:
            if not isinstance(raw, str) or len(raw) > 8 * 1024 * 1024:
                raise ValueError("GRAPH_REQUEST_LIMIT")
            request = json.loads(raw)
            if not isinstance(request, dict):
                raise ValueError("GRAPH_REQUEST_INVALID")
            with self._lock:
                if self._closed:
                    return _json({"status": "CLOSED"})
            operation = request.get("op")
            if operation == "candidates":
                result = knowledge_graph.candidates(request.get("title", ""), root=self.root)
            elif operation == "anchor":
                with knowledge_atlas._LOCK, knowledge_atlas._db(self.root) as db:
                    result = {"status": "GRAPH_ANCHOR", "anchor": knowledge_graph.anchor(db,
                        request.get("source_id"), request.get("revision"), request.get("page", 1),
                        file=request.get("file", ""), selection=request.get("selection"))}
            elif operation == "open":
                result = knowledge_graph.open_anchor(request.get("anchor"), root=self.root)
            elif operation == "support":
                result = knowledge_graph.support_anchor(request.get("citation"), root=self.root)
            elif operation == "claims":
                result = knowledge_graph.claims(root=self.root)
            elif operation == "save":
                result = knowledge_graph.save(request.get("payload"), root=self.root)
            elif operation == "export":
                result = knowledge_atlas.export_derivations(root=self.root)
            else:
                raise ValueError("GRAPH_OPERATION_INVALID")
            if result.get("status") == "DERIVATION_ADDED":
                self.updated.emit(self.snapshot(self._query, self._kind))
            return _json(result)
        except (ValueError, TypeError, KeyError, OSError, RuntimeError, sqlite3.Error) as exc:
            return _json({"status": "ERROR", "reason": str(exc) if isinstance(exc, ValueError) else type(exc).__name__})

    def graph_rebuild(self):
        from backend import knowledge_graph
        return self._queue(lambda: knowledge_graph.rebuild(root=self.root, cancelled=self._cancelled.is_set),
                           self.graphReady, refresh=True)


    def field_read(self, raw):
        from backend import knowledge_fields
        try:
            if not isinstance(raw,str) or len(raw)>32768:raise ValueError('FIELD_REQUEST_LIMIT')
            value=json.loads(raw)
            with self._lock:
                if self._closed:return _json({'status':'CLOSED'})
            if not isinstance(value,dict) or value.get('op')!='list':raise ValueError('FIELD_OPERATION_INVALID')
            return _json(knowledge_fields.list_fields(value.get('source_id',''),root=self.root))
        except (ValueError,TypeError):return _json({'status':'ERROR','reason':'FIELD_REQUEST_INVALID'})

    def field_command(self, raw):
        from backend import knowledge_fields
        try:
            if not isinstance(raw,str) or len(raw)>32768:return False
            value=json.loads(raw)
            if not isinstance(value,dict) or value.get('op') not in {'check','save','open'}:return False
            with self._lock:
                if self._closed or self._busy:return False
                cancel=threading.Event();self._field_cancelled=cancel
            cancelled=lambda:self._cancelled.is_set() or cancel.is_set()
            def work():
                if value['op']=='check':result=knowledge_fields.check(value.get('proposal'),root=self.root,cancelled=cancelled)
                elif value['op']=='save':result=knowledge_fields.save(value.get('payload'),root=self.root,cancelled=cancelled)
                else:result=knowledge_fields.open_field(value.get('proposal'),value.get('part','value'),root=self.root,cancelled=cancelled)
                return dict(result,request_id=value.get('request_id',''),operation=value['op'])
            return self._queue(work,self.fieldReady,refresh=value['op']=='save')
        except (ValueError,TypeError):return False

    def field_cancel(self):
        with self._lock:
            cancel=getattr(self,'_field_cancelled',None)
            if cancel is None:return False
            cancel.set();return True


    def code_navigation(self, raw):
        from backend import knowledge_code_map
        try:
            if not isinstance(raw,str) or len(raw)>32768:return False
            request=json.loads(raw)
            if not isinstance(request,dict):return False
            token=request.get('request_id','')
            def progress(value):self.navigationReady.emit(_json(dict(value,request_id=token)))
            def work():return dict(knowledge_code_map.navigation_command(request,root=self.root,cancelled=self._cancelled.is_set,progress=progress),request_id=token)
            return self._queue(work,self.navigationReady,refresh=request.get('op')=='update')
        except (ValueError,TypeError):return False

    def shutdown(self) -> None:
        self._refresh_timer.stop()
        with self._lock:
            self._closed = True
            self._cancelled.set()
        self._pool.shutdown(wait=False, cancel_futures=True)
