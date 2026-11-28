"""Read-only proposal for the finite prepared GUI/CLI testnet acceptance task.

This module validates public prepared inputs. It never approves a task, starts
an actor, writes a plan, imports its private controller or sends a payment.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import tempfile
import time
from contextlib import closing, contextmanager

from backend.application_paths import DATA_HOME, PROJECT_ROOT, STATE_ROOT, TOOLS_ROOT
from backend.platform_files import CLOEXEC, NOFOLLOW, is_link, owned_by_current_user, secure_open, set_private_mode

SCHEMA = 'gg.private.gui-cli-payment-plan.v1'
MAX_PLAN_BYTES = 1024**2
LIMITS = dict(total_seconds=900, cleanup_reserved_seconds=60, cohort_starts=2,
    gui_payments=1, amount_atomic=1, max_fee_atomic=516, confirm_clicks=1,
    cli_phase_seconds=60, visual_checkpoint_seconds=60, root_bytes=1024**3,
    cli_native_bytes=512*1024**2, scratch_bytes=512*1024**2,
    minimum_free_bytes=10*1024**3, output_bytes=256*1024)
SCOPE = [
    'One visible GUI Node A to unchanged existing CLI wallet payment, amount1 and actual displayed fee<=516.',
    'At most two same-genesis existing four-validator cohorts; independent JSON CLI baseline/warm and cold exact original proofs.',
    'No old resends/cancellations/renewals, new key/genesis/profile, account intake, hidden API payment, GG restart/reload/close.',
    'One max60s root visual checkpoint before consumed marker and one Godkänn click; any refusal/busy/unknown means no retry.',
    'Total900s including60s cleanup. Proof-only relay accepts neither accounts nor operations.',
]
SUMMARY = ('Lokalt DAGoblin TESTNET-prov: en synlig GUI-betalning från befintlig nod A till '
    'oförändrad CLI-plånbok, belopp 1 och visad avgift högst 516 atomära testenheter. '
    'Högst 900 s inklusive 60 s städning, två kohorter med fyra befintliga validatorer på samma genesis. '
    'En bekräftelse efter visuell kontroll; CLI-baslinje, varm- och kallverifiering. '
    'Ingen omsändning, nya nycklar/profiler/genesis, mainnet, kontointag eller appomstart.')
SOURCE_NAMES = frozenset(('application_paths desktop_operator task_scoped_action_grant '
    'live_mandate_store control_plane_contract action_task_continuity terminal_grid '
    'gg_testnet_plan_approval gg_local_testnet gg_local_testnet_process gg_local_testnet_worker '
    'gg_testnet_client_session chat_surface_host terminal_cli terminal_service gg_protocol_runtime '
    'gg_protocol_light gg_protocol_producer gg_financial_protocol gg_financial_dag gg_financial_wire '
    'gg_financial_economy gg_financial_account gg_node_store gg_observer_profile gg_consensus '
    'gg_consensus_profile gg_protocol_setup platform_files platform_support gg_testnet_process '
    'test_artifact_budget windows_desktop_capture').split())
TOP_KEYS = frozenset(('schema state limits task task_sha256 sources bindings native originals cores gui '
    'preparation_authority_fingerprint preparation_existing_captures relay_before_sha256 '
    'historical_basis scope phases').split())
TASK_KEYS = frozenset(('schema cli_template_path cli_template_sha256 expected_index expected_sender '
    'expected_recipient genesis_hash amount_atomic max_fee_atomic source_binding baseline_result_path').split())
REPORT_INPUTS = frozenset(('run_gui_cli_payment_acceptance.py gui_payment_cli_readonly.py '
    'same_pc_cli_continuation_runner.py prepare_offline_namespace_candidate.py '
    'owned_adapter_readonly_acceptance.py').split())
REPORT_JSON_PREFIXES = ('CONTINUATION-20-BASELINE', 'NATIVE-60-OFFLINE-ORIGINALS-AFTER-COLD',
    'DESKTOP-CLI-CONTINUATION-TASK-06-TEMPLATE-', 'DESKTOP-FEE-RESTART-PASSIVE-',
    'EMPTY26-PENDING06-CLI-', 'EMPTY26-PENDING06-RESULT-', 'POST-COHERENT03-PRESERVATION-')
ROOT_INPUTS = ('topology.json', 'workspace.json', 'live-workload.json', 'recovery-session/quarantine.json')
CLIENT_INPUTS = ('cli-identity.json', 'cli-card.json', 'relay-endpoint.json',
    'cli-run/run.json', 'cli-run/settings.json', 'cli-run/bootstrap.json')
REPORT_JSON = re.compile(r'(?:CONTINUATION-20-BASELINE|NATIVE-60-OFFLINE-ORIGINALS-AFTER-COLD|'
    r'DESKTOP-CLI-CONTINUATION-TASK-06-TEMPLATE-[0-9-]+|DESKTOP-FEE-RESTART-PASSIVE-[0-9-]+|'
    r'EMPTY26-PENDING06-(?:CLI|RESULT)-[0-9-]+|POST-COHERENT03-PRESERVATION-[0-9-]+)\.json')
PUBLIC_INPUT = re.compile(r'(?:workspace|topology|live-workload)\.json|recovery-session/quarantine\.json|'
    r'client-session/(?:cli-card|cli-identity|relay-endpoint|cli-run/(?:bootstrap|run|settings))\.json|'
    r'public/(?:bootstrap-spec|bootstrap|context|genesis-spec|pin|policy|(?:endorsement|producer|validator)-[0-3]|'
    r'node-[0-3]/(?:bootstrap|run|settings))\.json')

# A separate contract deliberately leaves the prepared JSON-CLI v1 validator
# below unchanged. Neither contract is execution authority.
FULL_SCHEMA = 'gg.private.gui-full-cli-payment-plan.v1'
FULL_PLAN_NAME = 'GUI-FULL-CLI-PAYMENT-PLAN-2026-11-17.json'
FULL_PLAN_PATTERN = re.compile(r'GUI-FULL-CLI-PAYMENT-PLAN-([A-Za-z0-9-]{1,96})\.json')
FIVE_WALLET_PLAN_SCHEMA = 'gg.private.local-five-wallet-testnet-run.v1'
FIVE_WALLET_RECOVERY_SCHEMA = 'gg.private.local-five-wallet-testnet-run.v2'
FIVE_WALLET_PLAN_PATTERN = re.compile(r'DAGOBLIN-FIVE-WALLET-RUN-[A-Za-z0-9-]{1,96}\.json')
FIVE_WALLET_OBJECT_ID = 'local.dagoblin.five_wallet_testnet_run'
FIVE_WALLET_RECOVERY_OBJECT_ID = 'local.dagoblin.five_wallet_testnet_recovery_run'
_LIVE_HEAD_SCHEMA = 'gg.local-testnet-plan-head.v1'
_LIVE_HEAD_DOMAIN = b'GG-LOCAL-TESTNET-PLAN-HEAD\0v1\0'
_LIVE_HEAD_TIMEOUT = 3_000_000_000
_LIVE_HEAD_DIRECTORY = re.compile(r'head-[0-9a-f]{32}-[A-Za-z0-9_-]{1,24}')
FIVE_WALLET_SUMMARY = (
    'Kör DAGoblin TESTNET på samma dator med en Desktop-validator, tre separata CLI-validatorer '
    'och en separat CLI-lättnod. Använd de befintliga signerade betalningsköerna mellan alla fem '
    'plånböcker, med en gemensam mätperiod på 120 sekunder och cirka 20 % CPU och GPU tillsammans. '
    'På varje validator används Totalt 100 %, CPU 5 % och GPU 5 %. Nätverks- och minnesreglagen behåller sina värden. '
    'Befintlig genesis, profiler och original bevaras. Körningen omfattar bara loopback.'
)
FIVE_WALLET_SCOPE = (
    'The frozen plan on the current GG AI Desktop process and the existing loopback DAGoblin TESTNET genesis.',
    'One Desktop validator, three independent GG-CLI validators, and one independent GG-CLI light node.',
    'One common 120-second paid workload using only the five existing signed wallet queues and their existing fee caps.',
    'Measure all 20 ordered wallet directions and SDK-certified payment blocks through the window.',
    'On each validator, use 100 percent overall with CPU and GPU at 5 percent each; retain existing memory and network settings.',
    'Preserve the existing genesis, profiles, nonces and signed originals; the light wallet submits through the existing loopback relay.',
)
FIVE_WALLET_RECOVERY_SUMMARY = FIVE_WALLET_SUMMARY + (
    ' Det här provet får förnya utgångna arbetsbevis för de exakt angivna sparade producentoriginalen '
    'och för original som tas upp av den här körningen inom samma signerade köer. '
    'Samma betalnings-ID:n, kontosekvenser och avgiftstak gäller hela tiden.'
)
FIVE_WALLET_RECOVERY_SCOPE = (*FIVE_WALLET_SCOPE,
    'After approval, bind only the plan-listed legacy cores to their matching sealed wallet queue. '
    'During the same 120-second run renew only expired work on those cores or exact cores claimed by that run. '
    'Use the existing verified creator and sender checks, keep the economic originals intact, and stop at the run deadline.')
FULL_REPORT_DIRECTORY = 'visible-testnet-0x-2026-11-13'
FULL_ACTIVATION = 'DESKTOP-FULL-CLI-PASSIVE-2026-11-17.json'
FULL_LIMITS = dict(LIMITS, cli_phase_seconds=360)
FULL_SOURCE_NAMES = SOURCE_NAMES | frozenset(('windows_pty', 'gg_protocol_connections',
    'gg_protocol_reconnect', 'gg_protocol_provisioning', 'gg_protocol_node', 'local_node_observation'))
FULL_SCOPE = [SCOPE[0],
    'At most two same-genesis existing four-validator cohorts; independent FULL CLI BASE plus retained REPLICA at zero power, baseline/warm and cold exact original proofs.',
    SCOPE[2],
    'One max60s root visual checkpoint before consumed marker and one Godkänn click; confirmation/TYPE/unknown outcomes are never retried. Only Skicka may have at most4 fresh admissions within one20s deadline, at most1 emitted click: a current-command PAYMENT_ADMISSION/PAYMENT_TARGET/ITEM_RECHECK DISABLED reply must prove no input before each later admission; exact unsigned form, empty draft and fresh authority/readiness are rechecked.',
    'Total900s including60s cleanup; each FULL CLI phase max360s. Proof-only relay accepts neither accounts nor operations.']
FULL_SUMMARY = ('Lokalt DAGoblin TESTNET-prov: fyra befintliga hjälpvalidatorer och en separat FULL CLI '
    'med bevarad REPLICA utan röststyrka, på samma genesis. En synlig GUI-betalning från nod A till '
    'oförändrad befintlig CLI-plånbok: 1 atomär testenhet och visad avgift högst 516. '
    'Högst 900 s inklusive 60 s städning, två kohorter och 360 s per CLI-fas. '
    'Baslinje och varmverifiering i samma CLI-session, därefter kallverifiering av exakt original. '
    'Skicka: högst fyra inledande försök inom samma 20 s, bara efter bevisat uteblivet klick; '
    'högst ett faktiskt klick. Bekräftelse och transaktionssändning upprepas aldrig. '
    'En bekräftelse efter visuell kontroll. Ingen omsändning av gamla original, nya profiler/nycklar/genesis, '
    'mainnet, kontointag, dold API-betalning eller appomstart.')
FULL_TASK_KEYS = frozenset(('schema expected_sender expected_recipient genesis_hash amount_atomic '
    'max_fee_atomic expected_index source_binding tools_root identity catalog_path catalog_sha256 '
    'paths preservation limits native native_a_active_cores').split())
FULL_IDENTITY_KEYS = frozenset(('owner_profile base_profile replica_profile account_profile '
    'owner_key node_key base_node_key').split())
FULL_NATIVE_KEYS = frozenset(('receipt_path receipt_sha256 binary binary_sha256').split())
FULL_PROJECT_INPUTS = frozenset(('main.py', 'startup.py', 'FILE-CATALOG.json', 'gg-desk', 'gg-cli.py',
    'qml/components/GGParallelDagDashboard.qml', 'qml/components/LocalTestnetPaymentPopup.qml'))
FULL_REPORT_INPUTS = REPORT_INPUTS | {'run_gui_full_cli_payment_acceptance.py', 'gui_full_cli_acceptance.py'}
FULL_REPORT_JSON = frozenset(('CONTINUATION-20-BASELINE.json', 'NATIVE-60-OFFLINE-ORIGINALS-AFTER-COLD.json',
    'DESKTOP-CLI-CONTINUATION-TASK-06-TEMPLATE-2026-11-16.json', FULL_ACTIVATION,
    'EMPTY26-PENDING06-CLI-2026-11-16.json', 'EMPTY26-PENDING06-RESULT-2026-11-16.json',
    'POST-COHERENT03-PRESERVATION-2026-11-16.json'))
FULL_PATH_MARKERS = dict(baseline='BASELINE', warm='WARM', cold='COLD', warm_final='WARM-FINAL',
    cold_final='COLD-FINAL', request='REQUEST')

# A finite return-direction proposal. This is public-input validation, never
# permission to execute or to reuse a consumed approval.
RETURN_SCHEMA = 'gg.private.public-light-return-plan.v1'
RETURN_TASK_SCHEMA = 'gg.public-light-return-task.v1'
RETURN_PLAN_PATTERN = re.compile(r'PUBLIC-LIGHT-RETURN-PLAN-([A-Za-z0-9-]{1,96})\.json')
RETURN_LIMITS = dict(total_seconds=900, cleanup_reserved_seconds=60, cohort_starts=2,
    validators=4, quorum=3, cli_phase_seconds=360, new_payments=1, amount_atomic=1,
    max_fee_atomic=516, confirm_calls=1, signature_calls=1, submit_calls=1,
    new_profiles=0, new_keys=0, new_genesis=0, work_renewals=0, recovery=0,
    cancellations=0, old_resends=0, root_bytes=1024**3, cli_native_bytes=512*1024**2,
    scratch_bytes=512*1024**2, minimum_free_bytes=10*1024**3, output_bytes=256*1024)
RETURN_SCOPE = [
    'One NEW ordinary public LIGHT CLI wallet payment to the existing registered Native A wallet, amount1 and fee<=516.',
    'At most two cohorts of the same four existing TESTNET validators, unchanged quorum3; existing CLI identity has no voting or mining role.',
    'One confirmation, account signature and application submission; warm/cold exact original, receipt and both-account proof.',
    'No old resend, cancellation, work renewal, recovery, new profile/key/genesis, mainnet/public activation, GUI input or GG restart/reload/close.',
    'Total900s including60s cleanup; CLI phase<=360s; root1GiB plus separate CLI512MiB, scratch512MiB and free disk>=10GiB.',
]
RETURN_SUMMARY = ('Lokalt DAGoblin TESTNET-prov: EN NY betalning från den befintliga CLI-plånboken '
    'till befintlig registrerad nod A, belopp 1 atomär testenhet och avgift högst 516. '
    'En bekräftelse, signering och sändning; varm- och kallverifiering av exakt original och kvitto. '
    'Högst 900 s inklusive 60 s städning, två kohorter med fyra befintliga validatorer och oförändrat quorum 3. '
    'Noddatalimit 1 GiB samt CLI 512 MiB; temporärbudget 512 MiB och minst 10 GiB ledigt. '
    'Ingen omsändning, nya nycklar/profiler/genesis, återställning, mainnet, publik aktivering eller appomstart.')
RETURN_SOURCE_NAMES = FULL_SOURCE_NAMES | frozenset(('gg_consensus_process gg_financial_account '
    'gg_protocol_provisioning gg_consensus_membership gg_protocol_transport gg_external_payment_relay '
    'gg_protocol_payments gg_protocol_work_window gg_protocol_payment_relay gg_owned_public_verification '
    'gg_committee_history gg_native_resources gg_protocol_recipients').split())
RETURN_TASK_KEYS = FULL_TASK_KEYS | {'transition'}
RETURN_NATIVE_KEYS = FULL_NATIVE_KEYS | {'light_receipt_path','light_receipt_sha256'}
RETURN_PROJECT_INPUTS = FULL_PROJECT_INPUTS
RETURN_REPORT_INPUTS = FULL_REPORT_INPUTS | {'run_public_light_return_15.py','run_actual04_disposition.py'}
RETURN_REPORT_JSON = (FULL_REPORT_JSON - {FULL_ACTIVATION}) | {
    'GUI-FULL-CLI-PAYMENT-'+marker+'-2026-11-18F.json'
    for marker in ('PLAN','BASELINE','RESULT','WARM','COLD','WARM-FINAL','COLD-FINAL')}
RETURN_PATH_MARKERS = dict(warm='WARM',cold='COLD',startup='STARTUP',relay_baseline='RELAY-BASELINE')
RETURN_TRANSITION_KEYS = frozenset(side+'_'+kind+'_'+when for side in ('sender','recipient')
    for kind in ('nonce','batches') for when in ('before','after'))


class TestnetPlanError(ValueError):
    pass


def _fail(suffix):
    raise TestnetPlanError('GG_TESTNET_PLAN_' + suffix)


def _pack(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'),
        ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')


def _sha(value):
    if not isinstance(value, str) or re.fullmatch('[0-9a-f]{64}', value) is None:
        _fail('HASH_INVALID')
    return value


def _path(value, root):
    if not isinstance(value, (str, Path)):
        _fail('PATH_INVALID')
    path = Path(value)
    if (not path.is_absolute() or '..' in path.parts or str(path).startswith(('\\\\', '//'))
            or any(is_link(p) for p in (path, *path.parents))):
        _fail('PATH_INVALID')
    try:
        path.relative_to(root)
    except ValueError:
        _fail('PATH_OUTSIDE_SCOPE')
    return path


def _raw(path, maximum=16*1024**2, *, require_owner=True):
    # Private/user inputs always require the current owner. The FULL contract
    # alone opts out for exact byte-pinned public distributor/tool files.
    if any(is_link(p) for p in (path, *path.parents)):
        _fail('LINK_FORBIDDEN')
    descriptor = secure_open(path, os.O_RDONLY | NOFOLLOW | CLOEXEC)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or not 0 < info.st_size <= maximum
                or require_owner and not owned_by_current_user(stream.fileno())):
            _fail('FILE_INVALID')
        data = stream.read(maximum + 1)
        if len(data) != info.st_size or len(data) > maximum:
            _fail('FILE_CHANGED')
        return data


def _json(data):
    def unique(items):
        result = {}
        for key, value in items:
            if key in result:
                _fail('DUPLICATE_JSON')
            result[key] = value
        return result
    try:
        return json.loads(data, object_pairs_hook=unique, parse_constant=lambda _: _fail('NONFINITE_JSON'))
    except (UnicodeError, json.JSONDecodeError):
        _fail('JSON_INVALID')


def _matches(path, expected, maximum=16*1024**2, *, require_owner=True):
    if hashlib.sha256(_raw(path, maximum, require_owner=require_owner)).hexdigest() != _sha(expected):
        _fail('FROZEN_INPUT_CHANGED')


def approval_request(value, *, current_gui_pid=None, desktop_accounts=None, desktop_owner=None):
    """Return the summary and exact approval context from verified inputs."""
    try:
        if isinstance(value, (str, Path)) and FIVE_WALLET_PLAN_PATTERN.fullmatch(Path(value).name):
            return _five_wallet_approval_request(value, current_gui_pid=current_gui_pid,
                desktop_accounts=desktop_accounts, desktop_owner=desktop_owner)
        if isinstance(value, (str, Path)) and RETURN_PLAN_PATTERN.fullmatch(Path(value).name):
            return _return_approval_request(value, current_gui_pid=current_gui_pid, initial=True)
        if isinstance(value, (str, Path)) and FULL_PLAN_PATTERN.fullmatch(Path(value).name):
            return _full_approval_request(value, current_gui_pid=current_gui_pid)
        return _approval_request(value, current_gui_pid=current_gui_pid)
    except TestnetPlanError:
        raise
    except (OSError, TypeError, KeyError, AttributeError, ValueError, RecursionError):
        _fail('INPUT_INVALID')


def _five_wallet_account_head(wallet, account):
    from backend.gg_financial_account import APP_ID, MAX_RECORD, AccountProfile

    if any(is_link(p) for p in (wallet, *wallet.parents)) or wallet.stat().st_nlink != 1:
        _fail('FIVE_WALLET_SOURCE')
    try:
        if type(account) is AccountProfile and wallet.parent == account.root:
            return account._read_signed_head()
        with closing(sqlite3.connect(wallet.as_uri() + '?mode=ro', uri=True, timeout=0)) as database:
            database.execute('PRAGMA trusted_schema=OFF')
            if database.execute('PRAGMA application_id').fetchone() != (APP_ID,):
                _fail('FIVE_WALLET_SOURCE')
            row = database.execute(
                "SELECT record FROM state WHERE id=1 AND typeof(record)='blob' AND length(record)<=?",
                (MAX_RECORD,)).fetchone()
            if row is None:
                _fail('FIVE_WALLET_SOURCE')
            return row[0]
    except BlockingIOError:
        _fail('FIVE_WALLET_WALLET_BUSY')
    except sqlite3.Error as error:
        if getattr(error, 'sqlite_errorcode', 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            _fail('FIVE_WALLET_WALLET_BUSY')
        _fail('FIVE_WALLET_SOURCE')


def _five_wallet_plan(raw, desktop_pid, validator_count):
    plan = _json(raw)
    fields = {'schema','desktop_pid','genesis_hash','duration_seconds','cpu_percent','gpu_percent'}
    if type(plan) is not dict or plan.get('schema') not in (FIVE_WALLET_PLAN_SCHEMA, FIVE_WALLET_RECOVERY_SCHEMA):
        _fail('FIVE_WALLET_SCOPE')
    recovery = plan['schema'] == FIVE_WALLET_RECOVERY_SCHEMA
    if (set(plan) != (fields | {'recoveries'} if recovery else fields)
            or type(plan['desktop_pid']) is not int or plan['desktop_pid'] != desktop_pid
            or any(type(plan[key]) is not int or plan[key] != expected for key, expected in
                   (('duration_seconds',120),('cpu_percent',20),('gpu_percent',20)))):
        _fail('FIVE_WALLET_SCOPE')
    targets = _five_wallet_recovery_targets(plan['recoveries'], validator_count) if recovery else {}
    return _sha(plan['genesis_hash']), recovery, targets


def _five_wallet_approval_request(value, *, current_gui_pid, desktop_accounts=None, desktop_owner=None):
    from backend import gg_consensus, gg_local_testnet
    from backend.gg_local_testnet_worker import COUNT, LocalTestnetTopology

    state = STATE_ROOT.absolute()
    output = state / 'implementation-output' / FULL_REPORT_DIRECTORY
    path = _path(value, output)
    if path.parent != output or not FIVE_WALLET_PLAN_PATTERN.fullmatch(path.name):
        _fail('PATH_INVALID')
    started = path.with_suffix('.STARTED')
    if started.exists() or is_link(started):
        _fail('ALREADY_CONSUMED')
    raw_plan = _raw(path, 4096)
    genesis, recovery, targets = _five_wallet_plan(raw_plan, current_gui_pid, COUNT)
    summary = FIVE_WALLET_RECOVERY_SUMMARY if recovery else FIVE_WALLET_SUMMARY
    root = gg_local_testnet._root(state / 'dagoblin-local-testnet')
    if gg_local_testnet.live_owner(root) is not None:
        _fail('FIVE_WALLET_HELPER_ACTIVE')
    topology = LocalTestnetTopology(root)
    manifest = topology._load()
    if manifest['genesis_hash'] != genesis or len(manifest['nodes']) != COUNT:
        _fail('FIVE_WALLET_SOURCE')
    pin = topology._bootstrap['pin']
    data = root / 'data' / 'goldgoblins'
    plan_digest = hashlib.sha256(raw_plan).hexdigest()
    inputs = [plan_digest, hashlib.sha256(_pack(manifest)).hexdigest(),
        hashlib.sha256(summary.encode('utf-8')).hexdigest()]
    accounts = {} if desktop_accounts is None else desktop_accounts
    sealed = {}
    for index, (row, invite) in enumerate(zip(manifest['nodes'], topology._invites)):
        account = accounts.get(row['account'])
        owner = desktop_owner if account is not None and getattr(desktop_owner, 'name', None) == row['owner'] else None
        try:
            if owner is not None:
                with _locked_live_sources(owner, account):
                    sealed[index] = _five_wallet_source_digests(data, row, invite, pin, targets.get(index), account, owner)
            else:
                sealed[index] = _five_wallet_source_digests(data, row, invite, pin, targets.get(index), account)
        except TestnetPlanError as exc:
            if account is not None or str(exc) != 'GG_TESTNET_PLAN_FIVE_WALLET_WALLET_BUSY':
                raise
    missing = [index for index in range(COUNT) if index not in sealed]
    if missing:
        sealed.update(_request_live_five_wallet_heads(path.name, plan_digest, current_gui_pid, genesis,
            missing, targets, topology._invites))
    for index in range(COUNT):
        inputs.extend(sealed[index])
    first = manifest['nodes'][0]
    owner_key = topology._invites[0]['owner_peer_key']
    inbox = data / 'dag-nodes' / first['owner'] / 'protocol-inbox'
    sender, relay_inputs = _five_wallet_relay_input(inbox, pin, owner_key,
        {invite['account_key'] for invite in topology._invites})
    inputs.extend(relay_inputs)
    inputs.extend(_five_wallet_light_inputs(root / 'client-session', topology._bootstrap,
        topology._invites[0]['node_key'], sender))
    binary = gg_consensus._installed_binary(gg_consensus.TOOLS)
    gg_consensus._validate_binary_at(gg_consensus.TOOLS, binary)
    inputs.append(hashlib.sha256(_raw(gg_consensus.TOOLS / 'build-manifest.json', 16384)).hexdigest())
    revision = hashlib.sha256(_pack(inputs)).hexdigest()
    return dict(summary=summary, plan_path=str(path), context=dict(
        object_id=FIVE_WALLET_RECOVERY_OBJECT_ID if recovery else FIVE_WALLET_OBJECT_ID, sha256=revision,
        source_path='(prepared-local-testnet-plan)', provenance='EXACT_LOCAL_TESTNET_PLAN'))


def _five_wallet_source_digests(data, row, invite, pin, target, account=None, owner=None):
    from backend.gg_ed25519 import verify_signature
    from backend.gg_financial_account import DOMAIN as ACCOUNT_DOMAIN, profile_path
    from backend.gg_node_store import pack, unpack

    wallet = profile_path(row['account'], directory=data / 'financial-accounts') / 'account.sqlite3'
    raw = _five_wallet_account_head(wallet, account)
    if account is not None and wallet.parent != account.root:
        _fail('FIVE_WALLET_SOURCE')
    signed = unpack(raw)
    body = signed['body']
    if body['public_key'] != invite['account_key'] or body['anchor'] != pin or body['fault']:
        _fail('FIVE_WALLET_SOURCE')
    verify_signature(bytes.fromhex(invite['account_key']), ACCOUNT_DOMAIN + b'HEAD\0' + pack(body),
        bytes.fromhex(signed['signature']))
    result = [hashlib.sha256(raw).hexdigest()]
    if target is not None:
        result.extend(_five_wallet_recovery_input(data, row, invite, body, target, owner=owner))
    return result


@contextmanager
def _locked_live_sources(owner, account):
    if not owner._lock.acquire(blocking=False):
        _fail('FIVE_WALLET_WALLET_BUSY')
    try:
        if not account._lock.acquire(blocking=False):
            _fail('FIVE_WALLET_WALLET_BUSY')
        try:
            yield
        finally:
            account._lock.release()
    finally:
        owner._lock.release()


def _live_head_root():
    from backend.local_node_observation import observation_root

    return observation_root() / 'testnet-plan-heads'


def _live_head_started(pid):
    import psutil
    from backend.local_node_observation import _process_started

    try:
        return _process_started(pid)
    except (ValueError, OSError, psutil.Error):
        _fail('FIVE_WALLET_LIVE_PROCESS')


def _check_live_head_reply(value, request_digest, index, owner_key, length):
    from backend.gg_ed25519 import verify_signature

    if type(value) is not dict or set(value) != {'body', 'signature'}:
        _fail('FIVE_WALLET_LIVE_REPLY')
    body = value['body']
    if (type(body) is not dict or set(body) != {'request', 'index', 'pid', 'started', 'digests'}
            or body['request'] != request_digest or type(body['index']) is not int or body['index'] != index
            or type(body['pid']) is not int or not 0 < body['pid'] <= 0xffffffff
            or type(body['started']) not in (int, float) or not 0 < body['started'] < 10**10
            or type(body['digests']) is not list or len(body['digests']) != length
            or not isinstance(value['signature'], str) or re.fullmatch('[0-9a-f]{128}', value['signature']) is None):
        _fail('FIVE_WALLET_LIVE_REPLY')
    for digest in body['digests']:
        _sha(digest)
    verify_signature(bytes.fromhex(owner_key), _LIVE_HEAD_DOMAIN + _pack(body), bytes.fromhex(value['signature']))
    if abs(_live_head_started(body['pid']) - body['started']) > .01:
        _fail('FIVE_WALLET_LIVE_REPLY')
    return body['digests']


def _request_live_five_wallet_heads(plan_name, plan_digest, desktop_pid, genesis, missing, targets, invites):
    from backend.gg_protocol_setup import write_public
    from backend.local_node_observation import _write_visualization

    root = _live_head_root().absolute()
    _path(root, root.parent)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    set_private_mode(root, 0o700)
    expected = set(missing)
    answers = {}
    with tempfile.TemporaryDirectory(prefix='head-' + secrets.token_hex(16) + '-', dir=root) as temporary:
        folder = Path(temporary)
        expires = time.monotonic_ns() + _LIVE_HEAD_TIMEOUT
        request = dict(schema=_LIVE_HEAD_SCHEMA, challenge=folder.name, plan_name=plan_name, plan=plan_digest, genesis=genesis,
            requester=desktop_pid, started=_live_head_started(desktop_pid), expires=expires,
            sources={str(index): list(targets[index]) if index in targets else None for index in missing})
        path = folder / 'request.json'
        write_public(str(path), request)
        digest = hashlib.sha256(_raw(path, 4096)).hexdigest()
        # The discovery pointer is replaceable; the challenge and replies
        # still belong to the requester's private temporary directory.
        _write_visualization(root / 'active.json', {'challenge': folder.name})
        while expected and time.monotonic_ns() < expires:
            for index in list(expected):
                reply = folder / f'validator-{index}.json'
                if not reply.is_file():
                    continue
                try:
                    value = _json(_raw(reply, 4096))
                    answers[index] = _check_live_head_reply(value, digest, index,
                        invites[index]['owner_peer_key'], 4 if index in targets else 1)
                except (ValueError, OSError):
                    continue  # A concurrent publication may still be incomplete.
                if time.monotonic_ns() >= expires:
                    _fail('FIVE_WALLET_WALLET_BUSY')
                expected.remove(index)
            if expected:
                time.sleep(.04)
    if expected:
        _fail('FIVE_WALLET_WALLET_BUSY')
    return answers


def _local_head_request(folder, index, anchor, observed_at, state):
    raw = _raw(folder / 'request.json', 4096)
    request = _json(raw)
    if (type(request) is not dict or set(request) != {'schema', 'challenge', 'plan', 'plan_name', 'genesis',
            'requester', 'started', 'expires', 'sources'} or request['schema'] != _LIVE_HEAD_SCHEMA
            or request['challenge'] != folder.name or request['genesis'] != anchor['genesis_hash']
            or type(request['expires']) is not int or not 0 < request['expires'] - observed_at <= _LIVE_HEAD_TIMEOUT
            or type(request['requester']) is not int or not 0 < request['requester'] <= 0xffffffff
            or type(request['started']) not in (int, float) or not 0 < request['started'] < 10**10
            or type(request['plan_name']) is not str or not FIVE_WALLET_PLAN_PATTERN.fullmatch(request['plan_name'])
            or type(request['sources']) is not dict or not set(request['sources']) <= {'0', '1', '2', '3'}
            or str(index) not in request['sources']):
        _fail('FIVE_WALLET_LIVE_REQUEST')
    _sha(request['plan'])
    if abs(_live_head_started(request['requester']) - request['started']) > .01:
        _fail('FIVE_WALLET_LIVE_REQUEST')
    plan = state / 'implementation-output' / FULL_REPORT_DIRECTORY / request['plan_name']
    plan_raw = _raw(plan, 4096)
    if plan.with_suffix('.STARTED').exists() or is_link(plan.with_suffix('.STARTED')):
        _fail('ALREADY_CONSUMED')
    if hashlib.sha256(plan_raw).hexdigest() != request['plan']:
        _fail('FIVE_WALLET_LIVE_REQUEST')
    genesis, _, targets = _five_wallet_plan(plan_raw, request['requester'], 4)
    target = targets.get(index)
    if genesis != request['genesis'] or request['sources'][str(index)] != (list(target) if target is not None else None):
        _fail('FIVE_WALLET_LIVE_REQUEST')
    return hashlib.sha256(raw).hexdigest(), target, request['expires']


def publish_live_five_wallet_head(protocol, observation):
    """Answer one local challenge from existing protected validator state."""
    from backend.gg_local_testnet_worker import LocalTestnetTopology
    from backend.gg_protocol_setup import write_public

    node, owner = protocol.node, protocol.owner
    index = protocol._local_validator_index
    root = _live_head_root()
    if (node is None or owner is None or type(index) is not int or not 0 <= index < 4
            or node.role != 'VALIDATOR' or observation.get('node_ready') is not True
            or observation.get('genesis_hash') != node.anchor['genesis_hash']
            or observation.get('connection_state') != 'CONNECTED' or protocol._cancel.is_set()
            or not root.is_dir() or any(is_link(item) for item in (root, *root.parents))):
        return
    lifetime = node._node
    try:
        pointer = _json(_raw(root / 'active.json', 1024))
        if (type(pointer) is not dict or set(pointer) != {'challenge'} or type(pointer['challenge']) is not str
                or not _LIVE_HEAD_DIRECTORY.fullmatch(pointer['challenge'])):
            return
        folder = root / pointer['challenge']
        reply = folder / f'validator-{index}.json'
        if reply.exists():
            return
        testnet = owner.root.parents[3]
        request, target, expires = _local_head_request(folder, index, node.anchor, time.monotonic_ns(), testnet.parent)
        topology = LocalTestnetTopology(testnet)
        manifest = topology._load()
        row, invite = manifest['nodes'][index], topology._invites[index]
        if (node.anchor != topology._bootstrap['pin'] or owner.name != row['owner']
                or node.profile.name != row['validator'] or node.profile.account_reference()
                    != {'profile':row['account'], 'public_key':invite['account_key']}):
            return
        account = protocol.accounts.get(row['account'])
        if account is None:
            return
        with _locked_live_sources(owner, account):
            digests = _five_wallet_source_digests(topology.root / 'data' / 'goldgoblins', row, invite,
                node.anchor, target, account, owner)
            if (protocol.node is not node or node._node is not lifetime or protocol.owner is not owner
                    or protocol.accounts.get(row['account']) is not account or protocol._cancel.is_set()
                    or time.monotonic_ns() >= expires):
                return
            signer = owner.signers()[0]
            if signer.pubkey().hex() != invite['owner_peer_key']:
                return
            body = dict(request=request, index=index, pid=os.getpid(),
                started=_live_head_started(os.getpid()), digests=digests)
            signature = signer.sign_message(_LIVE_HEAD_DOMAIN + _pack(body)).hex()
        if time.monotonic_ns() < expires:
            write_public(str(reply), {'body':body, 'signature':signature})
    except (OSError, ValueError, sqlite3.Error, KeyError):
        return


def _five_wallet_recovery_targets(rows, count):
    if type(rows) is not list or not 1<=len(rows)<=count:
        _fail('FIVE_WALLET_RECOVERY_TARGET')
    targets = {}
    for row in rows:
        if type(row) is not dict or set(row)!={'validator_index','producer_slot','core_id'}:
            _fail('FIVE_WALLET_RECOVERY_TARGET')
        index, slot = row['validator_index'], row['producer_slot']
        if type(index) is not int or not 0<=index<count or index in targets or type(slot) is not int or slot not in (0,1):
            _fail('FIVE_WALLET_RECOVERY_TARGET')
        targets[index] = slot, _sha(row['core_id'])
    return targets

def _five_wallet_recovery_input(data, row, invite, wallet, target, *, owner=None):
    from backend import gg_financial_wire as wire, gg_node_store as store
    from backend.gg_ed25519 import verify_signature
    from backend.gg_financial_account import AccountProfile
    from backend.gg_protocol_producer import _core_digest

    slot, identifier = target
    path = store.profile_path(row['owner'], directory=data / 'dag-nodes') / 'node.sqlite3'
    if any(is_link(p) for p in (path, *path.parents)) or path.stat().st_nlink!=1:
        _fail('FIVE_WALLET_RECOVERY_SOURCE')
    def read(db):
        if db.execute('PRAGMA application_id').fetchone()!=(store.APPLICATION_ID,):
            _fail('FIVE_WALLET_RECOVERY_SOURCE')
        encoded=dict(db.execute('SELECT name,value FROM metadata'))
        signed=store.unpack(encoded['head'])
        descriptor=store.unpack(encoded['descriptor'])
        owner, *keys=descriptor['public_keys']
        if owner!=invite['owner_peer_key'] or signed['body']['binding']!=store._raw_metadata_binding(encoded):
            _fail('FIVE_WALLET_RECOVERY_SOURCE')
        verify_signature(bytes.fromhex(owner),store.HEAD_DOMAIN+store.pack(signed['body']),bytes.fromhex(signed['signature']))
        state=store.unpack(encoded['protocol_producer'])
        if (state['anchor']!=wallet['anchor'] or state['owner_key']!=owner or state['producer_keys']!=keys
                or state.get('fault') or state['broadcast'].get(identifier)!='ATTEMPTED'):
            _fail('FIVE_WALLET_RECOVERY_SOURCE')
        result=db.execute('SELECT identifier,core,wire_hash,wire_bytes FROM protocol_cores '
            'WHERE producer=? AND core IS NOT NULL AND length(core)<=? ORDER BY sequence LIMIT 1',
            (keys[slot],wire.MAX_RAW)).fetchone()
        work=db.execute('SELECT wire FROM protocol_work WHERE identifier=? AND length(wire)<=?',
            (identifier,wire.MAX_RAW)).fetchone()
        return encoded, keys, state, result, work

    if owner is not None:
        with owner._lock:
            if (type(owner) is not store.NodeProfile or owner.root != path.parent or owner._closed or owner._failed
                    or owner._db is None or owner._lease is None or owner._db.in_transaction):
                _fail('FIVE_WALLET_RECOVERY_SOURCE')
            encoded, keys, state, result, work = read(owner._db)
    else:
        try:
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=0)) as db:
                db.execute('PRAGMA trusted_schema=OFF')
                db.execute('BEGIN')
                encoded, keys, state, result, work = read(db)
        except sqlite3.Error as exc:
            if getattr(exc, 'sqlite_errorcode', 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                _fail('FIVE_WALLET_WALLET_BUSY')
            raise
    if result is None or result[0]!=identifier or work is None:
        _fail('FIVE_WALLET_RECOVERY_SOURCE')
    _,raw,digest,size=result
    work_hash=hashlib.sha256(work[0]).hexdigest()
    if (_core_digest(raw)!=identifier or hashlib.sha256(raw).hexdigest()!=digest or len(raw)!=size
            or work_hash!=state['work'].get(identifier)):
        _fail('FIVE_WALLET_RECOVERY_SOURCE')
    body=store.unpack(raw)['body']; payments=body['payments']; sender=wallet['public_key']
    if body['producer_key']!=keys[slot] or not 1<=len(payments)<=wire.MAX_PAYMENTS:
        _fail('FIVE_WALLET_RECOVERY_SOURCE')
    start=int(payments[0]['body']['nonce'])
    if any(payment['body']['sender']!=sender or int(payment['body']['nonce'])!=start+offset
            for offset,payment in enumerate(payments)):
        _fail('FIVE_WALLET_RECOVERY_SOURCE')
    matches=[item for item in wallet['payment_submissions'].values() if int(item['first_nonce'])<=start<int(item['end_nonce'])]
    if len(matches)!=1 or matches[0]['state']!='ATTEMPTED':
        _fail('FIVE_WALLET_RECOVERY_SOURCE')
    submission=matches[0]
    attempt=submission.get('creator_attempt') or {}
    end=start+len(payments)
    if attempt.get('key')!=keys[slot] or end>int(submission['end_nonce']):
        _fail('FIVE_WALLET_RECOVERY_SOURCE')
    if 'renewal_ranges' in attempt:
        until=wire.counter(attempt['until'])
        ranges=attempt['renewal_ranges']
        if until>int(submission['end_nonce']):_fail('FIVE_WALLET_RECOVERY_SOURCE')
        AccountProfile._validate_renewal_ranges(ranges,int(submission['first_nonce']),until)
        if [identifier,str(start),str(end)] not in ranges:_fail('FIVE_WALLET_RECOVERY_SOURCE')
    elif attempt.get('until')!=str(end):
        _fail('FIVE_WALLET_RECOVERY_SOURCE')
    return hashlib.sha256(encoded['head']).hexdigest(), digest, work_hash


def _five_wallet_relay_input(inbox, pin, owner_key, validator_accounts):
    from backend.gg_protocol_inbox import MAX_ACTIVE, MAX_META, MAX_TERMINAL, validate_admission_record
    from backend.gg_node_store import unpack

    records = list(inbox.glob('*.admission.json'))
    if len(records) > MAX_ACTIVE + MAX_TERMINAL:
        _fail('FIVE_WALLET_SOURCE')
    active = []
    for record_path in records:
        raw = _raw(record_path, MAX_META)
        identifier = record_path.name.removesuffix('.admission.json')
        body = validate_admission_record(unpack(raw), identifier, pin, owner_key)
        if body['terminal_proof'] is None and body['paused_nonce'] is None:
            active.append((identifier,raw,body))
    if len(active) != 1:
        _fail('FIVE_WALLET_SOURCE')
    identifier, raw, body = active[0]
    if body['sender'] in validator_accounts:
        _fail('FIVE_WALLET_SOURCE')
    document = _raw(inbox / (identifier+'.document'), body['document_bytes'])
    if len(document) != body['document_bytes'] or hashlib.sha256(document).hexdigest() != identifier:
        _fail('FIVE_WALLET_SOURCE')
    return body['sender'], [hashlib.sha256(raw).hexdigest(), identifier]


def _five_wallet_light_inputs(client, bootstrap, relay_key, sender):
    from backend import gg_protocol_provisioning as provisioning, gg_protocol_setup as setup

    raw = {name: _raw(client / name, 256*1024) for name in (
        'cli-run/run.json', 'cli-run/bootstrap.json', 'cli-run/settings.json',
        'cli-card.json', 'relay-endpoint.json', 'cli-identity.json')}
    run, bundle, settings, card, endpoint, identity = map(_json, raw.values())
    setup.validate_operator_start(run)
    pin = bootstrap['pin']
    client_card = setup._client_document(card, pin)
    route = setup._endpoint_document(endpoint, bootstrap)
    if (provisioning.validate_bootstrap(bundle) != bootstrap or settings != route
            or route['host'] != '127.0.0.1' or route['server_key'] != relay_key):
        _fail('FIVE_WALLET_LOOPBACK')
    if (run['role'] != 'LIGHT' or len(run['account_profiles']) != 1
            or run['bootstrap_path'] != 'bootstrap.json' or run['settings_path'] != 'settings.json'
            or run['account_submissions'] or run['pool_work'] is not None
            or client_card['role'] != 'LIGHT'
            or identity != {'schema':'gg.acceptance.cli-identity.v1', 'genesis_hash':pin['genesis_hash'],
                'owner':run['owner_profile'], 'profile':run['native_profile'],
                'account':run['account_profiles'][0], 'address':'0x'+sender,
                'peer_key':client_card['node_key'], 'role':'LIGHT', 'voting_authority':False}):
        _fail('FIVE_WALLET_SOURCE')
    return [hashlib.sha256(data).hexdigest() for data in raw.values()]


def _approval_request(value, *, current_gui_pid):
    project, state = PROJECT_ROOT.absolute(), STATE_ROOT.absolute()
    output = state / 'implementation-output'
    path = _path(value, output)
    if (path.parent == output or not re.fullmatch(r'GUI-CLI-PAYMENT-PLAN-[A-Za-z0-9-]+\.json', path.name)
            or not owned_by_current_user(output) or not owned_by_current_user(path.parent)):
        _fail('PATH_INVALID')
    data = _raw(path, MAX_PLAN_BYTES)
    plan = _json(data)
    if (not isinstance(plan, dict) or set(plan) != TOP_KEYS or plan.get('schema') != SCHEMA
            or plan.get('state') != 'PREPARED_NOT_APPROVED' or plan.get('limits') != LIMITS
            or any(type(plan['limits'][key]) is not int for key in LIMITS) or plan.get('scope') != SCOPE):
        _fail('SCOPE_INVALID')
    for marker in ('CLAIM', 'CONFIRM-CONSUMED', 'RESULT'):
        candidate = path.with_name(path.name.replace('-PLAN-', '-' + marker + '-', 1))
        if candidate.exists() or is_link(candidate):
            _fail('ALREADY_CONSUMED')
    task, sources, bindings = plan['task'], plan['sources'], plan['bindings']
    if (not isinstance(task, dict) or set(task) != TASK_KEYS or task['schema'] != 'gg.gui-cli-payment-task.v1'
            or task['amount_atomic'] != '1' or task['max_fee_atomic'] != '516'
            or type(task['expected_index']) is not int or task['expected_index'] != 0
            or not isinstance(sources, dict) or set(sources) != {'backend/'+name+'.py' for name in SOURCE_NAMES}
            or task['source_binding'] != sources or hashlib.sha256(_pack(task)).hexdigest() != _sha(plan['task_sha256'])
            or not isinstance(bindings, dict) or not 1 <= len(bindings) <= 128):
        _fail('TASK_INVALID')
    for name, expected in sources.items():
        _matches(_path(project / name, project), expected)
    task_path = path.with_name(path.name.replace('-PLAN-', '-TASK-', 1))
    if _json(_raw(task_path, MAX_PLAN_BYTES)) != task:
        _fail('TASK_CHANGED')
    allowed_project = {'main.py', 'startup.py', 'FILE-CATALOG.json', 'gg-desk',
        'qml/components/GGParallelDagDashboard.qml', 'qml/components/LocalTestnetPaymentPopup.qml'}
    seen = set()
    for name, expected in bindings.items():
        target = Path(name)
        if target.is_relative_to(project):
            target = _path(target, project)
            if target.relative_to(project).as_posix() not in allowed_project:
                _fail('FROZEN_PATH_INVALID')
        elif target.is_relative_to(path.parent):
            target = _path(target, path.parent)
            if (target.parent != path.parent or
                    target.name not in REPORT_INPUTS and REPORT_JSON.fullmatch(target.name) is None):
                _fail('FROZEN_PATH_INVALID')
        else:
            target = _path(target, state / 'dagoblin-local-testnet')
            if PUBLIC_INPUT.fullmatch(target.relative_to(state / 'dagoblin-local-testnet').as_posix()) is None:
                _fail('FROZEN_PATH_INVALID')
        _matches(target, expected)
        seen.add(target)
    template = _path(task['cli_template_path'], path.parent)
    if (template not in seen or REPORT_JSON.fullmatch(template.name) is None
            or 'TEMPLATE' not in template.name or not {project/'main.py', project/'startup.py',
                project/'FILE-CATALOG.json', path.parent/'run_gui_cli_payment_acceptance.py',
                path.parent/'gui_payment_cli_readonly.py', state/'dagoblin-local-testnet/topology.json',
                state/'dagoblin-local-testnet/workspace.json'} <= seen):
        _fail('FROZEN_INPUT_MISSING')
    _matches(template, task['cli_template_sha256'])
    cfg = _json(_raw(template, MAX_PLAN_BYTES))
    topology = _json(_raw(state/'dagoblin-local-testnet/topology.json', MAX_PLAN_BYTES))
    if (topology.get('environment') != 'TESTNET' or not isinstance(topology.get('nodes'), list)
            or len(topology['nodes']) != 4 or topology.get('genesis_hash') != _sha(task['genesis_hash'])
            or cfg.get('genesis_hash') != task['genesis_hash'] or cfg.get('cli_address') != task['expected_recipient']
            or topology['nodes'][0].get('account') != 'LocalGovA'):
        _fail('GENESIS_OR_TARGET_CHANGED')
    root = state/'dagoblin-local-testnet'
    topology_files = topology.get('files')
    if not isinstance(topology_files, dict) or not 1 <= len(topology_files) <= 64:
        _fail('TOPOLOGY_FILES_INVALID')
    required = {project/name for name in allowed_project}
    required.update(root/name for name in ROOT_INPUTS)
    required.update(root/'client-session'/name for name in CLIENT_INPUTS)
    required.update(path.parent/name for name in REPORT_INPUTS)
    for name in topology_files:
        target = _path(root/name, root)
        if not target.relative_to(root).as_posix().startswith('public/'):
            _fail('TOPOLOGY_FILES_INVALID')
        required.add(target)
    for prefix in REPORT_JSON_PREFIXES:
        matches = [target for target in seen if target.parent == path.parent and target.name.startswith(prefix)]
        if len(matches) != 1:
            _fail('FROZEN_INPUT_MISSING')
        required.add(matches[0])
    if seen != required or template not in required:
        _fail('FROZEN_INPUT_MISSING')
    if (task['expected_sender'] != plan['originals']['LocalGovA']['address']
            or task['expected_recipient'] != plan['originals'][cfg['account_profile']]['address']
            or Path(task['baseline_result_path']) != path.with_name(path.name.replace('-PLAN-', '-BASELINE-', 1))):
        _fail('TASK_TARGET_INVALID')
    gui = plan['gui']
    if (not isinstance(gui, dict) or set(gui) != {'created', 'handle', 'pid', 'workspace'}
            or Path(gui['workspace']) != project or type(gui['pid']) is not int or gui['pid'] <= 0
            or type(gui['handle']) is not int or gui['handle'] <= 0
            or type(gui['created']) not in (int, float) or not math.isfinite(gui['created']) or gui['created'] <= 0
            or current_gui_pid is not None and gui['pid'] != current_gui_pid):
        _fail('DESKTOP_CHANGED')
    if current_gui_pid is not None:
        import psutil
        if psutil.Process(current_gui_pid).create_time() != gui['created']:
            _fail('DESKTOP_CHANGED')
    native = plan['native']
    tools = TOOLS_ROOT/'gg-consensus'
    if not isinstance(native, dict) or set(native) != {'binary', 'binary_sha256', 'receipt_sha256'}:
        _fail('NATIVE_INVALID')
    receipt_path = _path(tools/'build-manifest.json', tools)
    _matches(receipt_path, native['receipt_sha256'], MAX_PLAN_BYTES)
    receipt = _json(_raw(receipt_path, MAX_PLAN_BYTES))
    binary = _path(native['binary'], tools)
    if (binary.parent != tools or binary.name != receipt.get('binary')
            or receipt.get('binary_sha256') != native['binary_sha256']
            or receipt.get('schema') != 'gg.consensus.build.v1'):
        _fail('NATIVE_INVALID')
    _matches(binary, native['binary_sha256'], 256*1024**2)
    if (not isinstance(plan['phases'], dict) or set(plan['phases']) != {'baseline', 'gui-review', 'warm', 'cold'}
            or any(hashlib.sha256(_pack(dict(phase=phase, task=task, bindings=bindings))).hexdigest() != _sha(expected)
                for phase, expected in plan['phases'].items())):
        _fail('PHASE_INVALID')
    revision = hashlib.sha256(_pack(dict(plan_sha256=hashlib.sha256(data).hexdigest(),
        workspace=str(project), genesis=task['genesis_hash'], native=native))).hexdigest()
    return dict(summary=SUMMARY, plan_path=str(path), context=dict(object_id='local.dagoblin.gui_cli_payment_plan',
        sha256=revision, source_path='(prepared-local-testnet-plan)', provenance='EXACT_LOCAL_TESTNET_PLAN'))


def _full_originals(value, accounts):
    if not isinstance(value, dict) or set(value) != accounts:
        _fail('ORIGINALS_INVALID')
    for item in value.values():
        if (not isinstance(item, dict) or set(item) != {'address', 'nonce', 'count', 'hashes'}
                or not isinstance(item['address'], str) or re.fullmatch('0x[0-9a-f]{64}', item['address']) is None
                or type(item['count']) is not int or not 0 <= item['count'] <= 8192
                or not isinstance(item['nonce'], str) or re.fullmatch('0|[1-9][0-9]{0,19}', item['nonce']) is None
                or not isinstance(item['hashes'], dict)
                or set(item['hashes']) != {str(n) for n in range(1, item['count'] + 1)}):
            _fail('ORIGINALS_INVALID')
        for expected in item['hashes'].values():
            _sha(expected)


def _full_cores(value):
    if not isinstance(value, dict) or set(value) != {'LocalOwner' + letter for letter in 'ABCD'}:
        _fail('HISTORY_INVALID')
    for owner, item in value.items():
        if (not isinstance(item, dict) or type(item.get('schema_version')) is not int
                or type(item.get('producer_tables')) is not bool or not isinstance(item.get('public_keys'), list)
                or not 1 <= len(item['public_keys']) <= 3 or len(set(item['public_keys'])) != len(item['public_keys'])):
            _fail('HISTORY_INVALID')
        for key in item['public_keys']:
            _sha(key)
        if item['schema_version'] == 3:
            if owner != 'LocalOwnerD' or item['producer_tables'] is not False or set(item) != {'schema_version', 'producer_tables', 'public_keys'}:
                _fail('HISTORY_INVALID')
            continue
        fields = {'schema_version', 'producer_tables', 'public_keys', 'cores'} | ({'old_C72'} if owner == 'LocalOwnerC' else set())
        if (item['schema_version'] != 7 or item['producer_tables'] is not True or set(item) != fields
                or not isinstance(item['cores'], dict) or len(item['cores']) > 4096):
            _fail('HISTORY_INVALID')
        for identifier, core in item['cores'].items():
            _sha(identifier)
            if (not isinstance(core, dict) or set(core) != {'producer', 'sequence', 'wire_hash', 'wire_bytes', 'active_sha256'}
                    or type(core['sequence']) is not int or core['sequence'] < 0
                    or type(core['wire_bytes']) is not int or not 0 < core['wire_bytes'] <= 1024**2):
                _fail('HISTORY_INVALID')
            for field in ('producer', 'wire_hash'):
                _sha(core[field])
            if core['active_sha256'] is not None and _sha(core['active_sha256']) != core['wire_hash']:
                _fail('HISTORY_INVALID')
        if owner == 'LocalOwnerC':
            old = item['old_C72']
            if (not isinstance(old, dict) or set(old) != {'identifier', 'work_sha256', 'marker'}
                    or old['identifier'] not in item['cores'] or not isinstance(old['marker'], str)
                    or not 1 <= len(old['marker']) <= 64):
                _fail('HISTORY_INVALID')
            if old['work_sha256'] is not None:
                _sha(old['work_sha256'])


def _full_approval_request(value, *, current_gui_pid):
    """Validate public frozen FULL CLI inputs without opening any profile.

    Profile authentication belongs to the separately approved finite runner.
    This parser reads only the explicit source/public inventory and native
    receipt/binary, never databases, private authorities or controller imports.
    """
    project, state = PROJECT_ROOT.absolute(), STATE_ROOT.absolute()
    output = state/'implementation-output'
    report = output/FULL_REPORT_DIRECTORY
    path = _path(value, report)
    match = FULL_PLAN_PATTERN.fullmatch(path.name)
    if (path.parent != report or match is None or not owned_by_current_user(output)
            or not owned_by_current_user(report)):
        _fail('PATH_INVALID')
    suffix = match[1]
    activation = report/('DESKTOP-FULL-CLI-PASSIVE-' + suffix + '.json')
    sibling = lambda marker: path.with_name(path.name.replace('-PLAN-', '-' + marker + '-', 1))
    for marker in ('CLAIM', 'CONFIRM-CONSUMED', 'RESULT', *FULL_PATH_MARKERS.values(),
            'COLD-REQUEST', 'VISUAL-REQUEST', 'VISUAL-OBSERVED'):
        candidate = sibling(marker)
        if candidate.exists() or is_link(candidate):
            _fail('ALREADY_CONSUMED')
    data = _raw(path, MAX_PLAN_BYTES)
    plan = _json(data)
    if (not isinstance(plan, dict) or set(plan) != TOP_KEYS or plan.get('schema') != FULL_SCHEMA
            or plan.get('state') != 'PREPARED_NOT_APPROVED' or plan.get('limits') != FULL_LIMITS
            or any(type(plan['limits'][key]) is not int for key in FULL_LIMITS)
            or plan.get('scope') != FULL_SCOPE):
        _fail('SCOPE_INVALID')
    task, sources, bindings = plan['task'], plan['sources'], plan['bindings']
    if (not isinstance(task, dict) or set(task) != FULL_TASK_KEYS
            or task['schema'] != 'gg.gui-full-cli-payment-task.v1'
            or task['amount_atomic'] != '1' or task['max_fee_atomic'] != '516'
            or type(task['expected_index']) is not int or task['expected_index'] != 0
            or task['limits'] != FULL_LIMITS
            or any(type(task['limits'][key]) is not int for key in FULL_LIMITS)
            or not isinstance(sources, dict)
            or set(sources) != {'backend/' + name + '.py' for name in FULL_SOURCE_NAMES}
            or task['source_binding'] != sources
            or hashlib.sha256(_pack(task)).hexdigest() != _sha(plan['task_sha256'])
            or not isinstance(bindings, dict) or not 1 <= len(bindings) <= 128):
        _fail('TASK_INVALID')
    identity = task['identity']
    if (not isinstance(identity, dict) or set(identity) != FULL_IDENTITY_KEYS
            or any(not isinstance(identity[key], str)
                or re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}', identity[key]) is None
                for key in ('owner_profile', 'base_profile', 'replica_profile', 'account_profile'))
            or len({identity[key] for key in ('owner_profile', 'base_profile', 'replica_profile', 'account_profile')}) != 4):
        _fail('TASK_TARGET_INVALID')
    for key in ('owner_key', 'node_key', 'base_node_key'):
        _sha(identity[key])
    if identity['node_key'] == identity['base_node_key']:
        _fail('TASK_TARGET_INVALID')
    if (not isinstance(task['paths'], dict) or set(task['paths']) != set(FULL_PATH_MARKERS)
            or any(_path(task['paths'][key], report) != sibling(marker)
                for key, marker in FULL_PATH_MARKERS.items())):
        _fail('TASK_TARGET_INVALID')
    for name, expected in sources.items():
        # Exact public distributor sources can be installer-owned. Their
        # approved byte pins, no-link regular-file and size checks still hold.
        _matches(_path(project/name, project), expected, require_owner=False)
    if _json(_raw(sibling('TASK'), MAX_PLAN_BYTES)) != task:
        _fail('TASK_CHANGED')
    root = state/'dagoblin-local-testnet'
    catalog = DATA_HOME.absolute()/'goldgoblins/protocol-connections/catalog.json'
    if _path(task['catalog_path'], catalog.parent) != catalog:
        _fail('FROZEN_PATH_INVALID')
    report_json = (FULL_REPORT_JSON - {FULL_ACTIVATION}) | {activation.name}
    seen = set()
    for name, expected in bindings.items():
        target = Path(name)
        require_owner = True
        if target.is_relative_to(project):
            target = _path(target, project)
            if target.relative_to(project).as_posix() not in FULL_PROJECT_INPUTS:
                _fail('FROZEN_PATH_INVALID')
            require_owner = False
        elif target.is_relative_to(report):
            target = _path(target, report)
            if target.parent != report or target.name not in FULL_REPORT_INPUTS | report_json:
                _fail('FROZEN_PATH_INVALID')
        elif target == catalog:
            target = _path(target, catalog.parent)
        else:
            target = _path(target, root)
            if PUBLIC_INPUT.fullmatch(target.relative_to(root).as_posix()) is None:
                _fail('FROZEN_PATH_INVALID')
        if target in seen:
            _fail('FROZEN_PATH_INVALID')
        _matches(target, expected, require_owner=require_owner)
        seen.add(target)
    required = {project/name for name in FULL_PROJECT_INPUTS}
    required.update(root/name for name in ROOT_INPUTS)
    required.update(root/'client-session'/name for name in CLIENT_INPUTS)
    required.update(report/name for name in FULL_REPORT_INPUTS | report_json)
    required.add(catalog)
    if not required <= seen:
        _fail('FROZEN_INPUT_MISSING')
    topology = _json(_raw(root/'topology.json', MAX_PLAN_BYTES))
    topology_files = topology.get('files')
    if (topology.get('environment') != 'TESTNET' or topology.get('genesis_hash') != _sha(task['genesis_hash'])
            or not isinstance(topology.get('nodes'), list) or len(topology['nodes']) != 4
            or [node.get('account') for node in topology['nodes']] != ['LocalGov' + letter for letter in 'ABCD']
            or not isinstance(topology_files, dict) or not 1 <= len(topology_files) <= 64):
        _fail('GENESIS_OR_TARGET_CHANGED')
    for name, expected in topology_files.items():
        target = _path(root/name, root)
        if (not target.relative_to(root).as_posix().startswith('public/')
                or PUBLIC_INPUT.fullmatch(target.relative_to(root).as_posix()) is None):
            _fail('TOPOLOGY_FILES_INVALID')
        if bindings.get(str(target)) != _sha(expected):
            _fail('FROZEN_INPUT_MISSING')
        required.add(target)
    if seen != required:
        _fail('FROZEN_INPUT_MISSING')
    _matches(catalog, task['catalog_sha256'])
    connection_catalog = _json(_raw(catalog, 4*1024**2))
    if (not isinstance(connection_catalog, dict) or set(connection_catalog) != {'schema', 'connections'}
            or connection_catalog['schema'] != 'gg.protocol.connections.v2'
            or not isinstance(connection_catalog['connections'], list) or len(connection_catalog['connections']) != 1):
        _fail('CATALOG_INVALID')
    entry = connection_catalog['connections'][0]
    if (not isinstance(entry, dict) or set(entry) != {'id', 'label', 'owner_profile', 'native_profile',
                'base_role', 'account_profiles', 'bootstrap', 'endpoints', 'limits'}
            or entry['owner_profile'] != identity['owner_profile'] or entry['native_profile'] != identity['base_profile']
            or entry['base_role'] != 'LIGHT' or entry['account_profiles'] != [identity['account_profile']]
            or entry['bootstrap']['pin']['genesis_hash'] != task['genesis_hash']
            or entry['id'] != hashlib.sha256(json.dumps([task['genesis_hash'], identity['owner_profile'], identity['base_profile']],
                sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()[:24]
            or identity['replica_profile'] != 'Mode_' + entry['id'] + '_R'):
        _fail('GENESIS_OR_TARGET_CHANGED')
    template = _json(_raw(report/'DESKTOP-CLI-CONTINUATION-TASK-06-TEMPLATE-2026-11-16.json', MAX_PLAN_BYTES))
    if (template.get('genesis_hash') != task['genesis_hash'] or template.get('cli_address') != task['expected_recipient']
            or template.get('account_profile') != identity['account_profile']):
        _fail('GENESIS_OR_TARGET_CHANGED')
    public_cli = _json(_raw(root/'client-session/cli-identity.json', MAX_PLAN_BYTES))
    public_run = _json(_raw(root/'client-session/cli-run/run.json', MAX_PLAN_BYTES))
    if (public_cli.get('owner') != identity['owner_profile'] or public_cli.get('profile') != identity['base_profile']
            or public_cli.get('account') != identity['account_profile'] or public_cli.get('address') != task['expected_recipient']
            or public_cli.get('genesis_hash') != task['genesis_hash'] or public_cli.get('peer_key') != identity['base_node_key']
            or public_cli.get('role') != 'LIGHT' or public_cli.get('voting_authority') is not False
            or public_run.get('owner_profile') != identity['owner_profile'] or public_run.get('native_profile') != identity['base_profile']
            or public_run.get('account_profiles') != [identity['account_profile']] or public_run.get('role') != 'LIGHT'
            or public_run.get('producer') is not False or public_run.get('mining') is not None
            or public_run.get('pools') != [] or public_run.get('relay') is not None
            or public_run.get('account_submissions') != [] or public_run.get('pool_work') is not None):
        _fail('GENESIS_OR_TARGET_CHANGED')
    _full_originals(plan['originals'], {'LocalGov' + letter for letter in 'ABCD'} | {identity['account_profile']})
    cli_originals = plan['originals'][identity['account_profile']]
    preservation = task['preservation']
    if (not isinstance(preservation, dict) or set(preservation) != {'original_count', 'next_nonce', 'originals_sha256'}
            or type(preservation['original_count']) is not int
            or task['expected_sender'] != plan['originals']['LocalGovA']['address']
            or task['expected_recipient'] != cli_originals['address']
            or task['preservation'] != dict(original_count=cli_originals['count'], next_nonce=cli_originals['nonce'],
                originals_sha256=cli_originals['hashes'])):
        _fail('TASK_TARGET_INVALID')
    passive = _json(_raw(activation, MAX_PLAN_BYTES))
    if (passive.get('identity') != identity or passive.get('preservation') != task['preservation']
            or passive.get('gui') != plan['gui'] or passive.get('replica', {}).get('expected_role') != 'REPLICA'
            or passive.get('replica', {}).get('zero_voting_power_required') is not True):
        _fail('PASSIVE_TARGET_CHANGED')
    gui = plan['gui']
    if (not isinstance(gui, dict) or set(gui) != {'created', 'handle', 'pid', 'workspace'}
            or _path(gui['workspace'], project) != project or type(gui['pid']) is not int or gui['pid'] <= 0
            or type(gui['handle']) is not int or gui['handle'] <= 0
            or type(gui['created']) not in (int, float) or not math.isfinite(gui['created']) or gui['created'] <= 0
            or current_gui_pid is not None and gui['pid'] != current_gui_pid):
        _fail('DESKTOP_CHANGED')
    if current_gui_pid is not None:
        import psutil
        if psutil.Process(current_gui_pid).create_time() != gui['created']:
            _fail('DESKTOP_CHANGED')
    native, tools = plan['native'], TOOLS_ROOT.absolute()/'gg-consensus'
    if (not isinstance(native, dict) or set(native) != FULL_NATIVE_KEYS or task['native'] != native
            or _path(task['tools_root'], tools) != tools
            or _path(native['receipt_path'], tools) != tools/'build-manifest.json'):
        _fail('NATIVE_INVALID')
    _matches(tools/'build-manifest.json', native['receipt_sha256'], MAX_PLAN_BYTES, require_owner=False)
    receipt = _json(_raw(tools/'build-manifest.json', MAX_PLAN_BYTES, require_owner=False))
    binary = _path(native['binary'], tools)
    if (binary.parent != tools or binary.name != receipt.get('binary')
            or receipt.get('binary_sha256') != native['binary_sha256'] or receipt.get('schema') != 'gg.consensus.build.v1'):
        _fail('NATIVE_INVALID')
    _matches(binary, native['binary_sha256'], 256*1024**2, require_owner=False)
    if plan['preparation_authority_fingerprint'] is not None:
        _sha(plan['preparation_authority_fingerprint'])
    captures = plan['preparation_existing_captures']
    if (not isinstance(captures, list) or len(captures) > 4096 or captures != sorted(set(captures))):
        _fail('HISTORY_INVALID')
    for capture in captures:
        _sha(capture)
    _sha(plan['relay_before_sha256'])
    if not isinstance(plan['historical_basis'], str) or not 1 <= len(plan['historical_basis']) <= 2048:
        _fail('HISTORY_INVALID')
    _full_cores(plan['cores'])
    if (not isinstance(task['native_a_active_cores'], dict)
            or _pack(task['native_a_active_cores']) != _pack({identifier: core
                for identifier, core in plan['cores']['LocalOwnerA']['cores'].items()
                if core['active_sha256'] is not None})):
        _fail('NATIVE_ACTIVE_CORES_INVALID')
    if (not isinstance(plan['phases'], dict) or set(plan['phases']) != {'baseline', 'gui-review', 'warm', 'cold'}
            or any(hashlib.sha256(_pack(dict(phase=phase, task=task, bindings=bindings))).hexdigest() != _sha(expected)
                for phase, expected in plan['phases'].items())):
        _fail('PHASE_INVALID')
    revision = hashlib.sha256(_pack(dict(plan_sha256=hashlib.sha256(data).hexdigest(),
        workspace=str(project), genesis=task['genesis_hash'], native=native))).hexdigest()
    return dict(summary=FULL_SUMMARY, plan_path=str(path), context=dict(object_id='local.dagoblin.gui_full_cli_payment_plan',
        sha256=revision, source_path='(prepared-local-testnet-plan)', provenance='EXACT_LOCAL_TESTNET_PLAN'))


def return_plan_revision(value, *, current_gui_pid=None):
    """Revalidate a running return plan's context, never request/grant approval.

    Only the ordinary approval_request entry point proposes a fresh task. This
    read-only continuation check does not make a consumed plan fresh again.
    """
    try:
        return _return_approval_request(value,current_gui_pid=current_gui_pid,initial=False)['context']
    except TestnetPlanError:
        raise
    except (OSError,TypeError,KeyError,AttributeError,ValueError,RecursionError):
        _fail('INPUT_INVALID')


def _return_transition(task, originals):
    transition = task['transition']
    if (type(transition) is not dict or set(transition) != RETURN_TRANSITION_KEYS
            or any(type(value) is not str or re.fullmatch('0|[1-9][0-9]{0,19}',value) is None
                   or int(value) > 2**64-1 for value in transition.values())):
        _fail('RETURN_TRANSITION_INVALID')
    sender = originals[task['identity']['account_profile']]
    recipient = originals['LocalGovA']
    preservation = task['preservation']
    if (type(preservation) is not dict
            or set(preservation) != {'original_count','next_nonce','originals_sha256'}
            or type(preservation['original_count']) is not int):
        _fail('RETURN_TRANSITION_INVALID')
    for side,old in (('sender',sender),('recipient',recipient)):
        growth = 1 if side == 'sender' else 0
        for kind,key in (('nonce','nonce'),('batches','count')):
            before,after = transition[side+'_'+kind+'_before'],transition[side+'_'+kind+'_after']
            if (int(before) != int(old[key]) or int(after) != int(before)+growth
                    or kind == 'batches' and int(after) > 8192):
                _fail('RETURN_TRANSITION_INVALID')
    if (task['expected_sender'] != sender['address'] or task['expected_recipient'] != recipient['address']
            or _pack(preservation) != _pack(dict(original_count=sender['count'],next_nonce=sender['nonce'],
                originals_sha256=sender['hashes']))):
        _fail('RETURN_TRANSITION_INVALID')


def _return_native(plan, task):
    native,tools = plan['native'],TOOLS_ROOT.absolute()/'gg-consensus'
    if (type(native) is not dict or set(native) != RETURN_NATIVE_KEYS or task['native'] != native
            or _path(task['tools_root'],tools) != tools
            or _path(native['receipt_path'],tools) != tools/'build-manifest.json'
            or _path(native['light_receipt_path'],tools) != tools/'light-manifest.json'):
        _fail('NATIVE_INVALID')
    for key in ('receipt','light_receipt'):
        _matches(Path(native[key+'_path']),native[key+'_sha256'],MAX_PLAN_BYTES,require_owner=False)
    receipt = _json(_raw(tools/'build-manifest.json',MAX_PLAN_BYTES,require_owner=False))
    binary = _path(native['binary'],tools)
    if (binary.parent != tools or binary.name != receipt.get('binary')
            or receipt.get('schema') != 'gg.consensus.build.v1'
            or receipt.get('binary_sha256') != native['binary_sha256']):
        _fail('NATIVE_INVALID')
    _matches(binary,native['binary_sha256'],256*1024**2,require_owner=False)
    light = _json(_raw(tools/'light-manifest.json',MAX_PLAN_BYTES,require_owner=False))
    if light.get('schema') != 'gg.consensus.light-build.v1':
        _fail('NATIVE_INVALID')
    for name,prefix,maximum in (('verifier.wasm','wasm',64*1024**2),('wasm_exec.js','runtime',1024**2)):
        data = _raw(tools/name,maximum,require_owner=False)
        if (type(light.get(prefix+'_bytes')) is not int or len(data) != light[prefix+'_bytes']
                or hashlib.sha256(data).hexdigest() != _sha(light[prefix+'_sha256'])):
            _fail('NATIVE_INVALID')
    return native


def _return_public_target(root, report, catalog, task, topology):
    """Check public saved identities/invites; no key/profile or SDK is opened."""
    identity = task['identity']
    _matches(catalog,task['catalog_sha256'])
    connection_catalog = _json(_raw(catalog,4*1024**2))
    if (type(connection_catalog) is not dict or set(connection_catalog) != {'schema','connections'}
            or connection_catalog['schema'] != 'gg.protocol.connections.v2'
            or type(connection_catalog['connections']) is not list or len(connection_catalog['connections']) != 1):
        _fail('CATALOG_INVALID')
    entry = connection_catalog['connections'][0]
    if (type(entry) is not dict or set(entry) != {'id','label','owner_profile','native_profile',
                'base_role','account_profiles','bootstrap','endpoints','limits'}
            or entry['owner_profile'] != identity['owner_profile'] or entry['native_profile'] != identity['base_profile']
            or entry['base_role'] != 'LIGHT' or entry['account_profiles'] != [identity['account_profile']]
            or entry['bootstrap']['pin']['genesis_hash'] != task['genesis_hash']
            or entry['id'] != hashlib.sha256(json.dumps([task['genesis_hash'],identity['owner_profile'],identity['base_profile']],
                sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')).hexdigest()[:24]
            or identity['replica_profile'] != 'Mode_'+entry['id']+'_R'):
        _fail('GENESIS_OR_TARGET_CHANGED')
    template = _json(_raw(report/'DESKTOP-CLI-CONTINUATION-TASK-06-TEMPLATE-2026-11-16.json',MAX_PLAN_BYTES))
    public_cli = _json(_raw(root/'client-session/cli-identity.json',MAX_PLAN_BYTES))
    public_run = _json(_raw(root/'client-session/cli-run/run.json',MAX_PLAN_BYTES))
    card = _json(_raw(root/'client-session/cli-card.json',MAX_PLAN_BYTES))
    settings = _json(_raw(root/'client-session/cli-run/settings.json',MAX_PLAN_BYTES))
    endpoints = entry['endpoints']
    if (type(endpoints) is not list or len(endpoints) > 16
            or any(type(item) is not dict or item.get('body',{}).get('genesis_hash') != task['genesis_hash']
                   for item in endpoints)):
        _fail('RETURN_LOOPBACK_ONLY')
    for endpoint in [settings,*[item['body']['endpoint'] for item in endpoints]]:
        if (type(endpoint) is not dict or set(endpoint) != {'host','port','server_key'}
                or endpoint['host'] != '127.0.0.1' or type(endpoint['port']) is not int
                or not 1 <= endpoint['port'] <= 65535):
            _fail('RETURN_LOOPBACK_ONLY')
        _sha(endpoint['server_key'])
    if (template.get('genesis_hash') != task['genesis_hash'] or template.get('cli_address') != task['expected_sender']
            or template.get('account_profile') != identity['account_profile']
            or public_cli.get('owner') != identity['owner_profile'] or public_cli.get('profile') != identity['base_profile']
            or public_cli.get('account') != identity['account_profile'] or public_cli.get('address') != task['expected_sender']
            or public_cli.get('genesis_hash') != task['genesis_hash'] or public_cli.get('peer_key') != identity['base_node_key']
            or public_cli.get('role') != 'LIGHT' or public_cli.get('voting_authority') is not False
            or public_run.get('owner_profile') != identity['owner_profile'] or public_run.get('native_profile') != identity['base_profile']
            or public_run.get('account_profiles') != [identity['account_profile']] or public_run.get('role') != 'LIGHT'
            or public_run.get('bootstrap_path') != 'bootstrap.json' or public_run.get('settings_path') != 'settings.json'
            or public_run.get('producer') is not False or public_run.get('mining') is not None
            or public_run.get('pools') != [] or public_run.get('relay') is not None
            or public_run.get('account_submissions') != [] or public_run.get('pool_work') is not None
            or card.get('body',{}).get('schema') != 'gg.protocol.client-card.v1'
            or card['body'].get('genesis_hash') != task['genesis_hash']
            or card['body'].get('owner_peer_key') != identity['owner_key']
            or card['body'].get('node_key') != identity['base_node_key'] or card['body'].get('role') != 'LIGHT'):
        _fail('GENESIS_OR_TARGET_CHANGED')
    pin = _json(_raw(root/'public/pin.json',MAX_PLAN_BYTES))
    genesis = pin['genesis']
    if (type(pin) is not dict or set(pin) != {'genesis','genesis_hash'}
            or pin['genesis_hash'] != task['genesis_hash']
            or hashlib.sha256(_pack(genesis)[:-1]).hexdigest() != task['genesis_hash']
            or genesis['protocol']['environment'] != 'TESTNET'
            or entry['bootstrap']['pin'] != pin):
        _fail('GENESIS_OR_TARGET_CHANGED')
    producer = _json(_raw(root/'public/producer-0.json',MAX_PLAN_BYTES))
    validator = _json(_raw(root/'public/validator-0.json',MAX_PLAN_BYTES))
    bootstrap = _json(_raw(root/'public/node-0/bootstrap.json',MAX_PLAN_BYTES))
    native_run = _json(_raw(root/'public/node-0/run.json',MAX_PLAN_BYTES))
    node = topology['nodes'][0]
    account_key = task['expected_recipient'][2:]
    committee = genesis['protocol']['committee']['members']
    body = validator['body']
    matching = [member for member in committee if all(member.get(key) == body.get(key)
        for key in ('account_key','node_key','owner_peer_key','validator_key'))]
    if (type(committee) is not list or len(committee) != 4 or len(matching) != 1
            or any(member.get('power') != '1' for member in committee)
            or type(bootstrap['validator_invites']) is not list or len(bootstrap['validator_invites']) != 4
            or any(invite.get('body',{}).get('host') != '127.0.0.1' for invite in bootstrap['validator_invites'])
            or validator not in bootstrap['validator_invites'] or bootstrap['pin'] != pin
            or body.get('account_key') != account_key
            or producer not in genesis['protocol']['initial_producers']
            or producer['body'].get('reward_account') != account_key
            or producer['body'].get('owner_peer_key') != body.get('owner_peer_key')
            or producer['body'].get('node_key') != body.get('node_key')
            or node.get('owner') != 'LocalOwnerA' or node.get('validator') != 'LocalVoteA'
            or node.get('plan') != 'public/node-0/run.json'
            or native_run.get('owner_profile') != node['owner'] or native_run.get('native_profile') != node['validator']
            or native_run.get('account_profiles') != ['LocalGovA'] or native_run.get('role') != 'VALIDATOR'
            or native_run.get('bootstrap_path') != 'bootstrap.json' or native_run.get('settings_path') != 'settings.json'
            or not any(row.get('address') == account_key for row in genesis['financial_accounts']['allocations'])):
        _fail('GENESIS_OR_TARGET_CHANGED')


def _return_approval_request(value, *, current_gui_pid, initial):
    project,state = PROJECT_ROOT.absolute(),STATE_ROOT.absolute()
    output = state/'implementation-output'
    report = output/FULL_REPORT_DIRECTORY
    path = _path(value,report)
    match = RETURN_PLAN_PATTERN.fullmatch(path.name)
    if (path.parent != report or match is None or not owned_by_current_user(output)
            or not owned_by_current_user(report) or type(initial) is not bool):
        _fail('PATH_INVALID')
    suffix = match[1]
    sibling = lambda marker: path.with_name(path.name.replace('-PLAN-','-'+marker+'-',1))
    activation = report/('PUBLIC-LIGHT-RETURN-PASSIVE-'+suffix+'.json')
    if initial:
        for marker in ('CLAIM','CONFIRM-CONSUMED','EXECUTION','RESULT','WARM','COLD','STARTUP'):
            target = sibling(marker)
            if target.exists() or is_link(target):
                _fail('ALREADY_CONSUMED')
    data = _raw(path,MAX_PLAN_BYTES)
    plan = _json(data)
    if (type(plan) is not dict or set(plan) != TOP_KEYS or plan.get('schema') != RETURN_SCHEMA
            or plan.get('state') != 'PREPARED_NOT_APPROVED' or plan.get('limits') != RETURN_LIMITS
            or any(type(plan['limits'][key]) is not int for key in RETURN_LIMITS)
            or plan.get('scope') != RETURN_SCOPE):
        _fail('SCOPE_INVALID')
    task,sources,bindings = plan['task'],plan['sources'],plan['bindings']
    if (type(task) is not dict or set(task) != RETURN_TASK_KEYS or task.get('schema') != RETURN_TASK_SCHEMA
            or any(type(task.get(key)) is not str or re.fullmatch('0x[0-9a-f]{64}',task[key]) is None
                   for key in ('expected_sender','expected_recipient'))
            or task['expected_sender'] == task['expected_recipient']
            or task.get('genesis_hash') != _sha(task.get('genesis_hash')) or task.get('amount_atomic') != '1'
            or task.get('max_fee_atomic') != '516' or type(task.get('expected_index')) is not int
            or task['expected_index'] != 0 or task['limits'] != RETURN_LIMITS
            or any(type(task['limits'][key]) is not int for key in RETURN_LIMITS)
            or type(sources) is not dict or set(sources) != {'backend/'+name+'.py' for name in RETURN_SOURCE_NAMES}
            or task['source_binding'] != sources or hashlib.sha256(_pack(task)).hexdigest() != _sha(plan['task_sha256'])
            or type(bindings) is not dict or not 1 <= len(bindings) <= 160):
        _fail('TASK_INVALID')
    identity = task['identity']
    if (type(identity) is not dict or set(identity) != FULL_IDENTITY_KEYS
            or any(type(identity[key]) is not str or re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}',identity[key]) is None
                   for key in ('owner_profile','base_profile','replica_profile','account_profile'))
            or len({identity[key] for key in ('owner_profile','base_profile','replica_profile','account_profile')}) != 4):
        _fail('TASK_TARGET_INVALID')
    for key in ('owner_key','node_key','base_node_key'):
        _sha(identity[key])
    if identity['node_key'] == identity['base_node_key']:
        _fail('TASK_TARGET_INVALID')
    if (type(task['paths']) is not dict or set(task['paths']) != set(RETURN_PATH_MARKERS)
            or any(_path(task['paths'][key],report) != sibling(marker)
                   or Path(task['paths'][key]).name != sibling(marker).name
                   for key,marker in RETURN_PATH_MARKERS.items())):
        _fail('TASK_TARGET_INVALID')
    for name,expected in sources.items():
        _matches(_path(project/name,project),expected,require_owner=False)
    if _json(_raw(sibling('TASK'),MAX_PLAN_BYTES)) != task:
        _fail('TASK_CHANGED')
    root = state/'dagoblin-local-testnet'
    catalog = DATA_HOME.absolute()/'goldgoblins/protocol-connections/catalog.json'
    if _path(task['catalog_path'],catalog.parent) != catalog:
        _fail('FROZEN_PATH_INVALID')
    allowed_json = RETURN_REPORT_JSON | {activation.name,sibling('RELAY-BASELINE').name}
    required = {project/name for name in RETURN_PROJECT_INPUTS}
    required.update(report/name for name in RETURN_REPORT_INPUTS | allowed_json)
    required.update(root/name for name in ROOT_INPUTS)
    required.update(root/'client-session'/name for name in CLIENT_INPUTS)
    required.add(catalog)
    topology = _json(_raw(root/'topology.json',MAX_PLAN_BYTES))
    if (topology.get('environment') != 'TESTNET' or topology.get('genesis_hash') != task['genesis_hash']
            or type(topology.get('nodes')) is not list or len(topology['nodes']) != 4
            or [node.get('account') for node in topology['nodes']] != ['LocalGov'+letter for letter in 'ABCD']
            or type(topology.get('files')) is not dict or not 1 <= len(topology['files']) <= 64):
        _fail('GENESIS_OR_TARGET_CHANGED')
    for name,expected in topology['files'].items():
        target = _path(root/name,root)
        if (not target.relative_to(root).as_posix().startswith('public/')
                or PUBLIC_INPUT.fullmatch(target.relative_to(root).as_posix()) is None
                or bindings.get(str(target)) != _sha(expected)):
            _fail('TOPOLOGY_FILES_INVALID')
        required.add(target)
    if not {root/'public'/name for name in ('pin.json','producer-0.json','validator-0.json','node-0/bootstrap.json')} <= required:
        _fail('FROZEN_INPUT_MISSING')
    seen = set()
    for name,expected in bindings.items():
        target = Path(name)
        require_owner = True
        if target.is_relative_to(project):
            target = _path(target,project)
            if target.relative_to(project).as_posix() not in RETURN_PROJECT_INPUTS:
                _fail('FROZEN_PATH_INVALID')
            require_owner = False
        elif target.is_relative_to(report):
            target = _path(target,report)
            if target.parent != report or target.name not in RETURN_REPORT_INPUTS | allowed_json:
                _fail('FROZEN_PATH_INVALID')
        elif target == catalog:
            target = _path(target,catalog.parent)
        else:
            target = _path(target,root)
            if PUBLIC_INPUT.fullmatch(target.relative_to(root).as_posix()) is None:
                _fail('FROZEN_PATH_INVALID')
        if target in seen:
            _fail('FROZEN_PATH_INVALID')
        _matches(target,expected,require_owner=require_owner)
        seen.add(target)
    if seen != required:
        _fail('FROZEN_INPUT_MISSING')
    _full_originals(plan['originals'],{'LocalGov'+letter for letter in 'ABCD'} | {identity['account_profile']})
    _return_transition(task,plan['originals'])
    _return_public_target(root,report,catalog,task,topology)
    passive = _json(_raw(activation,MAX_PLAN_BYTES))
    gui = plan['gui']
    if (type(gui) is not dict or set(gui) != {'workspace'} or _path(gui['workspace'],project) != project
            or passive.get('identity') != identity or passive.get('preservation') != task['preservation']
            or passive.get('gui',{}).get('workspace') != str(project)
            or passive.get('replica',{}).get('expected_role') != 'REPLICA'
            or passive.get('replica',{}).get('zero_voting_power_required') is not True):
        _fail('PASSIVE_TARGET_CHANGED')
    if current_gui_pid is not None:
        import psutil
        if type(current_gui_pid) is not int or current_gui_pid <= 0:
            _fail('DESKTOP_CHANGED')
        try:
            if Path(psutil.Process(current_gui_pid).cwd()).absolute() != project:
                _fail('DESKTOP_CHANGED')
        except psutil.Error:
            _fail('DESKTOP_CHANGED')
    native = _return_native(plan,task)
    _return_forward_lineage(report,passive,task)
    if plan['preparation_authority_fingerprint'] is not None:
        _sha(plan['preparation_authority_fingerprint'])
    captures = plan['preparation_existing_captures']
    if (type(captures) is not list or len(captures) > 4096 or captures != sorted(set(captures))
            or type(plan['historical_basis']) is not str or not 1 <= len(plan['historical_basis']) <= 2048):
        _fail('HISTORY_INVALID')
    for capture in captures:
        _sha(capture)
    _sha(plan['relay_before_sha256'])
    if initial:
        _matches(root/'client-session/relay.json',plan['relay_before_sha256'],MAX_PLAN_BYTES)
    _full_cores(plan['cores'])
    if (type(task['native_a_active_cores']) is not dict
            or _pack(task['native_a_active_cores']) != _pack({key:core
                for key,core in plan['cores']['LocalOwnerA']['cores'].items()
                if core['active_sha256'] is not None})):
        _fail('NATIVE_ACTIVE_CORES_INVALID')
    if (type(plan['phases']) is not dict or set(plan['phases']) != {'baseline','warm','cold'}
            or any(hashlib.sha256(_pack(dict(phase=phase,task=task,bindings=bindings))).hexdigest() != _sha(expected)
                   for phase,expected in plan['phases'].items())):
        _fail('PHASE_INVALID')
    revision = hashlib.sha256(_pack(dict(plan_sha256=hashlib.sha256(data).hexdigest(),
        workspace=str(project),genesis=task['genesis_hash'],native=native))).hexdigest()
    return dict(summary=RETURN_SUMMARY,plan_path=str(path),context=dict(object_id='local.dagoblin.public_light_return_plan',
        sha256=revision,source_path='(prepared-local-testnet-plan)',provenance='EXACT_LOCAL_TESTNET_PLAN'))


def _return_forward_lineage(report, passive, task):
    """Bind the accepted forward run's public records, without replaying it.

    F's source pins describe that historical execution. They are not required
    to equal today's changed proposal module. The approved return runner must
    still authenticate the exact forward original/receipt with the live SDK.
    """
    def prior(marker):
        return report/('GUI-FULL-CLI-PAYMENT-'+marker+'-2026-11-18F.json')
    plan = _json(_raw(prior('PLAN'),MAX_PLAN_BYTES))
    result = _json(_raw(prior('RESULT'),MAX_PLAN_BYTES))
    warm_raw,cold_raw = _raw(prior('WARM'),MAX_PLAN_BYTES),_raw(prior('COLD'),MAX_PLAN_BYTES)
    warm,cold = _json(warm_raw),_json(cold_raw)
    before = plan['task']
    if (plan.get('schema') != FULL_SCHEMA or before.get('schema') != 'gg.gui-full-cli-payment-task.v1'
            or plan.get('sources') != before.get('source_binding')
            or hashlib.sha256(_pack(before)).hexdigest() != _sha(plan['task_sha256'])
            or before.get('genesis_hash') != task['genesis_hash']
            or before.get('expected_sender') != task['expected_recipient']
            or before.get('expected_recipient') != task['expected_sender']
            or before.get('amount_atomic') != '1' or type(before.get('expected_index')) is not int
            or before['expected_index'] != 0 or before.get('max_fee_atomic') != '516'
            or type(plan.get('native')) is not dict or set(plan['native']) != FULL_NATIVE_KEYS
            or before.get('native') != plan['native']
            or any(task['native'][key] != expected for key,expected in plan['native'].items())
            or result.get('schema') != 'gg.private.gui-full-cli-execution.v1'
            or result.get('state') != 'PASS_GUI_FULLCLI_WARM_COLD' or result.get('scratch_cleaned') is not True
            or result.get('job',{}).get('terminal') is not True
            or type(result['job'].get('active_processes')) is not int or result['job']['active_processes'] != 0
            or result.get('controller',{}).get('state') != 'PASS_GUI_FULLCLI_WARM_COLD'
            or result['controller'].get('exact_gui_original_full_warm_cold') is not True):
        _fail('RETURN_FORWARD_LINEAGE_INVALID')
    for phase,value in (('warm',warm),('cold',cold)):
        if (value.get('schema') != 'gg.gui-full-cli-payment-proof.v1' or value.get('phase') != phase
                or value.get('state') != 'SDK_VERIFIED_'+phase.upper()+'_FULL_APPLIED'
                or value.get('task_sha256') != plan['task_sha256']
                or value.get('source_binding') != before['source_binding']):
            _fail('RETURN_FORWARD_LINEAGE_INVALID')
    if (warm.get('original_binding') != cold.get('original_binding')
            or warm.get('receipt') != cold.get('receipt') or warm.get('request_binding') != cold.get('request_binding')):
        _fail('RETURN_FORWARD_LINEAGE_INVALID')
    request,original,receipt = warm['request_binding'],warm['original_binding'],warm['receipt']
    selector = {key:request[key] for key in ('block','index','transaction_id')}
    if (request.get('schema') != 'gg.gui-payment-request.v1' or request.get('phase') != 'warm'
            or request.get('genesis_hash') != task['genesis_hash'] or request.get('sender') != task['expected_recipient']
            or request.get('recipient') != task['expected_sender'] or request.get('amount_atomic') != '1'
            or type(request.get('index')) is not int or request['index'] != 0
            or type(request.get('nonce')) is not str or re.fullmatch('0|[1-9][0-9]{0,19}',request['nonce']) is None
            or int(request['nonce']) > 2**64-1
            or type(request.get('max_fee_atomic')) is not str or re.fullmatch('[1-9][0-9]{0,19}',request['max_fee_atomic']) is None
            or int(request['max_fee_atomic']) > 516
            or original.get('selector') != selector or receipt.get('selector') != selector
            or original.get('transaction_id') != request['transaction_id'] or original.get('nonce') != request['nonce']
            or original.get('signed_max_fee_atomic') != request['max_fee_atomic']
            or receipt.get('outcome') != 'APPLIED' or receipt.get('fee_atomic') != request['max_fee_atomic']):
        _fail('RETURN_FORWARD_LINEAGE_INVALID')
    for expected in (request['block'],request['transaction_id'],original.get('signed_core_sha256'),
            original.get('signed_document_sha256'),original.get('signed_payment_sha256')):
        _sha(expected)
    context = dict(schema='gg.public-light-return.prior-forward.v1',warm_path=str(prior('WARM')),
        warm_sha256=hashlib.sha256(warm_raw).hexdigest(),cold_path=str(prior('COLD')),
        cold_sha256=hashlib.sha256(cold_raw).hexdigest(),request=request,original_binding=original,receipt=receipt)
    if type(passive.get('prior_forward')) is not dict or _pack(passive['prior_forward']) != _pack(context):
        _fail('RETURN_FORWARD_LINEAGE_INVALID')
