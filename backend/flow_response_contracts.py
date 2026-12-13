"""Opt-in fixed FLOW choices; valid structure grants neither truth nor action."""
from __future__ import annotations

import json
import math

SCHEMA='gg.flow-response-contract.v1'


class ResponseContractError(ValueError):
    pass


def validate(value, *, role='worker'):
    if (role!='worker' or not isinstance(value,dict) or set(value)!={'schema','kind','choices'}
            or value['schema']!=SCHEMA or value['kind'] not in ('CHOICE','STATUS')
            or not isinstance(value['choices'],list) or not 1<=len(value['choices'])<=32
            or any(not isinstance(item,str) or not item or len(item)>100
                or any(ord(c)<32 for c in item) for item in value['choices'])
            or len(set(value['choices']))!=len(value['choices'])):
        raise ResponseContractError('FLOW_RESPONSE_CONTRACT_INVALID')
    return json.loads(json.dumps(value))


def schema(contract):
    value=validate(contract)
    return dict(type='object',properties=dict(category=dict(type='string',enum=value['choices']),
        score=dict(type=['number','null']),probability=dict(type=['number','null'],minimum=0,maximum=1)),
        required=['category','score','probability'],additionalProperties=False)


def check(contract,output):
    value=validate(contract)
    if (not isinstance(output,dict) or set(output)!={'category','score','probability'}
            or output['category'] not in value['choices']
            or any(number is not None and (type(number) not in (int,float) or abs(number)>1e308 or not math.isfinite(number))
                for number in (output['score'],output['probability']))
            or output['probability'] is not None and not 0<=output['probability']<=1):
        raise ResponseContractError('FLOW_RESPONSE_INVALID')
    return dict(schema='gg.flow-response-validation.v1',contract=value,format_state='VALID',
        category=output['category'],score=output['score'],reported_probability=output['probability'],
        score_origin='UNTRUSTED_MODEL_REPORT',probability_calibration='NOT_ESTABLISHED',
        semantic_correctness='NOT_VERIFIED',action_authority='NONE',effect_execution='NOT_AUTHORIZED')


def view(job):
    contract=job.get('response_contract')
    if contract is None:return None
    contract=validate(contract,role=job['role'])
    result=job.get('result') or {}
    if job['state']=='COMPLETED':
        checked=check(contract,result.get('output'))
        if result.get('response_validation')!=checked:raise ResponseContractError('FLOW_RESPONSE_RECEIPT_INVALID')
        return checked
    error=job.get('error','')
    state=('TIMEOUT' if 'TIMEOUT' in error or error=='DEADLINE' else
        'INVALID' if error in ('FLOW_RESPONSE_INVALID','CODEX_INVALID_RESPONSE','INVALID_STRUCTURED_RESULT') else
        'UNAVAILABLE' if job['state'] in ('FAILED','BLOCKED','CANCELLED') else 'NOT_OBSERVED')
    return dict(schema='gg.flow-response-validation.v1',contract=contract,format_state=state,
        category=None,score=None,reported_probability=None,score_origin='NOT_OBSERVED',
        probability_calibration='NOT_ESTABLISHED',semantic_correctness='NOT_VERIFIED',
        action_authority='NONE',effect_execution='NOT_AUTHORIZED')
