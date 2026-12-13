"""Explicit labelled document fields on the existing immutable atlas history.

Exact evidence, row association and normalization are independent judgments.
Proposals are small canonical RAW_NOTE records; OCR is never a native citation.
No financial meaning is inferred from labels or from a successful parse.
"""
from __future__ import annotations
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
import uuid
from backend import knowledge_atlas as atlas
from backend.platform_files import is_link

SCHEMA='gg.document-field.v1'
MAX_FIELDS=512
MAX_JSON=16000
PREFIX='{"schema":"'+SCHEMA+'","proposal":'

def _result(status,**values):return dict(schema=SCHEMA,status=status,model_calls=0,**values)
def _digest(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()
def _short(value,cap,reason):
    if not isinstance(value,str) or not value.strip() or len(value)>cap or '\0' in value:raise ValueError(reason)
    return value

def normalize(raw,kind,locale=''):
    """Strict explicit locale grammar, decimal strings, ISO dates; never floats."""
    value=raw.strip() if isinstance(raw,str) else ''
    if kind=='TEXT':return dict(status='PARSED',value=value,kind=kind)
    if kind=='DATE':
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):return dict(status='UNKNOWN',reason='ISO_DATE_REQUIRED',kind=kind)
        try:parsed=date.fromisoformat(value).isoformat()
        except ValueError:return dict(status='INVALID',reason='INVALID_CALENDAR_DATE',kind=kind)
        return dict(status='PARSED',value=parsed,kind=kind)
    if kind=='CURRENCY':
        currencies={'SEK':'SEK','USD':'USD','EUR':'EUR','GBP':'GBP','NOK':'NOK','DKK':'DKK','JPY':'JPY','CHF':'CHF','CAD':'CAD','AUD':'AUD','€':'EUR','£':'GBP'}
        if value in {'$','kr'}:return dict(status='AMBIGUOUS',reason='CURRENCY_SYMBOL_AMBIGUOUS',kind=kind)
        if value not in currencies:return dict(status='UNKNOWN',reason='UNSUPPORTED_CURRENCY',kind=kind)
        return dict(status='PARSED',value=currencies[value],kind=kind)
    if kind!='AMOUNT':return dict(status='UNKNOWN',reason='FIELD_KIND_UNKNOWN',kind=kind)
    if locale not in {'sv-SE','en-US'}:return dict(status='AMBIGUOUS',reason='DECIMAL_LOCALE_REQUIRED',kind=kind)
    if locale=='sv-SE':
        pattern=r'[+-]?(?:\d+|\d{1,3}(?:[ \u00a0\u202f]\d{3})+)(?:,\d{1,12})?'
        canonical=value.replace(' ','').replace('\u00a0','').replace('\u202f','').replace(',','.')
    else:
        pattern=r'[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,12})?'
        canonical=value.replace(',','')
    if not re.fullmatch(pattern,value) or len(value)>120:return dict(status='INVALID',reason='DECIMAL_GRAMMAR_INVALID',kind=kind)
    try:number=Decimal(canonical)
    except InvalidOperation:return dict(status='INVALID',reason='DECIMAL_GRAMMAR_INVALID',kind=kind)
    return dict(status='PARSED',value=format(number,'f'),kind=kind,locale=locale)

def _judgment(proposal):
    span=proposal.get('value_span',{})
    parsed=normalize(span.get('quote','') if isinstance(span,dict) else '',proposal.get('kind',''),proposal.get('locale',''))
    expected=proposal.get('normalized')
    judgment='UNKNOWN'
    if parsed['status']=='PARSED':
        if expected is not None:
            if proposal['kind']=='AMOUNT':
                try:
                    correct=isinstance(expected,str) and re.fullmatch(r'[+-]?\d+(?:\.\d+)?',expected) is not None and Decimal(expected)==Decimal(parsed['value'])
                except InvalidOperation:correct=False
            else:correct=expected==parsed['value']
            judgment='MATCH' if correct else 'MISMATCH'
        else:judgment='NOT_SUPPLIED'
    return dict(status=judgment,parse=parsed,proposed=expected,meaning='NOT_INFERRED')

def _span(text,value):
    if not isinstance(value,dict) or set(value)!={'start','end','quote'}:raise ValueError('FIELD_SPAN_INVALID')
    checked=atlas._reader_selection({'text':text,'width':0,'height':0},value)
    if not checked['quote'].strip():raise ValueError('FIELD_SPAN_EMPTY')
    return checked

def _resolve(db,value):
    if not isinstance(value,dict):raise ValueError('FIELD_PROPOSAL_INVALID')
    allowed={'source_id','revision','page','text_layer','ocr_revision','source_digest','text_digest','label_span','value_span','row_label','kind','locale','normalized','ocr_regions'}
    if set(value)-allowed:raise ValueError('FIELD_PROPOSAL_KEYS_INVALID')
    source_id=_short(value.get('source_id'),160,'FIELD_SOURCE_REQUIRED')
    revision=_short(value.get('revision'),160,'FIELD_REVISION_REQUIRED')
    page=value.get('page')
    if type(page) is not int or not 1<=page<=atlas.MAX_PAGES:raise ValueError('FIELD_PAGE_INVALID')
    source,current,archived,_=atlas._selected_source(db,source_id,revision)
    item=atlas._selected_page(db,source,page,archived)
    if item is None:raise ValueError('SOURCE_PAGE_NOT_FOUND')
    layer=value.get('text_layer','ORIGINAL')
    if layer not in {'ORIGINAL','OCR'}:raise ValueError('FIELD_TEXT_LAYER_INVALID')
    if layer=='ORIGINAL' and source['kind']=='OBJECT':raise ValueError('FIELD_IMAGE_REQUIRES_OCR')
    record=None;text=item['text'];ocr_revision=''
    if layer=='OCR':
        ocr_revision=_short(value.get('ocr_revision'),160,'FIELD_OCR_REVISION_REQUIRED')
        record=atlas._ocr_record(db,source_id,revision,page,ocr_revision)
        if record['original_digest']!=source['digest']:raise ValueError('OCR_SOURCE_MISMATCH')
        text=record['text']
    elif value.get('ocr_revision'):raise ValueError('FIELD_OCR_LAYER_REQUIRED')
    if value.get('source_digest',source['digest'])!=source['digest'] or value.get('text_digest',_digest(text))!=_digest(text):raise ValueError('FIELD_SOURCE_MISMATCH')
    label=_span(text,value.get('label_span'));selected=_span(text,value.get('value_span'))
    if not (label['end']<=selected['start'] or selected['end']<=label['start']):raise ValueError('FIELD_SPANS_OVERLAP')
    row_label=_short(value.get('row_label'),240,'FIELD_ROW_LABEL_REQUIRED')
    if row_label!=label['quote']:raise ValueError('FIELD_ROW_LABEL_MISMATCH')
    kind=value.get('kind','TEXT');locale=value.get('locale','')
    if kind not in {'TEXT','AMOUNT','CURRENCY','DATE'} or locale not in {'','sv-SE','en-US'}:raise ValueError('FIELD_TYPE_INVALID')
    normalized=value.get('normalized')
    if normalized is not None and (not isinstance(normalized,str) or len(normalized)>240):raise ValueError('FIELD_NORMALIZED_INVALID')
    proposal=dict(source_id=source_id,revision=revision,page=page,text_layer=layer,ocr_revision=ocr_revision,
        source_digest=source['digest'],text_digest=_digest(text),label_span=label,value_span=selected,row_label=row_label,
        kind=kind,locale=locale,normalized=normalized)
    regions=dict(label=_ocr_span(record,label),value=_ocr_span(record,selected)) if record else None
    if 'ocr_regions' in value and value['ocr_regions']!=regions:raise ValueError('FIELD_OCR_REGION_MISMATCH')
    proposal['ocr_regions']=regions
    head=''
    if layer=='OCR':
        row=db.execute('SELECT ocr_revision FROM ocr_heads WHERE source_id=? AND revision=? AND page=?',(source_id,revision,page)).fetchone()
        head=row[0] if row else ''
    context=dict(source=dict(source),text=text,ocr=record,current_revision=current,current_ocr=head,
        current=revision==current and (layer!='OCR' or head==ocr_revision))
    return proposal,context

def _ocr_span(record,span):
    words=[w for w in record['words'] if w['end']>span['start'] and w['start']<span['end']]
    complete=bool(words) and words[0]['start']==span['start'] and words[-1]['end']==span['end']
    # These are actual WinRT line/word identities, not spatially guessed rows.
    identities=complete and record.get('line_identity_basis')=='WINRT_LINES_ENUMERATION' and all(type(w.get('line_id')) is int and type(w.get('word_id')) is int for w in words)
    return dict(words=[dict(start=w['start'],end=w['end'],rect=w['rect'],polygon=w['polygon'],line_id=w.get('line_id'),word_id=w.get('word_id')) for w in words],
        line_ids=sorted({w['line_id'] for w in words}) if identities else [],complete=complete,identity_valid=bool(identities))

def _row(proposal,context,geometry=None):
    label,value=proposal['label_span'],proposal['value_span']
    if proposal['text_layer']=='OCR':
        first=_ocr_span(context['ocr'],label);second=_ocr_span(context['ocr'],value)
        if not first['identity_valid'] or not second['identity_valid']:
            return dict(status='UNKNOWN',basis='OCR_LINE_IDENTITY_UNAVAILABLE',action='RERUN_OCR_FOR_LINE_IDS',label_region=first,value_region=second)
        match=len(first['line_ids'])==1 and first['line_ids']==second['line_ids']
        return dict(status='MATCH' if match else 'MISMATCH',basis='WINRT_LINE_IDS',label_region=first,value_region=second)
    if context['source']['suffix']!='.pdf':
        text=context['text'];same='\n' not in text[label['start']:label['end']] and '\n' not in text[value['start']:value['end']] and text.count('\n',0,label['start'])==text.count('\n',0,value['start'])
        return dict(status='MATCH' if same else 'MISMATCH',basis='EXACT_TEXT_LINE',line=text.count('\n',0,label['start'])+1)
    if geometry is None:return dict(status='UNKNOWN',basis='PDF_SPATIAL_CHECK_REQUIRED',action='CHECK_ORIGINAL_PDF_SPANS')
    a,b=geometry
    # Both spans must occupy a single horizontal band. Positive vertical
    # overlap of at least half the shorter glyph band is explicit evidence.
    def band(rects):
        if not isinstance(rects,list) or not rects:return None
        top=max(r[1] for r in rects);bottom=min(r[1]+r[3] for r in rects)
        if bottom<=top:return None
        return min(r[0] for r in rects),top,max(r[0]+r[2] for r in rects),bottom
    left,right=band(a),band(b);same=False
    if left and right:
        overlap=min(left[3],right[3])-max(left[1],right[1]);height=min(left[3]-left[1],right[3]-right[1])
        separate=left[2]<=right[0] or right[2]<=left[0]
        same=separate and overlap>=height*0.5
    return dict(status='MATCH' if same else 'MISMATCH',basis='ACTUAL_QTPDF_SELECTION_GEOMETRY',label_rects=a,value_rects=b)

def _assessment(proposal,context,geometry=None):
    return dict(source_binding=dict(status='SOURCE_BOUND',current=context['current'],state='CURRENT' if context['current'] else 'STALE',
        current_revision=context['current_revision'],current_ocr_revision=context['current_ocr'],evidence_layer=proposal['text_layer']),
        row_association=_row(proposal,context,geometry),normalization=_judgment(proposal),meaning='NOT_INFERRED')

def check(value,*,root=None,cancelled=None):
    try:
        with atlas._LOCK,atlas._db(root) as db:proposal,context=_resolve(db,value)
        if cancelled and cancelled():raise ValueError('FIELD_CANCELLED')
        geometry=None
        if proposal['text_layer']=='ORIGINAL' and context['source']['suffix']=='.pdf':
            blob=atlas._root(root)/'blobs'/context['source']['blob']
            if is_link(blob) or not blob.is_file() or hashlib.sha256(blob.read_bytes()).hexdigest()!=proposal['source_digest']:raise ValueError('FIELD_ORIGINAL_ASSET_CHANGED')
            geometry=[]
            for name in ('label_span','value_span'):
                result=atlas._worker(blob,page=proposal['page'],selection=proposal[name],cancelled=cancelled)
                if result.get('text')!=proposal[name]['quote']:raise ValueError('FIELD_PDF_TEXT_MISMATCH')
                geometry.append(result['rects'])
        if cancelled and cancelled():raise ValueError('FIELD_CANCELLED')
        with atlas._LOCK,atlas._db(root) as db:
            newest,newcontext=_resolve(db,proposal)
            if newcontext['current_revision']!=context['current_revision'] or newcontext['current_ocr']!=context['current_ocr']:raise ValueError('FIELD_CHECK_SUPERSEDED')
        return _result('FIELD_CHECKED',proposal=newest,assessment=_assessment(newest,newcontext,geometry))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error) as exc:
        return _result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__)

def _decode(record):
    text=record.get('text','')
    if record.get('kind')!='RAW_NOTE' or not text.startswith(PREFIX):return None
    try:
        value=json.loads(text)
        return value['proposal'] if set(value)=={'schema','proposal'} and value['schema']==SCHEMA and isinstance(value['proposal'],dict) else None
    except (ValueError,TypeError,KeyError):return None

def save(payload,*,root=None,cancelled=None):
    try:
        if not isinstance(payload,dict):raise ValueError('FIELD_SAVE_INVALID')
        checked=check(payload.get('proposal'),root=root,cancelled=cancelled)
        if checked['status']!='FIELD_CHECKED':return checked
        proposal=checked['proposal']
        if not checked['assessment']['source_binding']['current']:raise ValueError('FIELD_SOURCE_CHANGED')
        text=json.dumps(dict(schema=SCHEMA,proposal=proposal),ensure_ascii=False,separators=(',',':'),allow_nan=False)
        if len(text)>MAX_JSON:raise ValueError('FIELD_RECORD_LIMIT')
        with atlas._LOCK,atlas._db(root) as db:
            db.execute('BEGIN IMMEDIATE')
            current,context=_resolve(db,proposal)
            if not context['current']:raise ValueError('FIELD_SOURCE_CHANGED')
            rows=atlas._derivation_rows(db)
            count=sum(_decode(v) is not None for v in rows.values())
            if count>=MAX_FIELDS or len(rows)>=atlas.MAX_DERIVATION_REVISIONS:raise ValueError('FIELD_REVISION_LIMIT')
            record_id=payload.get('record_id') or 'note-'+uuid.uuid4().hex;previous_id=payload.get('previous_id') or ''
            if not isinstance(record_id,str) or not re.fullmatch(r'note-[0-9a-f]{32}',record_id):raise ValueError('FIELD_RECORD_ID_INVALID')
            family=[v for v in rows.values() if v['record_id']==record_id]
            heads={v['id'] for v in family}-{v['previous_id'] for v in family}
            if heads!=({previous_id} if previous_id else set()) or (family and any(_decode(v) is None for v in family)):raise ValueError('FIELD_HEAD_CHANGED')
            base=atlas._checked_derivation(db,dict(kind='RAW_NOTE',text=text,actor=payload.get('actor'),citations=[],inputs=[]),rows)
            record=dict(base,id='derivation-'+uuid.uuid4().hex,record_id=record_id,previous_id=previous_id,created=time.time(),
                activity=dict(id='activity-'+uuid.uuid4().hex,kind='REVISE' if family else 'AUTHOR'))
            atlas._store_limit(db,atlas._root(root))
            # Cancellation, source/OCR heads and immutable-record head are
            # admitted together under the same writer lock as publication.
            if cancelled and cancelled():raise ValueError('FIELD_CANCELLED')
            db.execute('INSERT INTO derivation_revisions VALUES(?,?,?,?,?,?)',(record['id'],record_id,previous_id,'RAW_NOTE',json.dumps(record,ensure_ascii=False,sort_keys=True),record['created']))
        return _result('FIELD_SAVED',revision=dict(id=record['id'],record_id=record_id,previous_id=previous_id,proposal=current,actor=record['actor']),assessment=checked['assessment'])
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error) as exc:return _result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__)

def list_fields(source_id='',*,root=None):
    try:
        if not isinstance(source_id,str) or len(source_id)>160:raise ValueError('FIELD_SOURCE_INVALID')
        with atlas._LOCK,atlas._db(root) as db:
            records=list(atlas._derivation_rows(db).values());referenced={r['previous_id'] for r in records};values=[]
            for record in records:
                proposal=_decode(record)
                if proposal is None or source_id and proposal.get('source_id')!=source_id:continue
                row=dict(id=record['id'],record_id=record['record_id'],previous_id=record['previous_id'],created=record['created'],actor=record['actor'],is_current=record['id'] not in referenced,proposal=proposal)
                try:
                    proposal,context=_resolve(db,proposal);row.update(proposal=proposal,assessment=_assessment(proposal,context))
                except (ValueError,KeyError,TypeError) as exc:row['assessment']=dict(source_binding=dict(status='UNAVAILABLE',state='UNAVAILABLE',reason=str(exc)),row_association=dict(status='UNKNOWN'),normalization=_judgment(proposal))
                values.append(row)
        return _result('DOCUMENT_FIELDS',revisions=list(reversed(values)),counts=dict(revisions=len(values),current=sum(r['is_current'] for r in values)))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error) as exc:return _result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__)

def open_field(proposal,part='value',*,root=None,cancelled=None):
    try:
        if part not in {'label','value'}:raise ValueError('FIELD_PART_INVALID')
        with atlas._LOCK,atlas._db(root) as db:value,context=_resolve(db,proposal)
        selection=value[part+'_span']
        if value['text_layer']=='OCR':return atlas.ocr_page(value['source_id'],value['page'],root=root,revision=value['revision'],ocr_revision=value['ocr_revision'],selection=dict(selection,text_layer='OCR',ocr_revision=value['ocr_revision']),cancelled=cancelled)
        return atlas.page_image(value['source_id'],value['page'],root=root,revision=value['revision'],selection=selection,cancelled=cancelled)
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error) as exc:return _result('ERROR',reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__)
