"""Verified derived SDK tree and temporary modfile; upstream cache unchanged."""
from pathlib import Path
import hashlib
import json
import os
import tempfile
import base64
import shutil
import zipfile

SOURCE=Path(__file__).resolve().parent

# The whole pinned decision function is the hunk boundary. No proposal,
# validator, transaction admission or application replay code is transformed.
IDLE_PROOF_OLD = """// needProofBlock returns true on the first height (so the genesis app hash is signed right away)
// and where the last block (height-1) caused the app hash to change
func (cs *State) needProofBlock(height int64) bool {
\tif height == cs.state.InitialHeight {
\t\treturn true
\t}

\tlastBlockMeta := cs.blockStore.LoadBlockMeta(height - 1)
\tif lastBlockMeta == nil {
\t\t// See https://github.com/cometbft/cometbft/issues/370
\t\tcs.Logger.Info("short-circuited needProofBlock", "height", height, "InitialHeight", cs.state.InitialHeight)
\t\treturn true
\t}

\treturn !bytes.Equal(cs.state.AppHash, lastBlockMeta.Header.AppHash)
}
"""
IDLE_PROOF_NEW = """// needProofBlock signs genesis, changed transaction state and validator handover.
// Demand-driven mode permits the required proof/activation blocks, then waits;
// an empty proof's application clock must not recursively wake consensus.
func (cs *State) needProofBlock(height int64) bool {
\tif height == cs.state.InitialHeight {
\t\treturn true
\t}

\tlastBlockMeta := cs.blockStore.LoadBlockMeta(height - 1)
\tif lastBlockMeta == nil {
\t\t// See https://github.com/cometbft/cometbft/issues/370
\t\tcs.Logger.Info("short-circuited needProofBlock", "height", height, "InitialHeight", cs.state.InitialHeight)
\t\treturn true
\t}

\tif !cs.config.CreateEmptyBlocks && lastBlockMeta.NumTxs == 0 {
\t\t// FinalizeBlock(H) updates the validator set for H+2. Permit that
\t\t// activation block, then its H+3 proof, without an idle block chain.
\t\tvalidatorsChanged := !bytes.Equal(cs.state.Validators.Hash(), cs.state.LastValidators.Hash())
\t\tif !validatorsChanged && height-1 > cs.state.InitialHeight {
\t\t\tpreviousBlockMeta := cs.blockStore.LoadBlockMeta(height - 2)
\t\t\tif previousBlockMeta == nil {
\t\t\t\treturn true
\t\t\t}
\t\t\tvalidatorsChanged = !bytes.Equal(lastBlockMeta.Header.ValidatorsHash, previousBlockMeta.Header.ValidatorsHash)
\t\t}
\t\tif !validatorsChanged {
\t\t\treturn false
\t\t}
\t}
\treturn !bytes.Equal(cs.state.AppHash, lastBlockMeta.Header.AppHash)
}
"""

RECONNECT_OLD = """func (sw *Switch) reconnectToPeer(addr *NetAddress) {
\tif sw.reconnecting.Has(string(addr.ID)) {
\t\treturn
\t}
\tsw.reconnecting.Set(string(addr.ID), addr)
\tdefer sw.reconnecting.Delete(string(addr.ID))

\tstart := time.Now()"""
RECONNECT_NEW = """func (sw *Switch) reconnectToPeer(addr *NetAddress) {
\tsw.reconnectMtx.Lock()
\tif sw.reconnecting.Has(string(addr.ID)) {
\t\tsw.reconnectMtx.Unlock()
\t\treturn
\t}
\tsw.reconnecting.Set(string(addr.ID), addr)
\tsw.reconnectMtx.Unlock()
\tdefer sw.reconnecting.Delete(string(addr.ID))

\tif interval := sw.config.PersistentPeersMaxDialPeriod; interval > 0 && sw.IsPeerPersistent(addr) {
\t\t// GG disables PEX. Keep one worker per configured peer for this switch
\t\t// lifetime so connections recover even after a long offline period.
\t\ttimer := time.NewTimer(interval)
\t\tdefer timer.Stop()
\t\tfor sw.IsRunning() {
\t\t\tselect {
\t\t\tcase <-sw.Quit():
\t\t\t\treturn
\t\t\tcase <-timer.C:
\t\t\t}
\t\t\tif !sw.IsRunning() {
\t\t\t\treturn
\t\t\t}
\t\t\tif !sw.IsDialingOrExistingAddress(addr) {
\t\t\t\tif err := sw.DialPeerWithAddress(addr); err != nil {
\t\t\t\t\tsw.Logger.Debug("Configured peer dial failed", "addr", addr, "err", err)
\t\t\t\t}
\t\t\t}
\t\t\ttimer.Reset(interval)
\t\t}
\t\treturn
\t}

\t// A successful handshake can be followed immediately by remote rejection.
\t// Bound this success/disconnect cycle too, not only failed dial attempts.
\tselect {
\tcase <-time.After(reconnectInterval):
\tcase <-sw.Quit():
\t\treturn
\t}

\tstart := time.Now()"""
CONFIGURED_DIAL_OLD = """\t\t\tsw.randomSleep(0)

\t\t\terr := sw.DialPeerWithAddress(addr)
"""
CONFIGURED_DIAL_NEW = """\t\t\tsw.randomSleep(0)

\t\t\tif sw.config.PersistentPeersMaxDialPeriod > 0 && sw.IsPeerPersistent(addr) {
\t\t\t\tsw.reconnectToPeer(addr)
\t\t\t\treturn
\t\t\t}
\t\t\terr := sw.DialPeerWithAddress(addr)
"""

CONSENSUS_START_OLD = """\twaitSync atomic.Bool
\teventBus *types.EventBus

\trsMtx         cmtsync.RWMutex
\trs            cstypes.RoundState // copy of consensus state
\tinitialHeight atomic.Int64

\tconsensusParams atomic.Pointer[types.ConsensusParams] // copy of latest blocks consensus params

\tMetrics *Metrics
}

type ReactorOption func(*Reactor)
"""
CONSENSUS_START_NEW = CONSENSUS_START_OLD.replace(
    "\teventBus *types.EventBus\n",
    """\teventBus *types.EventBus

\tggStartupHeld atomic.Bool
\tggStartDirect bool
""",
).replace(
    "type ReactorOption func(*Reactor)\n",
    """// GGHoldConsensusStartup is called before starting the switch for an owned
// validator whose controller has not authorized its signer yet.
func (conR *Reactor) GGHoldConsensusStartup() error {
\tif conR.IsRunning() || conR.GGConsensusStartupHeld() {
\t\treturn fmt.Errorf("cannot hold consensus startup")
\t}
\tconR.ggStartDirect = !conR.WaitSync()
\tconR.waitSync.Store(true)
\tconR.ggStartupHeld.Store(true)
\treturn nil
}

// GGConsensusStartupHeld lets the block sync reactor continue syncing while
// the owner's prepared acknowledgement is still pending.
func (conR *Reactor) GGConsensusStartupHeld() bool {
\treturn conR.ggStartupHeld.Load()
}

// GGReleaseConsensusStartup follows the exact owner acknowledgement and signer
// activation. Block sync still owns its normal handoff, including WAL policy.
func (conR *Reactor) GGReleaseConsensusStartup() error {
\tif !conR.IsRunning() || !conR.ggStartupHeld.CompareAndSwap(true, false) {
\t\treturn fmt.Errorf("consensus startup is not held")
\t}
\tif !conR.ggStartDirect {
\t\treturn nil
\t}
\tconR.waitSync.Store(false)
\tif err := conR.conS.Start(); err != nil {
\t\tconR.waitSync.Store(true)
\t\treturn err
\t}
\treturn nil
}

type ReactorOption func(*Reactor)
""",
)
BLOCKSYNC_START_OLD = """\t\t\tr.Logger.Info("Time to switch to consensus mode!", "height", height)
\t\t\tif err := r.pool.Stop(); err != nil {
\t\t\t\tr.Logger.Error("Error stopping pool", "err", err)
\t\t\t}

\t\t\tmemR, exists := r.Switch.Reactor("MEMPOOL")
\t\t\tif exists {
\t\t\t\tif memR, ok := memR.(mempoolReactor); ok {
\t\t\t\t\tmemR.EnableInOutTxs()
\t\t\t\t}
\t\t\t}

\t\t\tconR, exists := r.Switch.Reactor("CONSENSUS")
\t\t\tif exists {
\t\t\t\tif conR, ok := conR.(consensusReactor); ok {
\t\t\t\t\tconR.SwitchToConsensus(state, blocksSynced > 0 || stateSynced)
\t\t\t\t}
\t\t\t}
"""
BLOCKSYNC_START_NEW = """\t\t\t// Keep obtaining verified blocks until the owner authorizes consensus.
\t\t\tconR, consensusExists := r.Switch.Reactor("CONSENSUS")
\t\t\tif gate, ok := conR.(interface{ GGConsensusStartupHeld() bool }); ok && gate.GGConsensusStartupHeld() {
\t\t\t\tcontinue FOR_LOOP
\t\t\t}

""" + BLOCKSYNC_START_OLD.replace(
    '\t\t\tconR, exists := r.Switch.Reactor("CONSENSUS")\n\t\t\tif exists {',
    '\t\t\tif consensusExists {',
)


def _fs(path):
    # The SDK includes long documentation/test paths. Windows checks must use
    # the extended path form too; Go itself already supports those paths.
    path=Path(path)
    return Path('\\\\?\\'+str(path)) if os.name=='nt' and not str(path).startswith('\\\\?\\') else path

# Scope lock for the reviewed TESTNET block-part transport change.
COMPACT_RECORDS = (
    '7057e24ce810622d3b8edae0702848b105555caa1435dffecdcc697d22d03020',
    '1e0928880d6c8c241b0048ab5d04e9f334e3d460238d274bdd382134121ff294',
    '1cea7bde72d32d97508324a07ac45334684c26b637664b9a0a57cd6b3985567e',
    '87155622250b382dcffd842a1b41f9667b0482c30e43f43bd6baf2b59e23c0a6',
)
COMPACT_ADDED_PATH = 'p2p/gg_compact_proposal.go'

def compact_record_digest(record):
    body = [record[name] for name in ('id','file','original_sha256','patched_sha256','old','new','count')]
    return hashlib.sha256(json.dumps(body,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()

def patch_records():
    value=json.loads((SOURCE/'sdk_patches.json').read_text(encoding='utf-8'))
    if value.get('schema')!='gg.consensus.sdk-patches.v1' or not isinstance(value.get('patches'),list):
        raise RuntimeError('GG_SDK_PATCH_RECIPE')
    validate_scope(value['patches'])
    return value['patches']

def transform(raw,record):
    if hashlib.sha256(raw).hexdigest()!=record['original_sha256']:
        raise RuntimeError('GG_SDK_PATCH_SOURCE_MISMATCH')
    old,new=record['old'].encode('utf-8'),record['new'].encode('utf-8')
    if record['count']==0:
        if record['file']!=COMPACT_ADDED_PATH or old or raw:
            raise RuntimeError('GG_SDK_PATCH_ADDITION_SCOPE')
        result=new
    else:
        if not old or raw.count(old)!=record['count']:raise RuntimeError('GG_SDK_PATCH_MATCH_COUNT')
        result=raw.replace(old,new)
    if hashlib.sha256(result).hexdigest()!=record['patched_sha256']:
        raise RuntimeError('GG_SDK_PATCH_RESULT_MISMATCH')
    return result

def validate_scope(records):
    # Exact ordered lifecycle and proof-scheduling hunks; no caller-selected
    # SDK transformation or application/consensus validation changes.
    allowed=[
        ('mempool/reactor.go', 'ntx.String()', 'ntx.Hash()', 2),
        ('p2p/conn/connection.go', '\t\t// clear the slice without re-allocating.\n\t\t// http://stackoverflow.com/questions/16971741/how-do-you-clear-a-slice-in-go\n\t\t//   suggests this could be a memory leak, but we might as well keep the memory for the channel until it closes,\n\t\t//\tat which point the recving slice stops being used and should be garbage collected\n\t\tch.recving = ch.recving[:0] // make([]byte, 0, ch.desc.RecvBufferCapacity)\n', '\t\t// Keep small receive buffers, but release completed large messages.\n\t\t// Otherwise every peer/channel pins its largest historical message.\n\t\tif cap(ch.recving) > 256*1024 {\n\t\t\tch.recving = make([]byte, 0, ch.desc.RecvBufferCapacity)\n\t\t} else {\n\t\t\tch.recving = ch.recving[:0]\n\t\t}\n', 1),
        ('mempool/reactor.go', '\t\tcase <-memR.waitSyncCh:\n\t\t\t// EnableInOutTxs() has set WaitSync() to false.\n\t\tcase <-memR.Quit():', '\t\tcase <-memR.waitSyncCh:\n\t\t\t// EnableInOutTxs() has set WaitSync() to false.\n\t\tcase <-peer.Quit():\n\t\t\t// A disconnected peer must not retain its buffers until sync finishes.\n\t\t\treturn\n\t\tcase <-memR.Quit():', 1),
        ('mempool/reactor.go', '\tfor {\n\t\tif ps, ok := peer.Get(types.PeerStateKey).(PeerState); ok {\n\t\t\tpeerState = ps\n\t\t\tbreak\n\t\t}\n\t\t// Peer does not have a state yet.\n\t\ttime.Sleep(PeerCatchupSleepIntervalMS * time.Millisecond)\n\t}', '\tfor {\n\t\tif !peer.IsRunning() || !memR.IsRunning() {\n\t\t\treturn\n\t\t}\n\t\tif ps, ok := peer.Get(types.PeerStateKey).(PeerState); ok {\n\t\t\tpeerState = ps\n\t\t\tbreak\n\t\t}\n\t\t// A peer can disconnect before consensus installs its state.\n\t\tselect {\n\t\tcase <-time.After(PeerCatchupSleepIntervalMS * time.Millisecond):\n\t\tcase <-peer.Quit():\n\t\t\treturn\n\t\tcase <-memR.Quit():\n\t\t\treturn\n\t\t}\n\t}', 1),
        ('p2p/switch.go', '\treconnecting  *cmap.CMap\n', '\treconnecting  *cmap.CMap\n\treconnectMtx  sync.Mutex // atomic registration of one reconnect job per peer ID\n', 1),
        ('p2p/switch.go', RECONNECT_OLD, RECONNECT_NEW, 1),
        ('p2p/switch.go', CONFIGURED_DIAL_OLD, CONFIGURED_DIAL_NEW, 1),
        ('consensus/state.go', IDLE_PROOF_OLD, IDLE_PROOF_NEW, 1),
        ('consensus/reactor.go', CONSENSUS_START_OLD, CONSENSUS_START_NEW, 1),
        ('blocksync/reactor.go', BLOCKSYNC_START_OLD, BLOCKSYNC_START_NEW, 1),
    ]
    required={'id','module','version','upstream_h1','patched_h1','file','original_sha256','patched_sha256','old','new','count'}
    try:
        if (not isinstance(records,list) or len(records)!=len(allowed)+len(COMPACT_RECORDS)
                or len({item['id'] for item in records})!=len(records)
                or [(item['file'],item['old'],item['new'],item['count']) for item in records[:len(allowed)]]!=allowed
                or tuple(compact_record_digest(item) for item in records[len(allowed):])!=COMPACT_RECORDS):
            raise RuntimeError('GG_SDK_PATCH_SCOPE')
        first=records[0]
        for item in records:
            if (set(item)!=required or item['module']!='github.com/cometbft/cometbft' or item['version']!='v0.40.0'
                    or item['upstream_h1']!=first['upstream_h1'] or item['patched_h1']!=first['patched_h1']):
                raise RuntimeError('GG_SDK_PATCH_SCOPE')
    except (KeyError,TypeError,IndexError):
        raise RuntimeError('GG_SDK_PATCH_SCOPE') from None


def overlay_flags(target,environment):
    target=Path(target).resolve();modules=Path(environment['GOMODCACHE']).resolve()
    records=patch_records();mod=(SOURCE/'go.mod').read_bytes();sums=(SOURCE/'go.sum').read_bytes()
    identity=hashlib.sha256(json.dumps(records,sort_keys=True).encode()+mod+sums+Path(__file__).read_bytes()).hexdigest()
    directory=target/'source-overlays'/identity
    if not directory.resolve().is_relative_to(target):raise RuntimeError('GG_SDK_PATCH_CACHE_PATH')
    validate_scope(records)
    directory.parent.mkdir(parents=True,exist_ok=True)
    record=records[0]
    prefix=record['module']+'@'+record['version']+'/'
    expected=next((line.split()[2] for line in sums.decode().splitlines() if line.startswith(record['module']+' '+record['version']+' ')),None)
    if expected!=record['upstream_h1']:raise RuntimeError('GG_SDK_PATCH_MODULE_SUM')
    archive=modules/'cache/download'/record['module']/'@v'/(record['version']+'.zip')
    sdk=directory/'cometbft'
    patched_mod=mod+b'\nreplace github.com/cometbft/cometbft => '+json.dumps(sdk.as_posix()).encode()+b'\n'
    # Go forbids overlays inside GOMODCACHE. Verify the original Go module ZIP,
    # derive a separate exact tree, then select it ONLY in this build's modfile.
    # Neither the application's go.mod/go.sum nor upstream cache is changed.
    staging=None
    if not directory.exists():staging=Path(tempfile.mkdtemp(prefix='sdk-',dir=directory.parent))
    names=set();upstream=hashlib.sha256();patched=hashlib.sha256()
    try:
        with zipfile.ZipFile(archive) as package:
            archive_names=set(package.namelist())
            added_names={prefix+item['file'] for item in records if item['count']==0}
            if archive_names&added_names:raise RuntimeError('GG_SDK_PATCH_ADDITION_SCOPE')
            for name in sorted(archive_names|added_names):
                if not name.startswith(prefix) or '\n' in name:raise RuntimeError('GG_SDK_PATCH_ZIP_PATH')
                relative=name[len(prefix):];parts=Path(relative).parts
                if not relative or Path(relative).is_absolute() or '..' in parts:raise RuntimeError('GG_SDK_PATCH_ZIP_PATH')
                raw=package.read(name) if name in archive_names else b''
                if name in archive_names:
                    upstream.update((hashlib.sha256(raw).hexdigest()+'  '+name+'\n').encode())
                for item in records:
                    if relative==item['file']:raw=transform(raw,item)
                patched.update((hashlib.sha256(raw).hexdigest()+'  '+name+'\n').encode());names.add(relative)
                if staging is not None:
                    path=_fs(staging/'cometbft'/relative);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
                else:
                    path=_fs(sdk/relative)
                    if path.is_symlink() or not path.is_file() or path.read_bytes()!=raw:raise RuntimeError('GG_SDK_PATCH_CACHE_CHANGED')
        if 'h1:'+base64.b64encode(upstream.digest()).decode()!=record['upstream_h1']:raise RuntimeError('GG_SDK_PATCH_MODULE_SUM')
        if 'h1:'+base64.b64encode(patched.digest()).decode()!=record['patched_h1']:raise RuntimeError('GG_SDK_PATCH_RESULT_MISMATCH')
        if staging is not None:
            (staging/'build.mod').write_bytes(patched_mod);(staging/'build.sum').write_bytes(sums)
            try:os.rename(_fs(staging),_fs(directory));staging=None
            except OSError:
                if not directory.is_dir():raise
                # Another verified builder completed the same immutable cache.
                return overlay_flags(target,environment)
        else:
            actual=set()
            for path in _fs(sdk).rglob('*'):
                if path.is_symlink():raise RuntimeError('GG_SDK_PATCH_CACHE_PATH')
                if path.is_file():actual.add(path.relative_to(_fs(sdk)).as_posix())
            if actual!=names or (directory/'build.mod').read_bytes()!=patched_mod or (directory/'build.sum').read_bytes()!=sums:
                raise RuntimeError('GG_SDK_PATCH_CACHE_CHANGED')
    finally:
        if staging is not None:
            if staging.resolve().parent!=directory.parent.resolve():raise RuntimeError('GG_SDK_PATCH_CACHE_PATH')
            shutil.rmtree(_fs(staging))
    return ['-modfile',str(directory/'build.mod')]
