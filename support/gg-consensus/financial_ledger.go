//go:build !js

package main

import (
	"bytes"
	"context"
	"encoding/hex"
	"errors"
	"math/big"
	"math/bits"
	"sort"
	"strconv"
	"sync/atomic"
	"time"

	abci "github.com/cometbft/cometbft/abci/types"
)

// This explicit genesis mode orders ALL money through financial DAG blocks.
// Legacy transfer and nonfinancial DAG modes are selected by their old genesis.
type financialNativeApplication struct {
	app                   *Ledger
	current, staged       *financialDagExecution
	store                 *financialStore
	stagedRaw             []byte
	stagedTime            int64
	candidate             financialTransitionCache
	paymentAuthentication financialPaymentAuthenticationCache
	liveCheckpointEnabled bool
	recentCheckpointCut   financialLiveCheckpointCut
	lastPrepare           atomic.Pointer[financialProposalTiming]
	lastProcess           atomic.Pointer[financialProposalTiming]
	lastEmptyPrepare      atomic.Pointer[financialProposalTiming]
	lastEmptyProcess      atomic.Pointer[financialProposalTiming]
	volumeBase            financialVolumePoint
	volumeTip             *financialVolumePoint // only mutated under the application lock
	volumeRecent          [HistoryLimit]atomic.Pointer[financialVolumePoint]
}

type financialVolumePoint struct {
	blocks, applied uint64
	last, receipts  string
	amount          financialAtomicVolume
}

func financialVolumeAt(execution *financialDagExecution, state State) financialVolumePoint {
	return financialVolumePoint{blocks: execution.blocks, applied: execution.applied,
		last: execution.volumeLast, receipts: state.FinancialDAG.ReceiptsRoot, amount: execution.volume}
}

func newFinancialNativeApplication(ctx context.Context, app *Ledger, execution *financialDagExecution, store *financialStore) *financialNativeApplication {
	backend := &financialNativeApplication{app: app, current: execution, store: store}
	if execution.source.hasProtocol() && app.state.FinancialDAG != nil {
		backend.volumeBase = financialVolumeAt(execution, app.state)
		if backend.volumeBase.blocks != 0 && backend.volumeBase.last == "" {
			// A restored checkpoint may predate the local accumulator. Its
			// verified order index still identifies the last covered block.
			if read, release, err := store.protocolQueryRead(ctx); err == nil {
				last, err := read(financialBlockOrderKey(backend.volumeBase.blocks))
				release()
				if err == nil && pubPattern.Match(last) {
					backend.volumeBase.last = string(last)
				}
			}
		}
		backend.volumeTip = &backend.volumeBase
	}
	return backend
}

// Local ABCI work from this process. Heights identify the proposal, not the
// preceding application state authenticated by its eventual signed header.
type financialProposalWork struct {
	Height         int64                       `json:"height"`
	InputCount     int                         `json:"input_count"`
	ProposalBytes  int                         `json:"proposal_bytes"`
	ExecutionNS    int64                       `json:"execution_ns"`
	DurableStageNS int64                       `json:"durable_stage_ns"`
	TotalNS        int64                       `json:"total_ns"`
	Outcome        string                      `json:"outcome"`
	Admission      *financialProposalAdmission `json:"admission,omitempty"`
}

type financialProposalTiming struct {
	financialProposalWork
	StartedUnixNS int64 `json:"started_unix_ns,string"`
	LockWaitNS    int64 `json:"lock_wait_ns"`
}

// A candidate is the application state immediately before a durable SDK
// commit. Its execution and historical window are immutable borrowed values.
// An owned publisher must still verify the signed successor SDK header.
type financialLiveCheckpointCut struct {
	state       State
	window      []State
	execution   *financialDagExecution
	journal     string
	timeNs      int64
	nextSegment uint64
	archives    financialHistoryDescriptorCommitment
}

// Only a negotiated, bound native owner enables this optional capture.
func (backend *financialNativeApplication) enableOwnedLiveCheckpoint() {
	backend.app.mu.Lock()
	defer backend.app.mu.Unlock()
	backend.liveCheckpointEnabled = backend.current.source.hasProtocol()
}

func (backend *financialNativeApplication) liveCheckpointCut() *financialLiveCheckpointCut {
	backend.app.mu.RLock()
	defer backend.app.mu.RUnlock()
	cut := backend.recentCheckpointCut
	if cut.nextSegment == 0 || backend.store.health() != nil {
		return nil
	}
	return &cut
}

func newFinancialLedger(genesis Genesis, anchor, root string, create bool) (*Ledger, error) {
	return newFinancialLedgerContext(context.Background(), genesis, anchor, root, create)
}
func newFinancialLedgerContext(ctx context.Context, genesis Genesis, anchor, root string, create bool) (*Ledger, error) {
	store, history, execution, err := openFinancialStore(ctx, genesis, anchor, root, create)
	if err != nil {
		return nil, err
	}
	app := &Ledger{genesis: execution.genesis, anchor: anchor, history: history, state: copyState(history[len(history)-1])}
	app.financial = newFinancialNativeApplication(ctx, app, execution, store)
	return app, nil
}

func (backend *financialNativeApplication) Close() error {
	backend.candidate.clear()
	backend.recentCheckpointCut = financialLiveCheckpointCut{}
	return backend.store.close()
}

func (backend *financialNativeApplication) Receipt(ctx context.Context, state State, selector financialReceiptSelector) (financialCertifiedReceipt, error) {
	return backend.store.receipt(ctx, state, backend.app.genesis, selector)
}
func (backend *financialNativeApplication) Account(ctx context.Context, state State, address string) (financialCertifiedAccount, error) {
	return backend.store.accountProof(ctx, state, backend.app.genesis, address)
}

func (backend *financialNativeApplication) Registry(ctx context.Context, state State, selector protocolRegistrySelector) (financialCertifiedRegistry, error) {
	return backend.store.registryProof(ctx, state, backend.app.genesis, selector)
}

func (backend *financialNativeApplication) Block(ctx context.Context, state State, block string) (financialCertifiedBlock, error) {
	return backend.store.blockProof(ctx, state, backend.app.genesis, block)
}

func (backend *financialNativeApplication) RecentBlocks(ctx context.Context, state State, selector financialRecentSelector) (financialRecentBlocks, error) {
	return backend.store.recentBlocks(ctx, state, backend.app.genesis, selector)
}

func (backend *financialNativeApplication) PaymentVolume(ctx context.Context, state State, selector financialVolumeSelector) (financialVolumePage, error) {
	if selector.Live {
		return backend.livePaymentVolume(state, selector)
	}
	ctx, cancel := context.WithTimeout(ctx, 2300*time.Millisecond)
	defer cancel()
	return backend.store.paymentVolume(ctx, state, backend.app.genesis, selector, 700*time.Millisecond)
}

// Read only counters published after a successful durable commit. The selected
// state comes from the same SDK history as the caller's verified certificate.
func (backend *financialNativeApplication) livePaymentVolume(state State, selector financialVolumeSelector) (financialVolumePage, error) {
	base := backend.volumeBase
	dag := state.FinancialDAG
	if !publicFinancialProtocol(backend.app.genesis) || dag == nil || dag.Blocks < base.blocks ||
		(base.blocks != 0 && base.last == "") ||
		selector.Limit != 0 || selector.Start == 0 ||
		(selector.Start == 1 && selector.Previous != "") ||
		(selector.Start > 1 && !pubPattern.MatchString(selector.Previous)) {
		return financialVolumePage{}, errFinancialHistoryQuery
	}
	tip := &base
	if dag.Blocks != base.blocks {
		tip = backend.volumeRecent[state.Height%HistoryLimit].Load()
	}
	if tip == nil || tip.blocks != dag.Blocks || tip.applied != dag.Applied || tip.receipts != dag.ReceiptsRoot {
		return financialVolumePage{}, errFinancialHistoryQuerySource
	}
	if previous := selector.Start - 1; previous > base.blocks && previous <= tip.blocks {
		for offset := int64(0); offset < HistoryLimit && offset < state.Height; offset++ {
			point := backend.volumeRecent[(state.Height-offset)%HistoryLimit].Load()
			if point != nil && point.blocks == previous && point.last == selector.Previous {
				base = *point
				break
			}
		}
	}
	low, borrow := bits.Sub64(tip.amount.low, base.amount.low, 0)
	high, _ := bits.Sub64(tip.amount.high, base.amount.high, borrow)
	amount := new(big.Int).SetUint64(high)
	amount.Lsh(amount, 64).Add(amount, new(big.Int).SetUint64(low))
	return financialVolumePage{Schema: "gg.financial.payment-volume.live.v1",
		Height: state.Height, StateRoot: state.StateRoot, Start: base.blocks + 1, End: tip.blocks,
		LastBlock: tip.last, Applied: tip.applied - base.applied, Atomic: amount.String(),
		BaseApplied: strconv.FormatUint(base.applied, 10), BaseBlock: base.last,
		Origin: base.blocks == backend.volumeBase.blocks}, nil
}

func (backend *financialNativeApplication) FindReceipt(ctx context.Context, state State, transaction string, start uint64) (string, int, uint64, error) {
	// Leave time for the local RPC client to receive a continuation cursor.
	ctx, cancel := context.WithTimeout(ctx, 2300*time.Millisecond)
	defer cancel()
	return backend.store.findFinancialHistoryBlock(ctx, state, backend.app.genesis, transaction, start)
}

func (backend *financialNativeApplication) Reward(ctx context.Context, state State, selector protocolRewardSelector) (financialCertifiedReward, error) {
	return backend.store.rewardProof(ctx, state, backend.app.genesis, selector)
}

func (backend *financialNativeApplication) CommitteeState(ctx context.Context, epoch uint64) (State, error) {
	return backend.store.committeeState(ctx, backend.app.genesis, epoch)
}

func (backend *financialNativeApplication) OriginalCore(ctx context.Context, selector financialOriginalCoreSelector) (financialOriginalCoreChunk, error) {
	return backend.store.originalCoreChunk(ctx, backend.app.genesis, selector)
}

func (backend *financialNativeApplication) ProducerContext(ctx context.Context, state State, producer int) (financialProducerContext, error) {
	backend.app.mu.RLock()
	defer backend.app.mu.RUnlock()
	if backend.store.health() != nil {
		return financialProducerContext{}, errFinancialStore
	}
	return makeFinancialProducerContext(ctx, state, backend.app.genesis, producer, backend.store.producerViews)
}

// A zero height requests the current cut. Bind its bytes and response height
// under one lock; a prior Query snapshot may already have been superseded.
// Explicit historical heights remain pinned and cannot authorize a new cut.
func (backend *financialNativeApplication) CutTransaction(ctx context.Context, height int64) ([]byte, int64, error) {
	backend.app.mu.RLock()
	defer backend.app.mu.RUnlock()
	currentHeight := backend.app.state.Height
	if ctx.Err() != nil {
		return nil, currentHeight, ctx.Err()
	}
	if height != 0 && height != currentHeight || backend.store.health() != nil {
		return nil, currentHeight, errFinancialStore
	}
	raw, err := backend.current.prepareCut()
	return raw, currentHeight, err
}

func financialTransition(ctx context.Context, execution *financialDagExecution, raw []byte, when int64, predecessor ...State) (*financialDagExecution, error) {
	if isDagBatch(raw) {
		return execution.applyBatch(ctx, raw, when, predecessor...)
	}
	if bytes.HasPrefix(raw, []byte("{\"before\":")) {
		cutTime := when
		if when == 0 {
			cutTime = execution.timeNs
		}
		next, err := execution.applyCut(ctx, raw, cutTime)
		if err == nil && when == 0 {
			next.provisional = true
		}
		return next, err
	}
	return nil, errors.New("GG_FINANCIAL_DAG_ONLY")
}

func (backend *financialNativeApplication) executeProposal(ctx context.Context, execution *financialDagExecution, raw []byte, when int64, checkedPayments *[]financialPaymentAuthenticationEntry) (*financialDagExecution, error) {
	if !execution.source.hasProtocol() || !isDagBatch(raw) {
		return financialTransition(ctx, execution, raw, when)
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	batch, err := decodeFinancialDagBatch(raw)
	if err != nil {
		return nil, err
	}
	// CheckTx can authenticate these exact signed payments ahead of consensus.
	// Execute the proposed batch as received, with all current state checks.
	return execution.applyDecodedBatch(ctx, batch, len(raw), when, financialBatchAdmission{
		payments: &backend.paymentAuthentication, checkedPayments: checkedPayments,
	})
}

func (backend *financialNativeApplication) CheckTx(ctx context.Context, request *abci.RequestCheckTx) (*abci.ResponseCheckTx, error) {
	backend.app.mu.RLock()
	defer backend.app.mu.RUnlock()
	if err := backend.store.health(); err != nil {
		backend.candidate.clear()
		return nil, err
	}
	raw := request.Tx
	var err error
	var payments []financialPaymentAuthenticationEntry
	if backend.current.source.hasProtocol() && isDagBatch(raw) {
		batch, wireBytes, rebaseErr := rebaseFinancialProtocolPackageSize(backend.current, raw)
		if rebaseErr != nil {
			backend.candidate.clear()
			return &abci.ResponseCheckTx{Code: 1, Log: rebaseErr.Error(), Codespace: "gg"}, nil
		}
		admission := financialBatchAdmission{payments: &backend.paymentAuthentication, checkedPayments: &payments}
		_, err = backend.current.applyDecodedBatch(ctx, batch, wireBytes, 0, admission, backend.app.state)
	} else {
		_, err = financialTransition(ctx, backend.current, raw, 0, backend.app.state)
	}
	if ctx.Err() != nil {
		backend.candidate.clear()
		return nil, ctx.Err()
	}
	if err != nil {
		backend.candidate.clear()
		return &abci.ResponseCheckTx{Code: 1, Log: err.Error(), Codespace: "gg"}, nil
	}
	if len(payments) > 0 {
		if err := backend.paymentAuthentication.remember(ctx, payments); err != nil {
			backend.candidate.clear()
			return nil, err
		}
	}
	return &abci.ResponseCheckTx{GasWanted: 1}, nil
}

func (backend *financialNativeApplication) PrepareProposal(ctx context.Context, request *abci.RequestPrepareProposal) (response *abci.ResponsePrepareProposal, err error) {
	started := time.Now()
	work := financialProposalTiming{StartedUnixNS: started.UnixNano(), financialProposalWork: financialProposalWork{
		Height: request.Height, InputCount: len(request.Txs), Outcome: "ERROR", Admission: &financialProposalAdmission{}}}
	defer func() {
		if err == nil && response != nil && work.Outcome == "ERROR" {
			work.Outcome = "EMPTY"
			if len(response.Txs) != 0 {
				work.Outcome = "PREPARED"
			}
		}
		work.TotalNS = time.Since(started).Nanoseconds()
		if work.InputCount == 0 {
			backend.lastEmptyPrepare.Store(&work)
			return
		}
		backend.lastPrepare.Store(&work)
	}()
	lockStarted := time.Now()
	backend.app.mu.RLock()
	work.LockWaitNS = time.Since(lockStarted).Nanoseconds()
	defer backend.app.mu.RUnlock()
	succeeded := false
	defer func() {
		if !succeeded {
			backend.candidate.clear()
		}
	}()
	if err := backend.store.health(); err != nil {
		return nil, err
	}
	accepted := [][]byte{}
	if request.Time.UnixNano() < backend.store.timeNs || request.Time.UnixNano() > int64(dagSegmentCounterMax)-5000000000 {
		return &abci.ResponsePrepareProposal{Txs: accepted}, nil
	}
	executionStart := time.Now()
	base, err := advanceFinancialExecution(ctx, backend.current, backend.app.state, request.Time.UnixNano())
	if err != nil {
		work.ExecutionNS = time.Since(executionStart).Nanoseconds()
		return nil, err
	}
	raw, next, err := selectFinancialProposalCandidate(ctx, base, request.Txs, request.Time.UnixNano(), request.MaxTxBytes, &backend.paymentAuthentication, work.Admission)
	work.ExecutionNS = time.Since(executionStart).Nanoseconds()
	if err != nil {
		return nil, err
	}
	if len(raw) > 0 {
		work.ProposalBytes = len(raw)
		stageStart := time.Now()
		err := backend.store.stage(ctx, raw)
		work.DurableStageNS = time.Since(stageStart).Nanoseconds()
		if err != nil {
			if errors.Is(err, errDagCandidateCredit) {
				work.Outcome = "STAGING_LIMIT"
				return &abci.ResponsePrepareProposal{Txs: accepted}, nil
			}
			return nil, err
		}
		if key, ok := financialCandidateIdentity(backend.current, backend.app.state, raw, request.Time.UnixNano()); ok {
			backend.candidate.retain(ctx, key, raw, next)
		} else {
			backend.candidate.clear()
		}
		accepted = append(accepted, raw)
	} else {
		backend.candidate.clear()
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	succeeded = true
	return &abci.ResponsePrepareProposal{Txs: accepted}, nil
}

func (backend *financialNativeApplication) ProcessProposal(ctx context.Context, request *abci.RequestProcessProposal) (response *abci.ResponseProcessProposal, err error) {
	started := time.Now()
	work := financialProposalTiming{StartedUnixNS: started.UnixNano(), financialProposalWork: financialProposalWork{
		Height: request.Height, InputCount: len(request.Txs), Outcome: "ERROR"}}
	if len(request.Txs) == 1 {
		work.ProposalBytes = len(request.Txs[0])
	}
	defer func() {
		if err == nil && response != nil {
			work.Outcome = response.Status.String()
		}
		work.TotalNS = time.Since(started).Nanoseconds()
		if work.InputCount == 0 {
			backend.lastEmptyProcess.Store(&work)
			return
		}
		backend.lastProcess.Store(&work)
	}()
	lockStarted := time.Now()
	backend.app.mu.RLock()
	work.LockWaitNS = time.Since(lockStarted).Nanoseconds()
	defer backend.app.mu.RUnlock()
	succeeded := false
	defer func() {
		if !succeeded {
			backend.candidate.clear()
		}
	}()
	if err := backend.store.health(); err != nil {
		return nil, err
	}
	reject := &abci.ResponseProcessProposal{Status: abci.ResponseProcessProposal_REJECT}
	if len(request.Txs) > 1 || request.Time.UnixNano() < backend.store.timeNs || request.Time.UnixNano() > int64(dagSegmentCounterMax)-5000000000 {
		return reject, nil
	}
	executionStart := time.Now()
	base, err := advanceFinancialExecution(ctx, backend.current, backend.app.state, request.Time.UnixNano())
	if err != nil {
		work.ExecutionNS = time.Since(executionStart).Nanoseconds()
		return reject, nil
	}
	var checkedPayments []financialPaymentAuthenticationEntry
	if len(request.Txs) == 1 {
		// No caller-owned byte slice may remain behind an accepted cache key.
		raw := append([]byte(nil), request.Txs[0]...)
		key, eligible := financialCandidateIdentity(backend.current, backend.app.state, raw, request.Time.UnixNano())
		hit := eligible && backend.candidate.matches(key, raw)
		var next *financialDagExecution
		if !hit {
			var err error
			next, err = backend.executeProposal(ctx, base, raw, request.Time.UnixNano(), &checkedPayments)
			if err != nil {
				work.ExecutionNS = time.Since(executionStart).Nanoseconds()
				if ctx.Err() != nil {
					return nil, ctx.Err()
				}
				return reject, nil
			}
		}
		work.ExecutionNS = time.Since(executionStart).Nanoseconds()
		stageStart := time.Now()
		err := backend.store.stage(ctx, raw)
		work.DurableStageNS = time.Since(stageStart).Nanoseconds()
		if err != nil {
			return nil, err
		}
		if !hit {
			if eligible {
				if backend.candidate.retain(ctx, key, raw, next) {
					checkedPayments = nil
				}
			} else {
				backend.candidate.clear()
			}
		}
	} else {
		work.ExecutionNS = time.Since(executionStart).Nanoseconds()
		backend.candidate.clear()
	}
	if ctx.Err() != nil {
		return nil, ctx.Err()
	}
	// When the full execution could not be retained, keep the detached
	// authentication of the exact staged inputs for independent finalization.
	if len(checkedPayments) != 0 {
		if err := backend.paymentAuthentication.remember(ctx, checkedPayments); err != nil {
			return nil, err
		}
	}
	succeeded = true
	return &abci.ResponseProcessProposal{Status: abci.ResponseProcessProposal_ACCEPT}, nil
}

func (backend *financialNativeApplication) FinalizeBlock(ctx context.Context, request *abci.RequestFinalizeBlock) (*abci.ResponseFinalizeBlock, error) {
	backend.app.mu.Lock()
	defer backend.app.mu.Unlock()
	defer backend.candidate.clear()
	backend.staged, backend.app.staged, backend.stagedRaw = nil, nil, nil
	if ctx.Err() != nil {
		return nil, ctx.Err()
	}
	if backend.store.health() != nil || backend.app.state.Height == int64(dagSegmentCounterMax) || request.Height != backend.app.state.Height+1 || len(request.Txs) > 1 {
		return nil, errors.New("GG_FINANCIAL_FINALIZE_CONTEXT")
	}
	when := request.Time.UnixNano()
	if when < backend.store.timeNs || when > int64(dagSegmentCounterMax)-5000000000 {
		return nil, errors.New("GG_FINANCIAL_FINALIZE_TIME")
	}
	execution, err := advanceFinancialExecution(ctx, backend.current, backend.app.state, when)
	if err != nil {
		return nil, err
	}
	var raw []byte
	results := make([]*abci.ExecTxResult, 0, len(request.Txs))
	if len(request.Txs) == 1 {
		raw = append([]byte(nil), request.Txs[0]...)
		var next *financialDagExecution
		if key, ok := financialCandidateIdentity(backend.current, backend.app.state, raw, when); ok {
			next = backend.candidate.take(key, raw)
		}
		if next == nil {
			var err error
			next, err = backend.executeProposal(ctx, execution, raw, when, nil)
			if err != nil {
				return nil, err
			}
		}
		if err := backend.store.stage(ctx, raw); err != nil {
			return nil, err
		}
		execution = next
		kind := "gg.financial_dag_checkpoint"
		if next.epoch != backend.current.epoch {
			kind = "gg.financial_dag_cut"
		}
		results = append(results, &abci.ExecTxResult{GasWanted: 1, GasUsed: 1, Events: []abci.Event{{Type: kind, Attributes: []abci.EventAttribute{
			{Key: "applied", Value: strconv.FormatUint(next.applied-backend.current.applied, 10)},
			{Key: "rejected", Value: strconv.FormatUint(next.rejected-backend.current.rejected, 10)},
		}}}})
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	state, err := financialNativeState(backend.app.state, execution, request.Height)
	if err != nil {
		return nil, err
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	backend.staged, backend.app.staged, backend.stagedRaw, backend.stagedTime = execution, &state, append([]byte(nil), raw...), when
	hash, _ := hex.DecodeString(state.StateRoot)
	updates, err := financialProtocolValidatorUpdates(execution, request.Height)
	if err != nil {
		backend.staged, backend.app.staged, backend.stagedRaw = nil, nil, nil
		return nil, err
	}
	if err := recoveryWork(ctx, uint64(len(raw)+1), &request.Height); err != nil {
		return nil, err
	}
	return &abci.ResponseFinalizeBlock{AppHash: hash, TxResults: results, ValidatorUpdates: updates}, nil
}

func financialProtocolValidatorUpdates(execution *financialDagExecution, height int64) ([]abci.ValidatorUpdate, error) {
	if !execution.source.hasProtocol() {
		return nil, nil
	}
	return financialProtocolStateValidatorUpdates(execution.money.Protocol.state, height)
}

func financialProtocolStateValidatorUpdates(state financialProtocolCommitment, height int64) ([]abci.ValidatorUpdate, error) {
	pending := state.PendingCommittee
	if pending == nil || pending.DecidedHeight != uint64(height) {
		return nil, nil
	}
	old := map[string]uint64{}
	for _, member := range state.Committee.Members {
		power, _ := economicAmount(member.Power)
		old[member.ValidatorKey] = power
	}
	updates := []abci.ValidatorUpdate{}
	for _, member := range pending.Next.Members {
		power, _ := economicAmount(member.Power)
		if prior, exists := old[member.ValidatorKey]; !exists || prior != power {
			key, _ := hex.DecodeString(member.ValidatorKey)
			updates = append(updates, abci.Ed25519ValidatorUpdate(key, int64(power)))
		}
		delete(old, member.ValidatorKey)
	}
	keys := make([]string, 0, len(old))
	for key := range old {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	for _, encoded := range keys {
		key, _ := hex.DecodeString(encoded)
		updates = append(updates, abci.Ed25519ValidatorUpdate(key, 0))
	}
	return updates, nil
}

func (backend *financialNativeApplication) Commit(ctx context.Context, _ *abci.RequestCommit) (*abci.ResponseCommit, error) {
	backend.app.mu.Lock()
	defer backend.app.mu.Unlock()
	defer backend.candidate.clear()
	if backend.staged == nil || backend.app.staged == nil {
		return nil, errors.New("GG_COMMIT_WITHOUT_FINALIZE")
	}
	var previous *financialLiveCheckpointCut
	var cut financialLiveCheckpointCut
	if backend.liveCheckpointEnabled && backend.app.state.Height > 0 {
		state := backend.app.state
		window := backend.app.history
		first := financialCheckpointWindowFirstHeight(state.Height)
		if len(window) > 0 && int64(len(window)) == state.Height-first+1 && window[0].Height == first &&
			window[len(window)-1].Height == state.Height && window[len(window)-1].StateRoot == state.StateRoot {
			cut = financialLiveCheckpointCut{state: state, window: window[:len(window):len(window)], execution: backend.current}
			previous = &cut
		}
	}
	if err := backend.store.commit(ctx, *backend.app.staged, backend.staged, backend.stagedRaw, backend.stagedTime, previous); err != nil {
		return nil, err
	}
	if cut.nextSegment != 0 {
		backend.recentCheckpointCut = cut
	} else {
		backend.recentCheckpointCut = financialLiveCheckpointCut{}
	}
	previousBlocks := backend.current.blocks
	backend.current = backend.staged.clone() // drop transient decoded payment/receipt batches
	backend.app.state = copyState(*backend.app.staged)
	if backend.volumeTip != nil {
		if backend.current.blocks > previousBlocks {
			volume := financialVolumeAt(backend.current, backend.app.state)
			backend.volumeTip = &volume
		}
		backend.volumeRecent[backend.app.state.Height%HistoryLimit].Store(backend.volumeTip)
	}
	backend.app.history = append(backend.app.history, copyState(backend.app.state))
	if len(backend.app.history) > HistoryLimit {
		backend.app.history = append([]State(nil), backend.app.history[len(backend.app.history)-HistoryLimit:]...)
	}
	backend.staged, backend.app.staged, backend.stagedRaw = nil, nil, nil
	return &abci.ResponseCommit{}, nil
}

var _ financialApplication = (*financialNativeApplication)(nil)
