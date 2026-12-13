"""Frozen, bounded telemetry observations shared by graphs and JSON reports.

No sampling, effects or synthetic hardware values. Monotonic sample time and
provider identity stay separate from the time this prepared record was read.
"""
from __future__ import annotations

from collections import deque
from copy import deepcopy
import json
import math
from pathlib import Path
import sys
import time

SCHEMA='gg.tmog-observation.v1'
HISTORY_LIMIT=120
REPORT_LIMIT=4*1024**2
METRICS={
 'cpu_busy':('%','cpu',1.0), 'gpu_busy':('%','gpu',15.0),
 'mem_pct':('%','memory',2.0), 'mhz':('MHz','frequency',5.0),
 'temp_c':('°C','temperature',5.0), 'energy_w':('W','energy',5.0),
 'disk_read_bps':('B/s','io',1.0), 'disk_write_bps':('B/s','io',1.0),
 'net_rx_bps':('B/s','io',1.0), 'net_tx_bps':('B/s','io',1.0),
 'disk_io_kib_s':('KiB/s','io',1.0), 'net_io_kib_s':('KiB/s','io',1.0),
}

def finite(value):
 return not isinstance(value,bool) and isinstance(value,(int,float)) and math.isfinite(value)

def metric_info(key):
 if isinstance(key,str) and key.startswith('core_') and key[5:].isdecimal() and 0<=int(key[5:])<32:
  return ('%','cpu',1.0)
 return METRICS.get(key)

def observations(payload, *, now=None):
 now=time.monotonic() if now is None else now
 if not finite(now) or now<0:raise ValueError('INVALID_OBSERVATION_CLOCK')
 stamps=payload.get('sampled_at') or {}
 errors=payload.get('sample_errors') or {}
 source=payload.get('observation_source') or 'tmog-local-sampler'
 origin='DEMO' if payload.get('demo') is True else 'LOCAL_OBSERVATION'
 answer={}
 for key,(unit,probe,ttl) in METRICS.items():
  raw=payload.get(key)
  if key in ('disk_io_kib_s','net_io_kib_s'):
   names=('disk_read_bps','disk_write_bps') if key.startswith('disk') else ('net_rx_bps','net_tx_bps')
   parts=[payload.get(name) for name in names]
   raw=sum(parts)/1024 if all(finite(v) and v>=0 for v in parts) else None
  if key=='energy_w' and key not in payload:raw=(payload.get('energy') or {}).get('watts')
  stamp=stamps.get(probe)
  stamp=float(stamp) if finite(stamp) and 0<=stamp<=now else None
  valid=finite(raw) and (unit not in ('%','B/s','MHz','W') or raw>=0) and (unit!='%' or raw<=100)
  age=now-stamp if stamp is not None else None
  if payload.get('pending') or (key=='cpu_busy' and payload.get('cpu_pending')) or (probe=='io' and payload.get('io_pending')):
   state='PENDING'
  elif payload.get('error') or errors.get(probe):state='ERROR'
  elif key in (payload.get('unavailable') or []) or not valid or stamp is None:state='UNKNOWN'
  elif age>ttl:state='STALE'
  else:state='READY'
  value=float(raw) if valid else None
  # A held sensor read keeps the same id/time. State changes make a new gap
  # record instead of relabelling a previous real zero or changing its value.
  record={'schema':SCHEMA,'metric':key,'unit':unit,'value':value,
   'state':state,'sampled_at':stamp,'age_ms':round(age*1000,3) if age is not None else None,
   'clock':payload.get('sample_clock') or 'monotonic_seconds','origin':origin,
   'source':source,'probe':probe,'read_at':float(now)}
  record['id']=f'{source}:{origin}:{key}:{stamp}:{state}'
  answer[key]=record
 for index,raw in enumerate((payload.get('cores') or [])[:32]):
  if isinstance(raw,dict):raw=raw.get('pct')
  key='core_'+str(index);record=deepcopy(answer['cpu_busy'])
  valid=finite(raw) and 0<=raw<=100
  record.update(metric=key,value=float(raw) if valid else None)
  if record['state']=='READY' and not valid:record['state']='UNKNOWN'
  record['id']=f"{source}:{origin}:{key}:{record['sampled_at']}:{record['state']}"
  answer[key]=record
 return answer

class ObservationHistory:
 def __init__(self):self._rows={};self._clock=None
 def add(self,payload,*,now=None):
  records=observations(payload,now=now)
  clock=max((r['read_at'] for r in records.values()),default=0)
  if self._clock is not None and clock<self._clock:self._rows.clear()
  self._clock=clock
  # A missing core must create a gap under its existing identity, not vanish
  # or replay its last real sample as a new frame-generated measurement.
  for key in self._rows.keys()-records.keys():
   if key.startswith('core_'):
    record=deepcopy(records['cpu_busy']);record.update(metric=key,value=None)
    if record['state'] in ('READY','STALE'):record['state']='UNKNOWN'
    record['id']=f"{record['source']}:{record['origin']}:{key}:{record['sampled_at']}:{record['state']}"
    records[key]=record
  for key,record in records.items():
   rows=self._rows.setdefault(key,deque(maxlen=HISTORY_LIMIT))
   if not rows or rows[-1]['id']!=record['id']:rows.append(record)
   records[key]=deepcopy(rows[-1])
  return records
 def snapshot(self):return deepcopy({key:list(rows) for key,rows in self._rows.items()})

def report(payload):
 records=payload.get('observations')
 if isinstance(records,dict):
  if not set(METRICS)<=set(records) or any(metric_info(key) is None for key in records):raise ValueError('INCOMPLETE_PREPARED_OBSERVATIONS')
  records=list(records.values())
 elif not (payload.get('schema')=='gg.tmog-chart-selection.v1' and isinstance(records,list) and 1<=len(records)<=len(METRICS)+32):
  raise ValueError('PREPARED_OBSERVATIONS_REQUIRED')
 rows=[]
 for record in records:
  key=record.get('metric') if isinstance(record,dict) else None
  info=metric_info(key)
  if (info is None or record.get('schema')!=SCHEMA or record.get('unit')!=info[0]
      or record.get('state') not in ('READY','PENDING','UNKNOWN','ERROR','STALE')
      or record.get('origin') not in ('LOCAL_OBSERVATION','DEMO')):
   raise ValueError('INVALID_PREPARED_OBSERVATION')
  if record.get('value') is not None and not finite(record['value']):raise ValueError('INVALID_PREPARED_VALUE')
  if record.get('sampled_at') is not None and (not finite(record['sampled_at']) or record['sampled_at']<0):raise ValueError('INVALID_PREPARED_TIME')
  # Report the preserved record, never remeasure or manufacture timestamps.
  keys=('schema','id','metric','unit','value','state','sampled_at','age_ms','clock','origin','source','probe','read_at')
  rows.append(deepcopy({key:record[key] for key in keys if key in record}))
 return {'schema':'gg.tmog-report.v1','observations':rows,
  'reading_history':deepcopy(payload.get('reading_history') or {}),
  'disks':deepcopy(payload.get('disks') or []),
  'disk_observation':deepcopy(payload.get('disk_observation') or {})}

def main(argv=None):
 import argparse
 parser=argparse.ArgumentParser(description='Read a prepared TMOG observation as JSON; never resample or change selection.')
 parser.add_argument('source',help='Owned prepared JSON file, or - for stdin')
 args=parser.parse_args(argv)
 if args.source=='-':raw=sys.stdin.buffer.read(REPORT_LIMIT+1)
 else:
  with Path(args.source).open('rb') as stream:raw=stream.read(REPORT_LIMIT+1)
 if len(raw)>REPORT_LIMIT:raise ValueError('TMOG_REPORT_LIMIT')
 result=report(json.loads(raw))
 print(json.dumps(result,ensure_ascii=False,allow_nan=False))
 return 0

if __name__=='__main__':raise SystemExit(main())
