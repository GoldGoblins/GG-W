//go:build gg_sdk_idle_proof_test

package consensus

// Inject only into the exact derived SDK consensus package with a Go overlay.
// No live node, signer, socket, wall-clock wait or on-disk database is needed.
import (
	"bytes"
	"testing"
	"time"

	cfg "github.com/cometbft/cometbft/config"
	cstypes "github.com/cometbft/cometbft/consensus/types"
	"github.com/cometbft/cometbft/crypto/ed25519"
	cmtevents "github.com/cometbft/cometbft/libs/events"
	"github.com/cometbft/cometbft/libs/log"
	sm "github.com/cometbft/cometbft/state"
	smmocks "github.com/cometbft/cometbft/state/mocks"
	"github.com/cometbft/cometbft/types"
)

type ggIdleProofTicker struct{ scheduled []timeoutInfo }

func (*ggIdleProofTicker) Start() error             { return nil }
func (*ggIdleProofTicker) Stop() error              { return nil }
func (*ggIdleProofTicker) Chan() <-chan timeoutInfo { return nil }
func (*ggIdleProofTicker) SetLogger(log.Logger)     {}
func (ticker *ggIdleProofTicker) ScheduleTimeout(info timeoutInfo) {
	ticker.scheduled = append(ticker.scheduled, info)
}

func ggIdleProofFixture(t *testing.T, height int64, meta *types.BlockMeta, earlier ...*types.BlockMeta) (*State, *ggIdleProofTicker) {
	t.Helper()
	configuration := *cfg.DefaultConsensusConfig()
	configuration.CreateEmptyBlocks = false
	configuration.CreateEmptyBlocksInterval = 0
	blockStore := &smmocks.BlockStore{}
	if height != 1 {
		blockStore.On("LoadBlockMeta", height-1).Return(meta).Once()
	}
	if height > 2 && meta != nil {
		previous := &types.BlockMeta{Header: types.Header{ValidatorsHash: meta.Header.ValidatorsHash}}
		if len(earlier) > 0 {
			previous = earlier[0]
		}
		blockStore.On("LoadBlockMeta", height-2).Return(previous).Maybe()
	}
	t.Cleanup(func() { blockStore.AssertExpectations(t) })
	ticker := &ggIdleProofTicker{}
	validators := types.NewValidatorSet([]*types.Validator{types.NewValidator(ed25519.PubKey(bytes.Repeat([]byte{3}, 32)), 10)})
	state := &State{
		config: &configuration, blockStore: blockStore,
		state: sm.State{InitialHeight: 1, AppHash: bytes.Repeat([]byte{2}, 32),
			Validators: validators, LastValidators: validators.Copy(), NextValidators: validators.Copy()},
		timeoutTicker: ticker, wal: nilWAL{}, metrics: NopMetrics(),
	}
	state.Logger = log.NewNopLogger()
	state.Height, state.Round, state.Step = height, 0, cstypes.RoundStepNewRound
	return state, ticker
}

func TestGGDemandDrivenProofBlockDecision(t *testing.T) {
	for _, test := range []struct {
		name        string
		height      int64
		meta        *types.BlockMeta
		emptyBlocks bool
		want        bool
	}{
		{name: "genesis still receives its signed header", height: 1, want: true},
		{name: "missing block metadata remains conservative", height: 8, want: true},
		{name: "transaction change receives proof", height: 8, meta: &types.BlockMeta{NumTxs: 1, Header: types.Header{AppHash: bytes.Repeat([]byte{1}, 32)}}, want: true},
		{name: "unchanged transaction state needs no extra proof", height: 8, meta: &types.BlockMeta{NumTxs: 1, Header: types.Header{AppHash: bytes.Repeat([]byte{2}, 32)}}},
		{name: "empty proof clock change reaches idle", height: 8, meta: &types.BlockMeta{Header: types.Header{AppHash: bytes.Repeat([]byte{1}, 32)}}},
		{name: "unchanged empty state stays idle", height: 8, meta: &types.BlockMeta{Header: types.Header{AppHash: bytes.Repeat([]byte{2}, 32)}}},
		{name: "ordinary empty-block configuration keeps SDK rule", height: 8, meta: &types.BlockMeta{Header: types.Header{AppHash: bytes.Repeat([]byte{1}, 32)}}, emptyBlocks: true, want: true},
	} {
		t.Run(test.name, func(t *testing.T) {
			state, ticker := ggIdleProofFixture(t, test.height, test.meta)
			state.config.CreateEmptyBlocks = test.emptyBlocks
			if got := state.needProofBlock(test.height); got != test.want {
				t.Fatalf("needProofBlock=%v, want %v", got, test.want)
			}
			if len(ticker.scheduled) != 0 {
				t.Fatal("proof decision itself scheduled work")
			}
		})
	}
}

func TestGGDemandDrivenValidatorHandoverGetsFiniteActivationAndProof(t *testing.T) {
	oldSet := types.NewValidatorSet([]*types.Validator{types.NewValidator(ed25519.PubKey(bytes.Repeat([]byte{3}, 32)), 10)})
	newSet := types.NewValidatorSet([]*types.Validator{types.NewValidator(ed25519.PubKey(bytes.Repeat([]byte{4}, 32)), 10)})
	for _, test := range []struct {
		name             string
		height           int64
		txs              int
		current, last    *types.ValidatorSet
		header, previous []byte
		want             bool
	}{
		{name: "H+1 certifies transaction decision", height: 11, txs: 1, current: oldSet, last: oldSet, header: oldSet.Hash(), previous: oldSet.Hash(), want: true},
		{name: "H+2 activates the SDK and application committee", height: 12, current: newSet, last: oldSet, header: oldSet.Hash(), previous: oldSet.Hash(), want: true},
		{name: "H+3 certifies the activated application committee", height: 13, current: newSet, last: newSet, header: newSet.Hash(), previous: oldSet.Hash(), want: true},
		{name: "H+4 stops despite the proof clock changing again", height: 14, current: newSet, last: newSet, header: newSet.Hash(), previous: newSet.Hash()},
	} {
		t.Run(test.name, func(t *testing.T) {
			meta := &types.BlockMeta{NumTxs: test.txs, Header: types.Header{AppHash: bytes.Repeat([]byte{1}, 32), ValidatorsHash: test.header}}
			previous := &types.BlockMeta{Header: types.Header{ValidatorsHash: test.previous}}
			state, _ := ggIdleProofFixture(t, test.height, meta, previous)
			state.state.Validators, state.state.LastValidators = test.current, test.last
			if got := state.needProofBlock(test.height); got != test.want {
				t.Fatalf("handover proof decision=%v, want %v", got, test.want)
			}
		})
	}
}

func TestGGDemandDrivenInitialHeightBoundaryAndMissingEarlierMetadata(t *testing.T) {
	meta := &types.BlockMeta{Header: types.Header{AppHash: bytes.Repeat([]byte{1}, 32)}}
	t.Run("no metadata read before a non-one initial height", func(t *testing.T) {
		state, _ := ggIdleProofFixture(t, 8, meta)
		state.state.InitialHeight = 7
		if state.needProofBlock(8) {
			t.Fatal("initial empty proof recursively woke consensus")
		}
		state.blockStore.(*smmocks.BlockStore).AssertNotCalled(t, "LoadBlockMeta", int64(6))
	})
	t.Run("missing previous metadata remains conservative", func(t *testing.T) {
		state, _ := ggIdleProofFixture(t, 8, meta, nil)
		if !state.needProofBlock(8) {
			t.Fatal("unavailable validator history was treated as an idle proof")
		}
	})
}

func TestGGDemandDrivenPendingTransactionWakesIdlePropose(t *testing.T) {
	meta := &types.BlockMeta{Header: types.Header{AppHash: bytes.Repeat([]byte{1}, 32)}}
	state, ticker := ggIdleProofFixture(t, 8, meta)
	if !state.config.WaitForTxs() || state.needProofBlock(8) {
		t.Fatal("clock-only proof did not reach the SDK's transaction wait")
	}
	// The actual SDK handler must leave the wait immediately. The fixture is
	// a non-validator, so entering Propose schedules its normal quorum timeout
	// without creating, accepting or signing a block.
	state.handleTxsAvailable()
	if state.Step != cstypes.RoundStepPropose || len(ticker.scheduled) != 1 {
		t.Fatal("pending mempool work did not enter Propose immediately")
	}
	info := ticker.scheduled[0]
	if info.Height != 8 || info.Round != 0 || info.Step != cstypes.RoundStepPropose {
		t.Fatal("the normal proposal timeout was changed")
	}
}

func TestGGDemandDrivenHeartbeatSchedulesAndTransactionWakesImmediately(t *testing.T) {
	meta := &types.BlockMeta{Header: types.Header{AppHash: bytes.Repeat([]byte{1}, 32)}}
	state, ticker := ggIdleProofFixture(t, 8, meta)
	state.config.CreateEmptyBlocksInterval = time.Second
	state.Step = cstypes.RoundStepNewHeight
	state.Validators = state.state.Validators
	state.Votes = cstypes.NewHeightVoteSet("gg-idle-proof", state.Height, state.Validators)
	// Unstarted buffered events retain the two local notifications without
	// introducing a service, goroutine, listener or wall-clock wait.
	state.eventBus = types.NewEventBusWithBufferCapacity(2)
	state.evsw = cmtevents.NewEventSwitch()
	state.enterNewRound(8, 0)
	if state.Step != cstypes.RoundStepNewRound || len(ticker.scheduled) != 1 {
		t.Fatal("idle proof did not schedule its finite heartbeat")
	}
	heartbeat := ticker.scheduled[0]
	if heartbeat.Height != 8 || heartbeat.Round != 0 || heartbeat.Step != cstypes.RoundStepNewRound || heartbeat.Duration != time.Second {
		t.Fatal("idle heartbeat lost its one-second scheduling interval")
	}
	state.handleTxsAvailable()
	if state.Step != cstypes.RoundStepPropose || len(ticker.scheduled) != 2 {
		t.Fatal("pending work waited for the idle heartbeat instead of entering Propose")
	}
	proposal := ticker.scheduled[1]
	if proposal.Height != 8 || proposal.Round != 0 || proposal.Step != cstypes.RoundStepPropose {
		t.Fatal("pending work changed the normal proposal timeout")
	}
}

func TestGGDemandDrivenPendingTransactionHonorsCommitWait(t *testing.T) {
	meta := &types.BlockMeta{Header: types.Header{AppHash: bytes.Repeat([]byte{1}, 32)}}
	state, ticker := ggIdleProofFixture(t, 8, meta)
	state.Step = cstypes.RoundStepNewHeight
	state.StartTime = time.Now().Add(time.Second)
	state.handleTxsAvailable()
	if state.Step != cstypes.RoundStepNewHeight || len(ticker.scheduled) != 1 {
		t.Fatal("transaction arrival bypassed the existing commit wait")
	}
	info := ticker.scheduled[0]
	if info.Height != 8 || info.Round != 0 || info.Step != cstypes.RoundStepNewRound || info.Duration <= 0 {
		t.Fatal("transaction arrival lost its wake after commit wait")
	}
}

func TestGGDemandDrivenHigherRoundDoesNotResetOnMempoolWake(t *testing.T) {
	state, ticker := ggIdleProofFixture(t, 1, nil)
	state.Round, state.Step = 1, cstypes.RoundStepPrevote
	state.handleTxsAvailable()
	if state.Round != 1 || state.Step != cstypes.RoundStepPrevote || len(ticker.scheduled) != 0 {
		t.Fatal("mempool wake disturbed the existing higher-round vote path")
	}
}
