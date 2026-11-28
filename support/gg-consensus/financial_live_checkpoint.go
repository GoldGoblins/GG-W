//go:build !js

package main

import (
	"context"
	"encoding/json"
	"os"
	"time"

	cmtjson "github.com/cometbft/cometbft/libs/json"
	cmtstore "github.com/cometbft/cometbft/store"
	"github.com/cometbft/cometbft/types"
)

const (
	ownedLiveCheckpointSchema = "gg.native.owned-live-checkpoint.v1"
	ownedLiveCheckpointPoll   = 5 * time.Second
	ownedLiveCheckpointPause  = 30 * time.Second
	ownedLiveCheckpointStep   = 32
)

type ownedLiveCheckpointFrame struct {
	Schema      string                         `json:"schema"`
	Attempt     string                         `json:"attempt"`
	PID         int                            `json:"pid"`
	Certificate dagArchiveCertificate          `json:"certificate"`
	Audit       *ownedFinancialCheckpointAudit `json:"audit"`
}

func startOwnedLiveCheckpoint(ctx context.Context, blocks *cmtstore.BlockStore, app *Ledger, syncing func() bool) context.CancelFunc {
	owner := recoveryFrom(ctx)
	backend, ok := app.financial.(*financialNativeApplication)
	if owner == nil || !owner.liveCheckpointRequested || !ok || blocks == nil {
		return func() {}
	}
	backend.enableOwnedLiveCheckpoint()
	worker, cancel := context.WithCancel(ctx)
	go runOwnedLiveCheckpoints(worker, blocks, backend, owner, syncing)
	return cancel
}

func runOwnedLiveCheckpoints(ctx context.Context, blocks *cmtstore.BlockStore, backend *financialNativeApplication, owner *ownedRecovery, syncing func() bool) {
	floor, _ := ctx.Value(ownedRecoveryFloorKey{}).(ownedRecoveryFloor)
	var nextAttempt time.Time
	lastHeight := floor.height
	minStep := int64(1)
	tick := time.NewTicker(ownedLiveCheckpointPoll)
	defer tick.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case now := <-tick.C:
			if now.Before(nextAttempt) || syncing != nil && syncing() {
				continue
			}
			cut := backend.liveCheckpointCut()
			if cut == nil || cut.state.Height+1-lastHeight < minStep {
				continue
			}
			nextAttempt = now.Add(ownedLiveCheckpointPause)
			work, finish := context.WithTimeout(ctx, 8*time.Second)
			frame := backend.publishLiveCheckpoint(work, blocks, owner, cut)
			finish()
			if frame == nil || ctx.Err() != nil {
				continue
			}
			// This writer owns the pipe only after READY. Its I/O is optional
			// and never holds the ledger, signer or shutdown path.
			if err := writeOwnedRestoreFrame(owner.output, frame); err != nil {
				return
			}
			lastHeight, minStep = frame.Audit.CertificateHeight, ownedLiveCheckpointStep
		}
	}
}

func (backend *financialNativeApplication) publishLiveCheckpoint(ctx context.Context, blocks *cmtstore.BlockStore, owner *ownedRecovery, cut *financialLiveCheckpointCut) *ownedLiveCheckpointFrame {
	genesis, anchor := backend.app.genesis, backend.app.anchor
	pin := financialArchiveCommand{Genesis: genesis, GenesisHash: anchor}
	certificate := backend.liveCheckpointCertificate(ctx, blocks, cut.state, pin)
	if certificate == nil {
		return nil
	}
	checked, block, err := checkedFinancialArchiveCertificate(*certificate, pin)
	if err != nil || ctx.Err() != nil {
		return nil
	}
	raw := encodeFinancialCheckpointCache(ctx, checked, cut.window, cut.execution)
	if len(raw) == 0 || backend.store.health() != nil {
		return nil
	}
	floor := ownedRecoveryFloor{height: cut.state.Height + 1, block: block}
	audit := newOwnedCheckpointAudit(anchor, genesis.FinancialDAG.hash(), cut.state, floor, cut.journal, cut.timeNs, cut.nextSegment, hashHex(raw), cut.archives)
	if audit == nil || publishFinancialCheckpointCache(ctx, owner.root, financialCheckpointCandidateFile, raw) != nil {
		return nil
	}
	return &ownedLiveCheckpointFrame{Schema: ownedLiveCheckpointSchema, Attempt: owner.attempt, PID: os.Getpid(), Certificate: checked, Audit: audit}
}

func (backend *financialNativeApplication) liveCheckpointCertificate(ctx context.Context, blocks *cmtstore.BlockStore, state State, pin financialArchiveCommand) *dagArchiveCertificate {
	if state.Protocol == nil || ctx.Err() != nil {
		return nil
	}
	signed := liveCheckpointSignedHeader(blocks, state, pin.Genesis)
	if signed == nil {
		return nil
	}
	certificate := &dagArchiveCertificate{Genesis: pin.Genesis, GenesisHash: pin.GenesisHash, State: state,
		Schema: "gg.consensus.proof.v1", SignedHeader: signed}
	if !attachFinancialCommitteeTransitions(ctx, certificate, blocks, backend.CommitteeState, nil) {
		return nil
	}
	return certificate
}

func financialCertificateCommitteeEpoch(state State) uint64 {
	if state.Protocol == nil {
		return 0
	}
	epoch := state.Protocol.Committee.Epoch
	if pending := state.Protocol.PendingCommittee; pending != nil {
		epoch = pending.Next.Epoch
	}
	return epoch
}

func attachFinancialCommitteeTransitions(ctx context.Context, certificate *dagArchiveCertificate, blocks *cmtstore.BlockStore,
	readDecision func(context.Context, uint64) (State, error), retained []financialCommitteeTransition) bool {
	epoch := financialCertificateCommitteeEpoch(certificate.State)
	if epoch > 128 {
		return false
	}
	for index := uint64(1); index <= epoch; index++ {
		if ctx.Err() != nil {
			return false
		}
		if index <= uint64(len(retained)) {
			certificate.CommitteeTransitions = append(certificate.CommitteeTransitions, retained[index-1])
			continue
		}
		decision, err := readDecision(ctx, index)
		if err != nil || decision.Height > certificate.State.Height {
			return false
		}
		header := liveCheckpointSignedHeader(blocks, decision, certificate.Genesis)
		if header == nil {
			return false
		}
		certificate.CommitteeTransitions = append(certificate.CommitteeTransitions, financialCommitteeTransition{
			Schema: "gg.financial.committee-transition-proof.v1", SignedHeader: header, State: decision,
		})
	}
	return true
}

func liveCheckpointSignedHeader(store *cmtstore.BlockStore, state State, genesis Genesis) (raw json.RawMessage) {
	// Corrupt or concurrently retired local store data disables this optional
	// cache offer. Regular SDK startup and verification handle storage faults.
	defer func() {
		if recover() != nil {
			raw = nil
		}
	}()
	height := state.Height + 1
	meta := store.LoadBlockMeta(height)
	if meta == nil || !validFinancialSDKHeader(&meta.Header, genesis, height) || financialSDKStateBinding(&meta.Header, state) != nil {
		return nil
	}
	commit := store.LoadBlockCommit(height)
	if commit == nil {
		commit = store.LoadSeenCommit(height)
	}
	if commit == nil || !commit.BlockID.Equals(meta.BlockID) {
		return nil
	}
	raw, err := cmtjson.Marshal(&types.SignedHeader{Header: &meta.Header, Commit: commit})
	if err != nil {
		return nil
	}
	return raw
}
