//go:build !js

package main

import (
	"context"
	"encoding/base64"
	"fmt"
	"github.com/syndtr/goleveldb/leveldb"
	"sort"
)

func financialCommitteeStateKey(epoch uint64) string { return fmt.Sprintf("vc/%020d", epoch) }

// Discovery is deliberately separate from authentication. The client verifies
// an independent summary proof for every returned hash and requested index.
func (store *financialStore) recentBlocks(ctx context.Context, state State, genesis Genesis, selector financialRecentSelector) (financialRecentBlocks, error) {
	result, _, err := store.recentBlocksWithProofs(ctx, state, genesis, selector, false)
	return result, err
}

// The offline page acquires one snapshot lease for both the position index
// and its proofs. The live discovery route keeps its existing compact payload.
func (store *financialStore) recentBlocksWithProofs(ctx context.Context, state State, genesis Genesis, selector financialRecentSelector, prove bool) (financialRecentBlocks, []financialCertifiedBlock, error) {
	if !publicFinancialProtocol(genesis) || state.FinancialDAG == nil || selector.Start == 0 || selector.Limit < 1 || selector.Limit > 16 || selector.Start > state.FinancialDAG.Blocks {
		return financialRecentBlocks{}, nil, errFinancialProtocol
	}
	read, release, err := store.protocolQueryRead(ctx)
	if err != nil {
		return financialRecentBlocks{}, nil, err
	}
	defer release()
	result := financialRecentBlocks{Blocks: []financialRecentBlock{}, Height: state.Height, Schema: "gg.financial.recent-blocks.v1", StateRoot: state.StateRoot}
	var proofs []financialCertifiedBlock
	if prove {
		proofs = make([]financialCertifiedBlock, 0, selector.Limit)
	}
	for index := selector.Start; index <= state.FinancialDAG.Blocks && len(result.Blocks) < selector.Limit; index++ {
		archive, err := store.financialArchiveAtPosition(ctx, read, state, genesis, index)
		if err != nil {
			return financialRecentBlocks{}, nil, err
		}
		if prove {
			proof, err := store.proveFinancialBlock(ctx, read, state, genesis, archive)
			if err != nil {
				return financialRecentBlocks{}, nil, err
			}
			proofs = append(proofs, proof)
		}
		result.Blocks = append(result.Blocks, financialRecentBlock{Block: archive.Context.BlockHash, Index: index})
	}
	return result, proofs, nil
}

func (store *financialStore) financialArchiveAtPosition(ctx context.Context, read func(string) ([]byte, error), state State, genesis Genesis, index uint64) (financialReceiptArchive, error) {
	raw, err := store.history.requiredRead(ctx, read, financialBlockOrderKey(index))
	if err != nil || !pubPattern.Match(raw) {
		return financialReceiptArchive{}, store.history.rejectRecord(ctx, errFinancialProtocol)
	}
	stored, err := store.history.requiredRead(ctx, read, "p/"+string(raw))
	if err != nil {
		return financialReceiptArchive{}, err
	}
	archive, err := store.decodeReceiptArchive(ctx, stored, string(raw), genesis)
	if err != nil {
		return financialReceiptArchive{}, err
	}
	if archive.Context.OrderIndex != index || archive.Height > state.Height || archive.Context.Checkpoint > state.FinancialDAG.Checkpoint || archive.Context.Epoch > state.FinancialDAG.Epoch {
		return financialReceiptArchive{}, store.history.rejectRecord(ctx, errFinancialProtocol)
	}
	return archive, nil
}

func (store *financialStore) originalCoreChunk(ctx context.Context, genesis Genesis, selector financialOriginalCoreSelector) (financialOriginalCoreChunk, error) {
	if selector.Offset < 0 || selector.Offset >= DagMaxWire || selector.MaxBytes < 1 || selector.MaxBytes > 32768 {
		return financialOriginalCoreChunk{}, errFinancialProtocol
	}
	core, err := store.originalCore(ctx, genesis, selector.Block, int64(dagSegmentCounterMax))
	if err != nil {
		return financialOriginalCoreChunk{}, err
	}
	if selector.Offset >= len(core) {
		return financialOriginalCoreChunk{}, errFinancialProtocol
	}
	end := min(selector.Offset+selector.MaxBytes, len(core))
	return financialOriginalCoreChunk{Block: selector.Block, Data: append([]byte(nil), core[selector.Offset:end]...), Offset: selector.Offset,
		Schema: "gg.financial.original-core-chunk.v1", TotalBytes: len(core), WireHash: hashHex(core)}, nil
}

// Read the exact selected core once. The offline caller caps the height at its
// verified certificate and independently checks selected block membership.
func (store *financialStore) originalCore(ctx context.Context, genesis Genesis, block string, through int64) ([]byte, error) {
	if !publicFinancialProtocol(genesis) || !pubPattern.MatchString(block) {
		return nil, errFinancialProtocol
	}
	read, release, err := store.protocolQueryRead(ctx)
	if err != nil {
		return nil, err
	}
	defer release()
	raw, err := read("p/" + block)
	if err == leveldb.ErrNotFound {
		return nil, errFinancialProtocol
	}
	if err != nil {
		return nil, err
	}
	archive, err := store.decodeReceiptArchive(ctx, raw, block, genesis)
	if err != nil {
		return nil, err
	}
	if archive.Height > through {
		return nil, errFinancialProtocol
	}
	core, err := store.selectedProtocolCore(ctx, read, genesis, archive)
	if err != nil {
		return nil, err
	}
	return canonical(core), nil
}

func (store *financialStore) selectedProtocolCore(ctx context.Context, read func(string) ([]byte, error), genesis Genesis, archive financialReceiptArchive) (financialProtocolCore, error) {
	var core financialProtocolCore
	raw, err := store.history.requiredRead(ctx, read, financialHeightKey(archive.Height))
	if err != nil {
		return core, err
	}
	batch, err := checkedFinancialJournalBatch(raw, archive, genesis)
	if err != nil {
		return core, store.history.rejectRecord(ctx, err)
	}
	remaining := DagMaxWire
	for _, encoded := range batch.Blocks {
		if err = ctx.Err(); err != nil {
			return core, err
		}
		if len(encoded) > base64.StdEncoding.EncodedLen(remaining) {
			return core, store.history.rejectRecord(ctx, errFinancialProtocol)
		}
		wire, decodeErr := base64.StdEncoding.Strict().DecodeString(encoded)
		if decodeErr != nil || len(wire) > remaining {
			return core, store.history.rejectRecord(ctx, errFinancialProtocol)
		}
		remaining -= len(wire)
		record, decodeErr := decodeFinancialProtocolBlock(ctx, wire, *genesis.FinancialDAG, archive.Context.Genesis, archive.Context.Epoch, 0)
		if decodeErr != nil {
			return core, store.history.rejectRecord(ctx, decodeErr)
		}
		if record.Hash == archive.Context.BlockHash {
			return financialProtocolCore{Body: record.Protocol.Body, Signature: record.Protocol.Signature}, nil
		}
	}
	return core, store.history.rejectRecord(ctx, errFinancialProtocol)
}

func (store *financialStore) committeeState(ctx context.Context, genesis Genesis, epoch uint64) (State, error) {
	if !publicFinancialProtocol(genesis) || epoch == 0 || epoch > dagSegmentCounterMax {
		return State{}, errCommittee
	}
	if err := ctx.Err(); err != nil {
		return State{}, err
	}
	read, release, through, err := store.protocolQueryReadView(ctx)
	if err != nil {
		return State{}, err
	}
	defer release()
	var raw []byte
	if epoch <= through {
		raw, err = store.history.requiredRead(ctx, read, financialCommitteeStateKey(epoch))
	} else {
		raw, err = read(financialCommitteeStateKey(epoch))
	}
	if err == leveldb.ErrNotFound {
		return State{}, errCommittee
	}
	if err != nil {
		return State{}, err
	}
	var state State
	if len(raw) > 256*1024 || decodeStrictLimited(raw, &state, 128, 64) != nil || !streamCanonicalEqual(raw, state) ||
		validateState(state, genesis, hashHex(canonical(genesis))) != nil || state.Protocol == nil || state.Protocol.PendingCommittee == nil ||
		state.Protocol.PendingCommittee.Next.Epoch != epoch || state.Protocol.PendingCommittee.DecidedHeight != uint64(state.Height) || epoch > through || state.Height < 1 || state.Height > store.history.retainedThrough.Load() {
		return State{}, store.history.rejectRecord(ctx, errCommittee)
	}
	return state, nil
}

// A reader lease prevents closing the store during a query. Immutable record
// and node keys allow historical-root proofs while commits append new records.
func (store *financialStore) protocolQueryRead(ctx context.Context) (func(string) ([]byte, error), func(), error) {
	read, release, _, err := store.protocolQueryReadView(ctx)
	return read, release, err
}

// The owned head/range and DB snapshot are captured under the SAME commit
// mutex. Readers cannot see a newly synced row before its cached head facts,
// nor mix old rows with a later archive-reference metadata transaction.
func (store *financialStore) protocolQueryReadView(ctx context.Context) (func(string) ([]byte, error), func(), uint64, error) {
	read, release, head, err := store.protocolQueryReadSnapshot(ctx)
	return read, release, financialCertificateCommitteeEpoch(head.State), err
}

func (store *financialStore) protocolQueryReadSnapshot(ctx context.Context) (func(string) ([]byte, error), func(), financialStoreHead, error) {
	if err := ctx.Err(); err != nil {
		return nil, nil, financialStoreHead{}, err
	}
	select {
	case store.receiptSlots <- struct{}{}:
	default:
		return nil, nil, financialStoreHead{}, errDagCandidateCredit
	}
	store.mu.Lock()
	if store.db == nil || store.failed || store.history.failed.Load() {
		store.mu.Unlock()
		<-store.receiptSlots
		return nil, nil, financialStoreHead{}, errFinancialStore
	}
	snapshot, err := store.db.GetSnapshot()
	if err != nil {
		store.mu.Unlock()
		<-store.receiptSlots
		return nil, nil, financialStoreHead{}, store.history.rejectRecord(ctx, errFinancialStore)
	}
	history := store.history
	head := store.head
	store.readers.Add(1)
	store.mu.Unlock()
	release := func() { snapshot.Release(); store.readers.Done(); <-store.receiptSlots }
	read := func(key string) ([]byte, error) {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		return history.read(ctx, func(key string) ([]byte, error) { return snapshot.Get([]byte(key), nil) }, key)
	}
	return read, release, head, nil
}

func (store *financialStore) blockProof(ctx context.Context, state State, genesis Genesis, block string) (financialCertifiedBlock, error) {
	if !publicFinancialProtocol(genesis) || state.FinancialDAG == nil || !pubPattern.MatchString(block) {
		return financialCertifiedBlock{}, errFinancialReceipt
	}
	read, release, err := store.protocolQueryRead(ctx)
	if err != nil {
		return financialCertifiedBlock{}, err
	}
	defer release()
	raw, err := read("p/" + block)
	if err == leveldb.ErrNotFound {
		return financialCertifiedBlock{}, errFinancialReceipt
	}
	if err != nil {
		return financialCertifiedBlock{}, err
	}
	archive, err := store.decodeReceiptArchive(ctx, raw, block, genesis)
	if err != nil {
		return financialCertifiedBlock{}, err
	}
	return store.proveFinancialBlock(ctx, read, state, genesis, archive)
}

func (store *financialStore) proveFinancialBlock(ctx context.Context, read func(string) ([]byte, error), state State, genesis Genesis, archive financialReceiptArchive) (financialCertifiedBlock, error) {
	if archive.Height > state.Height {
		return financialCertifiedBlock{}, errFinancialReceipt
	}
	if archive.Context.OrderIndex > state.FinancialDAG.Blocks || archive.Context.Checkpoint > state.FinancialDAG.Checkpoint || archive.Context.Epoch > state.FinancialDAG.Epoch {
		return financialCertifiedBlock{}, store.history.rejectRecord(ctx, errFinancialReceipt)
	}
	id := financialDagSummaryID(archive.Context, archive.Creator, archive.Summary)
	path, err := financialMMRPath(ctx, store.history.requiredDigestRead(ctx, read), id, archive.Context.OrderIndex, state.FinancialDAG.Blocks)
	if err != nil {
		return financialCertifiedBlock{}, store.history.rejectRecord(ctx, err)
	}
	proof := financialCertifiedBlock{Context: archive.Context, Creator: archive.Creator, Height: state.Height, Schema: "gg.financial.block-proof.v1", StateRoot: state.StateRoot, Summary: archive.Summary, SummaryPath: path}
	if err = checkFinancialCertifiedBlock(proof, state, genesis, archive.Context.BlockHash); err != nil {
		return financialCertifiedBlock{}, store.history.rejectRecord(ctx, err)
	}
	return proof, nil
}

func (store *financialStore) rewardProof(ctx context.Context, state State, genesis Genesis, selector protocolRewardSelector) (financialCertifiedReward, error) {
	if !publicFinancialProtocol(genesis) || state.Protocol == nil || selector.Index == 0 || selector.Index > state.Protocol.Settlements || !financialAccountAddress(selector.Address) {
		return financialCertifiedReward{}, errFinancialProtocol
	}
	// Release each bounded lease before acquiring the next; no nested slot wait.
	registry, err := store.registryProof(ctx, state, genesis, protocolRegistrySelector{Namespace: "rewards", Key: protocolRewardKey(selector.Index)})
	if err != nil {
		return financialCertifiedReward{}, err
	}
	id, exists, err := checkFinancialCertifiedRegistry(ctx, registry, state, genesis, protocolRegistrySelector{Namespace: "rewards", Key: protocolRewardKey(selector.Index)})
	if err != nil || !exists {
		return financialCertifiedReward{}, store.history.rejectRecord(ctx, errFinancialProtocol)
	}
	read, release, err := store.protocolQueryRead(ctx)
	if err != nil {
		return financialCertifiedReward{}, err
	}
	defer release()
	raw, err := store.history.requiredRead(ctx, read, protocolRewardPrefix+string(id))
	var receipt protocolRewardReceipt
	if err != nil || len(raw) > protocolRewardMaxWire || decodeStrictLimited(raw, &receipt, economicMaxRecipients, 64) != nil || !streamCanonicalEqual(raw, receipt) ||
		!validProtocolRewardReceiptAtCap(receipt, genesis, state.GenesisHash, protocolMaximumSupply(genesis, state.Protocol.RuleUpgrades)) || protocolRewardReceiptID(receipt) != string(id) {
		return financialCertifiedReward{}, store.history.rejectRecord(ctx, errFinancialProtocol)
	}
	index := sort.Search(len(receipt.Credits), func(i int) bool { return receipt.Credits[i].Address >= selector.Address })
	if index == len(receipt.Credits) || receipt.Credits[index].Address != selector.Address {
		return financialCertifiedReward{}, errFinancialProtocol
	}
	path, err := dagPath(receipt.Credits, index, "GG-FINANCIAL-REWARD-CREDITS-v1\x00")
	if err != nil {
		return financialCertifiedReward{}, store.history.rejectRecord(ctx, err)
	}
	proof := financialCertifiedReward{Credit: receipt.Credits[index], CreditIndex: index, CreditPath: path, Receipt: receipt, Registry: registry, Schema: "gg.financial.reward-proof.v1"}
	proof.Receipt.Credits = nil
	if err = checkFinancialCertifiedReward(ctx, proof, state, genesis, selector); err != nil {
		return financialCertifiedReward{}, store.history.rejectRecord(ctx, err)
	}
	return proof, nil
}
