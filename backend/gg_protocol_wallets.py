"""Online wallet registration above the same protected CLI/SDK core.

Keys stay local. An unsigned form grants no registration. A confirmed wallet
performs finite one-off work; status never signs or sends anything again.
"""
import secrets
import threading
import time

from backend import gg_financial_account as accounts,gg_protocol_operations as operations
from backend import gg_financial_dag as financial
from backend.gg_account_address import format_address,parse_address
from backend.gg_protocol_payments import _fresh

COMMANDS={
    'protocol.wallet_policy':set(),
    'protocol.wallet_prepare':{'label','profile'},
    'protocol.wallet_renew_prepare':{'profile'},
    'protocol.wallet_confirm':{'review_id'},
    'protocol.wallet_cancel':{'review_id'},
    'protocol.wallet_status':{'profile'},
    'protocol.wallet_saved':set(),
    'protocol.wallet_open_saved':{'profile','address','genesis_hash'},
    'protocol.wallet_continue':{'profile'},
}

# Only public machine codes may leave the worker. The controller's general
# exception formatter also accepts unknown GG_* strings, so it is not itself
# sufficient for this wallet status boundary.
_SUBMISSION_ERRORS=frozenset({
    'GG_WALLET_REGISTRATION_ANCHOR_EXPIRED',
    'GG_WALLET_REGISTRATION_NOT_ACTIVE',
    'GG_WALLET_REGISTRATION_SUBMISSION_UNRESOLVED',
    'GG_ACCOUNT_OPERATION_SUBMISSION_ALREADY_ATTEMPTED',
    'GG_ACCOUNT_OPERATION_SUBMISSION_REVIEW_REQUIRED',
    'GG_ACCOUNT_OPERATION_SUBMISSION_ORIGINAL_MISMATCH',
    'GG_PROTOCOL_OPERATION_UNAVAILABLE',
    'GG_PROTOCOL_OPERATION_WORK_DEADLINE',
    'GG_PROTOCOL_TARGET_STOPPED',
    'GG_PROTOCOL_NODE_CATCHING_UP',
    'GG_PROTOCOL_WORK_NONCE_SPACE_EXHAUSTED',
})


def _safe_job_error(value):
    if type(value) is str:
        if not value or value in _SUBMISSION_ERRORS:return value
        if operations.safe_operation_rejection_code(value)==value:return value
    return 'GG_WALLET_REGISTRATION_SUBMISSION_UNRESOLVED'


def _job_diagnostics(job):
    value={'error':_safe_job_error(job.get('error',''))}
    code=job.get('mempool_code')
    if type(code) is int and 0<=code<2**32:value['mempool_code']=code
    return value


def _tables(controller):
    if not hasattr(controller,'_wallet_prepared'):controller._wallet_prepared={}
    if not hasattr(controller,'_wallet_jobs'):controller._wallet_jobs={}
    return controller._wallet_prepared,controller._wallet_jobs


def _policy(controller):
    node=controller._node();core=_fresh(controller,node)
    value=operations.wallet_registration_policy(core,node.anchor,binary=node.binary,stamp=node._stamp)
    return node,core,value


def _capabilities(node):
    if node.role=='LIGHT':
        value=node._call({'method':'account_capabilities'})
        if (type(value) is not dict or value.get('schema')!='gg.protocol.payment-capabilities.v1'
                or value.get('node_admission_ready') is not True):
            raise ValueError('GG_PROTOCOL_NODE_CATCHING_UP')
        if value.get('accepts_wallet_registrations') is not True:
            raise ValueError('GG_WALLET_REGISTRATION_ROUTE_DISABLED')


def _view(account,node,state,**extra):
    return {'state':state,'profile':account.name,'address':format_address(account.public_address()),
        'genesis_hash':node.anchor['genesis_hash'],'token_fee_atomic':'0','work_is_one_off':True,
        'mining_started':False,'account_verified':False,'exists':False,**extra}


def prepare(controller,args,*,renew=False):
    prepared,_=_tables(controller);node,core,policy=_policy(controller)
    if policy.get('active') is not True:raise ValueError('GG_WALLET_REGISTRATION_INACTIVE')
    _capabilities(node)
    if renew and not args.get('profile'):raise ValueError('GG_WALLET_REGISTRATION_ORIGINAL_REQUIRED')
    name=args.get('profile') or 'Wallet_'+secrets.token_hex(6)
    accounts.profile_path(name)  # Validate before creating any directory/key.
    account=controller.accounts.get(name);created=False
    worker=controller._transfers.get(name)
    if worker is not None and worker.is_alive():raise ValueError('GG_WALLET_REGISTRATION_WORK_RUNNING')
    if account is None:
        linked=getattr(controller,'_local_validator_wallet',None)
        if linked and name==linked[0]:raise ValueError('GG_PROTOCOL_LOCAL_VALIDATOR_WALLET_PENDING_OR_UNAVAILABLE')
        if len(controller.accounts)>=16:raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT')
        if accounts.profile_path(name).exists():account=accounts.AccountProfile.open(name)
        elif not renew:
            account=accounts.AccountProfile.create(name,label=args.get('label','Min wallet'));created=True
        else:raise ValueError('GG_WALLET_REGISTRATION_ORIGINAL_REQUIRED')
        controller.accounts[name]=account
    account.bind(node.anchor)
    from backend.gg_protocol_connections import remember_wallet
    remember_wallet(controller,account)
    packet=node.selected_proof('account',account.public_address(),packet=core)
    verified=financial.verify_account(packet,node.anchor,account.public_address(),binary=node.binary,stamp=node._stamp)
    account.remember_account(packet)
    if verified['financial_account_exists']:
        return _view(account,node,'REGISTERED_EXISTING',account_verified=True,exists=True,
            certificate_height=int(verified['certificate_height']))
    intent=operations.make_wallet_registration_intent(account.public_address(),core,node.anchor,binary=node.binary,stamp=node._stamp)
    review=account.review_wallet_registration(intent,packet,core,renew=renew)
    for old in [k for k,r in prepared.items() if r['account'] is account]:prepared.pop(old)
    if len(prepared)>=16:raise ValueError('GG_WALLET_REGISTRATION_REVIEW_LIMIT')
    identifier=secrets.token_hex(16)
    prepared[identifier]={'account':account,'node':node,'epoch':node._node,'review':review,
        'created':created,'renew':renew,'prepared_at':time.monotonic()}
    return _view(account,node,'REVIEW',review_id=identifier)


def _drive(controller,account,job):
    deadline=time.monotonic()+90
    try:
        while time.monotonic()<deadline and not controller._cancel.is_set():
            result=controller.dispatch('protocol.operation_submit',{'profile':account.name,'attempts':65536})
            state=result.get('state')
            if state in ('MEMPOOL_ACCEPTED','MEMPOOL_REJECTED'):
                job['state']='REGISTERING' if state=='MEMPOOL_ACCEPTED' else 'UNRESOLVED'
                if state=='MEMPOOL_REJECTED':
                    job['error']=operations.safe_operation_rejection_code(result.get('rejection_code'))
                    code=result.get('mempool_code')
                    if type(code) is int and 0<=code<2**32:job['mempool_code']=code
                    else:job.pop('mempool_code',None)
                return
            if state not in ('WORK_ATTEMPTS_FINISHED','WAIT_FOR_CERTIFIED_WORK_WINDOW','STALE_WORK_NOT_BROADCAST','WAIT_FOR_NODE_SYNC','WAIT_FOR_ACCOUNT_UNLOCK'):
                raise ValueError('GG_WALLET_REGISTRATION_SUBMISSION_UNRESOLVED')
            if result.get('nonce_space_exhausted'):break
            controller._cancel.wait(.025)
        job['state']='WORK_PENDING'
    except Exception as error:
        code=_safe_job_error(controller._code(error)) or 'GG_WALLET_REGISTRATION_SUBMISSION_UNRESOLVED'
        job.update(state='EXPIRED' if code=='GG_WALLET_REGISTRATION_ANCHOR_EXPIRED' else 'UNRESOLVED',error=code)


def _start(controller,account,job):
    old=controller._transfers.get(account.name)
    if old is not None and old.is_alive():raise ValueError('GG_WALLET_REGISTRATION_WORK_RUNNING')
    job['state']='REGISTERING'
    worker=threading.Thread(target=_drive,args=(controller,account,job),name='GG-wallet-registration-once',daemon=True)
    controller._transfers[account.name]=worker
    try:worker.start()
    except Exception:
        job['state']='WORK_PENDING'
        raise


def confirm(controller,args):
    prepared,jobs=_tables(controller);request=prepared.pop(args['review_id'],None)
    if request is None:raise ValueError('GG_WALLET_REGISTRATION_REVIEW_REQUIRED')
    account=request['account'];node,core,policy=_policy(controller)
    if (node is not request['node'] or node._node is not request['epoch'] or controller.accounts.get(account.name) is not account
            or time.monotonic()-request['prepared_at']>120 or policy.get('active') is not True):
        raise ValueError('GG_WALLET_REGISTRATION_CONTEXT')
    _capabilities(node)
    worker=controller._transfers.get(account.name)
    if worker is not None and worker.is_alive():raise ValueError('GG_WALLET_REGISTRATION_WORK_RUNNING')
    # Refresh the still-unsigned challenge, never a signed original. The user
    # confirmed this key/network/zero fee, not a stale work-window timestamp.
    intent=operations.make_wallet_registration_intent(account.public_address(),core,node.anchor,binary=node.binary,stamp=node._stamp)
    review=account.review_wallet_registration(intent,node.selected_proof('account',account.public_address(),packet=core),core,
        renew=request['renew'])
    if request['review']._head!=account._body['batch_head']:raise ValueError('GG_ACCOUNT_REVIEW_STALE_OR_FOREIGN')
    def check():
        if controller._cancel.is_set() or controller.node is not node or node._node is not request['epoch']:
            raise ValueError('GG_WALLET_REGISTRATION_CONTEXT')
    batch=account.next_batch_reference()['number'];account.sign_operation(review,check=check)
    job={'state':'REGISTERING','batch':str(batch)};jobs[account.name]=job
    _start(controller,account,job)
    return _view(account,node,job['state'])


def status(controller,args):
    _,jobs=_tables(controller);node,core,policy=_policy(controller);name=args['profile']
    if name not in controller.accounts:controller.dispatch('protocol.account_open',{'profile':name})
    account=controller.accounts[name]
    if account.anchor()!=node.anchor:raise ValueError('GG_ACCOUNT_NETWORK_ALREADY_BOUND')
    packet=node.selected_proof('account',account.public_address(),packet=core)
    verified=financial.verify_account(packet,node.anchor,account.public_address(),binary=node.binary,stamp=node._stamp)
    account.remember_account(packet);job=jobs.get(name,{})
    if not job and verified['financial_account_exists']:
        return _view(account,node,'REGISTERED_EXISTING',account_verified=True,exists=True,
            certificate_height=int(verified['certificate_height']))
    original=account.original(job['batch']) if job.get('batch') else account._original_for_nonce(0) if account.batch_count() else None
    if original is None:
        return _view(account,node,'REGISTERED_EXISTING' if verified['financial_account_exists'] else 'UNRESOLVED',
            account_verified=True,exists=verified['financial_account_exists'],certificate_height=int(verified['certificate_height']))
    authorization=operations.decode_authorization(original,node.anchor)
    if set(authorization['intent'])!={'wallet'}:
        return _view(account,node,'REGISTERED_EXISTING' if verified['financial_account_exists'] else 'UNRESOLVED',
            account_verified=True,exists=verified['financial_account_exists'],certificate_height=int(verified['certificate_height']))
    selector=operations.receipt_selector(account.public_address(),'0')
    result=operations.outcome(original,node.selected_proof('registry',selector),node.anchor,binary=node.binary,stamp=node._stamp)
    if (result.get('matches_original') is True and result.get('state')=='WALLET_REGISTERED'
            and verified['financial_account_exists'] and int(verified['financial_account']['nonce'])>=1):
        job['state']='REGISTERED';jobs[name]=job
        return _view(account,node,'REGISTERED',account_verified=True,exists=True,
            certificate_height=int(verified['certificate_height']),receipt=result.get('receipt'))
    state=job.get('state','UNRESOLVED')
    if int(core['state']['height'])>int(authorization['intent']['wallet']['expires_height']):state='EXPIRED'
    return _view(account,node,state,account_verified=True,exists=verified['financial_account_exists'],
        certificate_height=int(verified['certificate_height']),**_job_diagnostics(job))


def open_saved(controller,args):
    from backend.gg_owned_public_verification import current

    node=controller._node();epoch=node._node
    name=args.get('profile');address=parse_address(args.get('address'))
    accounts.profile_path(name)
    if args.get('genesis_hash')!=node.anchor['genesis_hash']:
        raise ValueError('GG_ACCOUNT_SAVED_SOURCE_CHANGED')
    verification=current()

    def check():
        if controller._cancel.is_set() or controller.node is not node or node._node is not epoch:
            raise ValueError('GG_ACCOUNT_SAVED_SOURCE_CHANGED')
        if verification is not None:verification.check()

    check()
    account=controller.accounts.get(name)
    opened=account is None
    if opened:
        if len(controller.accounts)>=16:raise ValueError('GG_PROTOCOL_ACCOUNT_PROFILE_LIMIT')
        account=accounts.AccountProfile.open(name,binary=node.binary,stamp=node._stamp,check=check,
            expected_anchor=node.anchor,expected_address=address)
    try:
        if account.anchor()!=node.anchor or account.public_address()!=address:
            raise ValueError('GG_ACCOUNT_SAVED_SOURCE_CHANGED')
        check()
        core=_fresh(controller,node)
        proof=node.selected_proof('account',address,packet=core)
        check()
        snapshot=account.remember_account(proof,verifier=(node.binary,node._stamp))
        check()
        controller.accounts[name]=account
    except BaseException:
        if opened:account.close()
        raise
    exists=snapshot['account_exists'] is True
    return _view(account,node,'REGISTERED_EXISTING' if exists else 'UNRESOLVED',
        account_verified=True,exists=exists,certificate_height=snapshot['certificate_height'])


def dispatch(controller,command,args):
    if command=='protocol.wallet_policy':return _policy(controller)[2]
    if command=='protocol.wallet_prepare':return prepare(controller,args)
    if command=='protocol.wallet_renew_prepare':return prepare(controller,args,renew=True)
    if command=='protocol.wallet_confirm':return confirm(controller,args)
    if command=='protocol.wallet_cancel':
        request=_tables(controller)[0].pop(args['review_id'],None)
        if request is not None and request['created'] and request['account'].batch_count()==0:
            account=request['account'];account.close();controller.accounts.pop(account.name,None)
            with controller._view_lock:controller._account_views=[r for r in controller._account_views if r['profile']!=account.name]
        return {'state':'CANCELLED','registration_submitted':False}
    if command=='protocol.wallet_status':return status(controller,args)
    if command=='protocol.wallet_saved':
        anchor=controller._node().anchor
        return {'state':'SAVED_WALLETS','genesis_hash':anchor['genesis_hash'],
            'profiles':accounts.saved_profile_choices(anchor,exclude=controller.accounts)}
    if command=='protocol.wallet_open_saved':return open_saved(controller,args)
    if command=='protocol.wallet_continue':
        account=controller.accounts[args['profile']];node=controller._node()
        raw=account.pending_authorization(node.selected_proof('account',account.public_address()))
        if raw is None:raise ValueError('GG_WALLET_REGISTRATION_ORIGINAL_REQUIRED')
        authorization=operations.decode_authorization(raw,node.anchor)
        if set(authorization['intent'])!={'wallet'} or account.operation_submission_status(raw)['state']!='UNSENT':
            raise ValueError('GG_WALLET_REGISTRATION_EXISTING_OR_PENDING')
        operations.wallet_registration_work_job(authorization,node.certified_state(),node.anchor,account.public_address())
        jobs=_tables(controller)[1];job=jobs.setdefault(account.name,{'batch':str(account.batch_count())})
        _start(controller,account,job)
        return _view(account,node,job['state'])
    raise ValueError('GG_PROTOCOL_COMMAND')
