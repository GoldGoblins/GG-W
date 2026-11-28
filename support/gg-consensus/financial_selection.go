//go:build !js

package main

import (
	"bytes"
	"context"
	"encoding/base64"
	"errors"
	"sort"
	"strconv"
)

// Count distinct packages admitted into the initial scan. Bounds and duplicate
// suppression can skip an input. An accepted package can still lose the merge.
type financialProposalAdmission struct {
	Checked         int `json:"checked"`
	EpochMismatch   int `json:"epoch_mismatch"`
	AnchorMismatch  int `json:"anchor_mismatch"`
	OtherMiningWork int `json:"other_mining_work"`
	OtherRejected   int `json:"other_rejected"`
}

func (counts *financialProposalAdmission) record(err error) {
	if counts == nil {
		return
	}
	counts.Checked++
	switch {
	case err == nil:
	case errors.Is(err, financialBlockWorkEpochMismatch):
		counts.EpochMismatch++
	case errors.Is(err, financialBlockWorkAnchorMismatch):
		counts.AnchorMismatch++
	case errors.Is(err, errMiningWork):
		counts.OtherMiningWork++
	default:
		counts.OtherRejected++
	}
}

type financialProposalFirstBlock struct {
	rank         uint64
	hash         string
	encoded      string
	raw          []byte
	encodedBytes int64
	execution    *financialDagExecution
}

// Selection changes no signature, payment or consensus verification rule.
// PrepareProposal may combine independently admissible packages into one
// canonical batch. Other validators still verify the complete resulting batch.
func financialCutDue(execution *financialDagExecution) bool {
	return execution.activeBlocks > 0 &&
		(execution.activeBlocks > DagMaxRecords-DagMaxBatchBlocks ||
			execution.activeBytes > DagMaxHistoryWire-DagMaxWire)
}

func selectFinancialProposal(ctx context.Context, execution *financialDagExecution, txs [][]byte, when, maxBytes int64) ([]byte, error) {
	raw, _, err := selectFinancialProposalCandidate(ctx, execution, txs, when, maxBytes, nil, nil)
	return raw, err
}

func selectFinancialProposalCandidate(ctx context.Context, execution *financialDagExecution, txs [][]byte, when, maxBytes int64, payments *financialPaymentAuthenticationCache, counts *financialProposalAdmission) ([]byte, *financialDagExecution, error) {
	if err := ctx.Err(); err != nil {
		return nil, nil, err
	}
	if maxBytes <= 8 {
		return nil, nil, nil
	}
	maximum := maxBytes - 8
	if maximum > financialDagMaxBatchWire {
		maximum = financialDagMaxBatchWire
	}
	if financialCutDue(execution) {
		cut, err := execution.prepareCut()
		if err != nil {
			return nil, nil, err
		}
		if int64(len(cut)) > maximum {
			return nil, nil, nil
		}
		checked, err := financialTransition(ctx, execution, cut, when)
		if err != nil {
			return nil, nil, err
		}
		return cut, checked, nil
	}
	before, err := execution.commitmentHash()
	if err != nil {
		return nil, nil, err
	}
	batch := financialDagBatch{Blocks: []string{}, GenesisHash: execution.anchor, Previous: before,
		Schema: "gg.financial-dag.batch.v1", Sequence: execution.checkpoint + 1, SourceHash: execution.source.hash()}
	if execution.source.hasProtocol() {
		batch.Schema = "gg.financial-dag.batch.v2"
	}
	encodedBytes := int64(len(canonical(batch)))
	if encodedBytes > maximum {
		return nil, nil, nil
	}
	// Bound the scanned input independently of what eventually fits. No more
	// than one maximum package's encoded bytes and 128 packages are inspected.
	inspected, retained := 0, 0
	// Bound duplicate preparation storage separately from original blocks.
	// Exhaustion only forgoes reuse and has no effect on selection.
	preparation := financialDagMaxBatchWire - DagMaxWire
	rows := make([]financialProposalBlock, 0, DagMaxBatchBlocks)
	packages := map[string]bool{}
	blocks := map[string]bool{}
	operations := map[string]protocolOperation{}
	var first *financialProposalFirstBlock
	var cutFallback []byte
	var cutFallbackCandidate *financialDagExecution
	for index, raw := range txs {
		if err := ctx.Err(); err != nil {
			return nil, nil, err
		}
		if index >= DagMaxBatchBlocks || len(rows) >= DagMaxBatchBlocks {
			break
		}
		if len(raw) == 0 || len(raw) > financialDagMaxBatchWire-inspected {
			continue
		}
		inspected += len(raw)
		id := hashHex(raw)
		if packages[id] {
			continue
		}
		packages[id] = true
		// A malformed account signature rejects its whole submitted package.
		// Cached payment authentication applies only to exact signed inputs.
		candidateRaw := raw
		var submitted financialDagBatch
		var checked *financialDagExecution
		var admitted []financialProposalBlock
		if isDagBatch(raw) {
			if execution.source.hasProtocol() {
				submitted, candidateRaw, err = rebaseFinancialProtocolPackage(execution, raw)
			} else {
				submitted, err = decodeFinancialDagBatch(raw)
			}
			if err != nil {
				counts.record(err)
				continue
			}
			admission := financialBatchAdmission{records: &admitted, preparation: &preparation, payments: payments}
			checked, err = execution.applyDecodedBatch(ctx, submitted, len(candidateRaw), when, admission)
		} else {
			checked, err = financialTransition(ctx, execution, candidateRaw, when)
		}
		counts.record(err)
		if err != nil {
			if ctx.Err() != nil {
				return nil, nil, ctx.Err()
			}
			continue
		}
		// The exact canonical single package has already executed completely.
		// Re-admitting its same records would repeat every account-tree update.
		// Oversize packages retain the existing selection/trimming path.
		if len(txs) == 1 && int64(len(candidateRaw)) <= maximum {
			return append([]byte(nil), candidateRaw...), checked, nil
		}
		if !isDagBatch(raw) {
			if int64(len(raw)) <= maximum {
				if len(rows) == 0 {
					return append([]byte(nil), raw...), checked, nil
				}
				if cutFallback == nil {
					cutFallback = append([]byte(nil), raw...)
					cutFallbackCandidate = checked
				}
			}
			continue
		}
		if execution.source.hasProtocol() {
			for _, operation := range submitted.Operations {
				if len(operations) >= protocolMaxOperations {
					break
				}
				operations[hashHex(canonical(operation))] = operation
			}
		}
		// A fully executed single-block package can be the exact first
		// block of the combined proposal. Keep at most one such result.
		// Any operation ahead of it or a different first block forces the
		// ordinary path below.
		if len(admitted) == 1 && len(submitted.Operations) == 0 && int64(len(candidateRaw)) <= maximum {
			row := admitted[0]
			rank := row.Block.Body.Rank
			if first == nil || rank < first.rank || rank == first.rank && row.Hash < first.hash {
				first = &financialProposalFirstBlock{rank: rank, hash: row.Hash, encoded: submitted.Blocks[0],
					raw: row.Raw, encodedBytes: int64(len(candidateRaw)), execution: checked}
			}
		}
		// applyBatch already checked increasing rank and hash within this
		// package. Keep its exact decoded originals under the same byte cap.
		for _, row := range admitted {
			if blocks[row.Hash] || len(row.Raw) > DagMaxWire-retained {
				continue
			}
			if len(rows) >= DagMaxBatchBlocks {
				break
			}
			rows = append(rows, row)
			retained += len(row.Raw)
			blocks[row.Hash] = true
		}
	}
	sort.Slice(rows, func(i, j int) bool {
		return rows[i].Block.Body.Rank < rows[j].Block.Body.Rank || rows[i].Block.Body.Rank == rows[j].Block.Body.Rank && rows[i].Hash < rows[j].Hash
	})
	reuseFirst := when > 0 && len(operations) == 0 && len(rows) > 0 && first != nil && rows[0].Hash == first.hash &&
		bytes.Equal(rows[0].Raw, first.raw)
	var next *financialDagExecution
	if reuseFirst {
		next = first.execution
	} else {
		next = execution.clone()
		next.previous, next.checkpoint, next.provisional, next.timeNs = before, batch.Sequence, false, when
	}
	operationIDs := make([]string, 0, len(operations))
	for id := range operations {
		operationIDs = append(operationIDs, id)
	}
	sort.Strings(operationIDs)
	for _, id := range operationIDs {
		trial := next.clone()
		if err := trial.applyProtocolOperation(ctx, operations[id]); err != nil {
			if ctx.Err() != nil {
				return nil, nil, ctx.Err()
			}
			continue
		}
		probe := batch
		probe.Operations = append(append([]protocolOperation(nil), batch.Operations...), operations[id])
		cost := int64(len(canonical(probe)))
		if cost > maximum {
			continue
		}
		next, batch, encodedBytes = trial, probe, cost
	}
	decodedBytes := 0
	remaining := rows
	// The starting state, proposal time, checkpoint and signature checks
	// are those of applyDecodedBatch above. This rule only elides executing
	// that exact same first original a second time.
	if reuseFirst {
		batch.Blocks = append(batch.Blocks, first.encoded)
		encodedBytes, decodedBytes = first.encodedBytes, len(rows[0].Raw)
		remaining = rows[1:]
	}
	for _, row := range remaining {
		if err := ctx.Err(); err != nil {
			return nil, nil, err
		}
		cost := int64(base64.StdEncoding.EncodedLen(len(row.Raw)) + 2)
		if len(batch.Blocks) > 0 {
			cost++
		}
		if cost > maximum-encodedBytes || len(row.Raw) > DagMaxWire-decodedBytes {
			continue
		}
		// Decoding authenticated the exact immutable producer original for
		// this same source, epoch and proposal time. Operations and earlier
		// creators can change the work context and monetary state.
		record := row.financialDagRecord
		if next.source.hasProtocol() {
			if err := record.verifyProtocolWork(ctx, next.money.Protocol, next.anchor); err != nil {
				if ctx.Err() != nil {
					return nil, nil, ctx.Err()
				}
				return nil, nil, err
			}
		}
		trial := next.clone()
		for key, value := range next.pending {
			trial.pending[key] = value
		}
		if err = trial.admit(ctx, record, &row.payments); err != nil {
			if ctx.Err() != nil {
				return nil, nil, ctx.Err()
			}
			// Competing creator sequences, unavailable descendants and active
			// window limits may exclude a block after another block wins.
			continue
		}
		next = trial
		batch.Blocks = append(batch.Blocks, base64.StdEncoding.EncodeToString(row.Raw))
		encodedBytes += cost
		decodedBytes += len(row.Raw)
	}
	if len(batch.Blocks)+len(batch.Operations) == 0 {
		return cutFallback, cutFallbackCandidate, nil
	}
	if _, err := next.commitment(); err != nil {
		return nil, nil, err
	}
	raw := canonical(batch)
	if int64(len(raw)) != encodedBytes || int64(len(raw)) > maximum {
		return nil, nil, errFinancialDag
	}
	return raw, next, nil
}

// The outer package is unsigned scheduling metadata. Only public-v2 packages
// may be rebased; producer/account/fee/ballot originals stay byte-identical.
// Finalize/Process still demand the proposer's exact resulting commitment.
func rebaseFinancialProtocolPackage(execution *financialDagExecution, raw []byte) (financialDagBatch, []byte, error) {
	batch, before, err := readFinancialProtocolPackage(execution, raw)
	if err != nil {
		return financialDagBatch{}, nil, err
	}
	sequence := execution.checkpoint + 1
	if batch.Previous == before && batch.Sequence == sequence {
		return batch, raw, nil
	}
	batch.Previous, batch.Sequence = before, sequence
	return batch, canonical(batch), nil
}

// CheckTx only needs the canonical rebased size. The strict decoder ensures the
// original length already accounts for every field outside the two replaced.
func rebaseFinancialProtocolPackageSize(execution *financialDagExecution, raw []byte) (financialDagBatch, int, error) {
	batch, before, err := readFinancialProtocolPackage(execution, raw)
	if err != nil {
		return financialDagBatch{}, 0, err
	}
	previous, oldSequence := batch.Previous, batch.Sequence
	sequence := execution.checkpoint + 1
	if previous == before && oldSequence == sequence {
		return batch, len(raw), nil
	}
	batch.Previous, batch.Sequence = before, sequence
	if len(previous) > len(before) {
		// Keep arbitrary previous values admissible without allocating a large
		// temporary just to measure the discarded string.
		return batch, len(canonical(batch)), nil
	}
	wireBytes := len(raw) + len(canonical(before)) - len(canonical(previous))
	wireBytes += len(strconv.FormatUint(sequence, 10)) - len(strconv.FormatUint(oldSequence, 10))
	return batch, wireBytes, nil
}

func readFinancialProtocolPackage(execution *financialDagExecution, raw []byte) (financialDagBatch, string, error) {
	batch, err := decodeFinancialDagBatch(raw)
	if err != nil || !execution.source.hasProtocol() || batch.Schema != "gg.financial-dag.batch.v2" ||
		batch.GenesisHash != execution.anchor || batch.SourceHash != execution.source.hash() {
		return financialDagBatch{}, "", errFinancialProtocol
	}
	before, err := execution.commitmentHash()
	if err != nil {
		return financialDagBatch{}, "", err
	}
	return batch, before, nil
}
