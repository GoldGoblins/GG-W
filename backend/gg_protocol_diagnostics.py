"""Small public failure facts; no exception values, locals, paths or seeds."""
import re


def _facts(error):
    kind=type(error).__name__
    item={'type':kind if re.fullmatch(r'[A-Za-z0-9_]{1,80}',kind) else 'Exception'}
    code=str(error)
    if re.fullmatch(r'GG_[A-Z0-9_]{1,79}',code):item['code']=code
    for name in ('errno','winerror'):
        value=getattr(error,name,None)
        if type(value) is int:item[name]=value
    return item


def remember_cleanup_error(error,cleanup):
    # The explicit cleanup cause does not include the start exception being handled.
    item=_facts(cleanup)
    if cleanup.__cause__ is not None and cleanup.__cause__ is not error:
        item['cause']=_facts(cleanup.__cause__)
    previous=getattr(error,'_gg_cleanup_diagnostics',())
    if item not in previous and len(previous)<4:
        error._gg_cleanup_diagnostics=(*previous,item)


def failure(error):
    cleanup=getattr(error,'_gg_cleanup_diagnostics',())
    causes=[]
    seen=set()
    while error is not None and id(error) not in seen and len(causes)<8:
        seen.add(id(error))
        item=_facts(error)
        locations=[]
        tb=error.__traceback__
        while tb is not None:
            source=tb.tb_frame.f_code
            filename=source.co_filename.replace('\\','/').rsplit('/',1)[-1]
            name=source.co_name
            locations.append({'file':filename if re.fullmatch(r'[A-Za-z0-9_.-]{1,100}\.py',filename) else 'unknown.py',
                'function':name if re.fullmatch(r'[A-Za-z0-9_<>.]{1,80}',name) else 'unknown',
                'line':tb.tb_lineno})
            tb=tb.tb_next
        item['locations']=locations[-3:]
        causes.append(item)
        error=error.__cause__ or error.__context__
    report={'schema':'gg.protocol.failure.v1','causes':causes}
    if cleanup:report['cleanup']=[dict(item) for item in cleanup]
    return report
