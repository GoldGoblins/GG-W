//go:build !js

package main

import (
	"context"
	"encoding/base64"
	"encoding/hex"
	"slices"
)

// Run after strict store inventory and authentication of the original journal
// through state.Height on the same opened history. Only one batch and one
// receipt archive need to be held at a time.
func auditFinancialCheckpointReceipts(ctx context.Context, store *financialStore, state State, genesis Genesis) (dagClosedSegments, error) {
	var tree dagClosedSegments
	value := state.FinancialDAG
	if !publicFinancialProtocol(genesis) || value == nil || value.Blocks > dagSegmentCounterMax ||
		state.Height < 0 || state.Height > store.history.retainedThrough.Load() ||
		state.GenesisHash != store.history.anchor || value.SourceHash != store.history.source {
		return tree, errFinancialReceipt
	}
	read := func(key string) ([]byte, error) {
		return store.history.requiredRead(ctx, func(key string) ([]byte, error) { return store.history.get(ctx, key) }, key)
	}
	checkNode := func(key, expected string) error {
		raw, err := read(key)
		if err != nil {
			return err
		}
		if string(raw) != expected {
			return errFinancialReceipt
		}
		return nil
	}
	var journal financialCheckpointReceiptBatch
	for index := uint64(1); index <= value.Blocks; index++ {
		block, err := read(financialBlockOrderKey(index))
		if err != nil {
			return dagClosedSegments{}, err
		}
		if !pubPattern.Match(block) {
			return dagClosedSegments{}, errFinancialReceipt
		}
		raw, err := read("p/" + string(block))
		if err != nil {
			return dagClosedSegments{}, err
		}
		archive, err := store.decodeReceiptArchive(ctx, raw, string(block), genesis)
		if err != nil {
			return dagClosedSegments{}, err
		}
		if archive.Height > state.Height || archive.Context.OrderIndex != index ||
			archive.Context.Checkpoint > value.Checkpoint || archive.Context.Epoch > value.Epoch ||
			!validFinancialPublicCreator(archive.Creator, value) {
			return dagClosedSegments{}, errFinancialReceipt
		}
		if err := journal.check(ctx, read, archive, genesis); err != nil {
			return dagClosedSegments{}, err
		}
		if sealFinancialReceiptRoot(archive.Summary, financialReceiptTreeRoot(archive.Receipts)) != archive.Summary.ReceiptsRoot {
			return dagClosedSegments{}, errFinancialReceipt
		}
		id := financialDagSummaryID(archive.Context, archive.Creator, archive.Summary)
		if err := appendFinancialSummary(&tree, id, checkNode); err != nil {
			return dagClosedSegments{}, err
		}
		if err := recoveryWork(ctx, uint64(len(raw))+1, nil); err != nil {
			return dagClosedSegments{}, err
		}
	}
	root, err := tree.root()
	if err != nil || root != value.ReceiptsRoot || journal.next != len(journal.batch.Blocks) {
		return dagClosedSegments{}, errFinancialReceipt
	}
	if err := ctx.Err(); err != nil {
		return dagClosedSegments{}, err
	}
	return tree, nil
}

type financialCheckpointReceiptBatch struct {
	height    int64
	batch     financialDagBatch
	next      int
	remaining int
}

// The receipt summary does not commit the native journal height. Match the
// original block at the exact ordered position in that authenticated batch.
func (journal *financialCheckpointReceiptBatch) check(ctx context.Context, read func(string) ([]byte, error), archive financialReceiptArchive, genesis Genesis) error {
	if archive.Height != journal.height {
		if archive.Height < journal.height || journal.next != len(journal.batch.Blocks) {
			return errFinancialReceipt
		}
		raw, err := read(financialHeightKey(archive.Height))
		if err != nil {
			return err
		}
		batch, err := checkedFinancialJournalBatch(raw, archive, genesis)
		if err != nil {
			return err
		}
		*journal = financialCheckpointReceiptBatch{height: archive.Height, batch: batch, remaining: DagMaxWire}
	}
	if journal.next >= len(journal.batch.Blocks) || journal.batch.Sequence != archive.Context.Checkpoint {
		return errFinancialReceipt
	}
	encoded := journal.batch.Blocks[journal.next]
	if len(encoded) > base64.StdEncoding.EncodedLen(journal.remaining) {
		return errFinancialReceipt
	}
	wire, err := base64.StdEncoding.Strict().DecodeString(encoded)
	if err != nil || len(wire) > journal.remaining || len(encoded) != base64.StdEncoding.EncodedLen(len(wire)) {
		return errFinancialReceipt
	}
	record, err := decodeFinancialDagBlock(ctx, wire, *genesis.FinancialDAG, archive.Context.Genesis, archive.Context.Epoch, 0)
	if err != nil {
		return err
	}
	if record.Hash != archive.Context.BlockHash || record.Protocol == nil {
		return errFinancialReceipt
	}
	body, work := record.Protocol.Body, record.Protocol.Work
	digest := miningWorkDigest(miningWorkHeader(work.Job), work.Nonce)
	if body.ProducerKey != archive.Creator.Key || body.Sequence != archive.Creator.Sequence || body.Rank != archive.Creator.Rank ||
		!slices.Equal(body.Parents, archive.Creator.Parents) || len(body.Payments) != archive.Summary.Transactions ||
		work.Job.WorkerKey != archive.Creator.WorkerKey || hex.EncodeToString(digest[:]) != archive.Creator.WorkHash {
		return errFinancialReceipt
	}
	journal.next++
	journal.remaining -= len(wire)
	return nil
}
