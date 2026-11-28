//go:build !js

package main

import (
	"bytes"
	"context"
	"errors"
	"io"
	"os"
	"path/filepath"
)

var (
	errFinancialCheckpointDestination = errors.New("GG_FINANCIAL_CHECKPOINT_DESTINATION")
	errFinancialCheckpointBudget      = errors.New("GG_FINANCIAL_CHECKPOINT_BUDGET")
)

type financialCheckpointCreateCommand struct {
	financialCheckpointCommand
	ArchivePath  string `json:"archive_path"`
	MaximumBytes uint64 `json:"maximum_checkpoint_bytes"`
}

type financialCheckpointOutput struct {
	root       *os.Root
	bytes, max uint64
}

func (output *financialCheckpointOutput) put(name string, raw []byte, mayExist bool) error {
	file, err := output.root.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if mayExist && os.IsExist(err) {
		// Two committed DAG trees can refer to the same content-addressed node.
		old, openErr := output.root.Open(name)
		if openErr != nil {
			return errFinancialCheckpointDestination
		}
		data, readErr := io.ReadAll(io.LimitReader(old, int64(len(raw))+1))
		if closeErr := old.Close(); readErr != nil || closeErr != nil || !bytes.Equal(raw, data) {
			return errFinancialCheckpointDestination
		}
		return nil
	}
	if err != nil {
		return errFinancialCheckpointDestination
	}
	if uint64(len(raw)) > output.max-output.bytes {
		_ = file.Close()
		return errFinancialCheckpointBudget
	}
	_, writeErr := file.Write(raw)
	syncErr := file.Sync()
	closeErr := file.Close()
	if writeErr != nil || syncErr != nil || closeErr != nil {
		return errFinancialCheckpointDestination
	}
	output.bytes += uint64(len(raw))
	return nil
}

func (output *financialCheckpointOutput) capture(ctx context.Context, cursor *financialArchiveReplay) error {
	state, execution := cursor.state, cursor.execution
	if cursor.accountScratch == nil || cursor.protocolScratch == nil || state.AccountTree == nil || state.FinancialDAG == nil {
		return errFinancialCheckpointData
	}
	if _, err := loadFinancialCheckpointAccountTree(ctx, execution.genesis, execution.anchor, *state.AccountTree,
		func(hash string) (financialAccountNode, error) {
			node, err := cursor.accountScratch.read(hash)
			if err == nil {
				err = output.put("account-"+hash+".json", canonical(node), true)
			}
			return node, err
		}, stateSupplyRules(state.Protocol)); err != nil {
		return err
	}
	if _, err := loadFinancialCheckpointProtocol(ctx, execution.genesis, execution.anchor, state,
		func(hash string) (protocolRegistryNode, error) {
			node, err := cursor.protocolScratch.read(hash)
			if err == nil {
				err = output.put("registry-"+hash+".json", canonical(node), true)
			}
			return node, err
		}); err != nil {
		return err
	}
	counts := []struct {
		tree  dagHistory
		count uint64
	}{
		{execution.history, 2 * uint64(execution.activeBlocks)},
		{execution.lineage, execution.blocks},
		{execution.summaries, uint64(execution.activeBlocks)},
	}
	for _, row := range counts {
		if err := walkFinancialCheckpointHistory(ctx, row.tree, row.count, func(node dagHistoryBody) error {
			return output.put("dag-"+historyDigest(node)+".json", canonical(node), true)
		}); err != nil {
			return err
		}
	}
	return ctx.Err()
}

func sameCheckpointDirectory(path string, created os.FileInfo) bool {
	current, err := os.Lstat(path)
	if err != nil || !current.IsDir() || current.Mode()&os.ModeSymlink != 0 || !os.SameFile(current, created) {
		return false
	}
	resolved, err := filepath.EvalSymlinks(path)
	return err == nil && filepath.IsAbs(path) && resolved == path
}

// Copy only reachable authenticated execution data from a replayed public
// archive. The manifest is written last so interrupted output is never ready.
func createFinancialCheckpoint(ctx context.Context, request financialCheckpointCreateCommand) (result map[string]any, failure error) {
	if !request.valid() || request.HistoryRoot != "" || !filepath.IsAbs(request.ArchivePath) || request.MaximumBytes == 0 || request.MaximumBytes > dagSegmentCounterMax {
		return nil, errFinancialCheckpointData
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	parent := filepath.Dir(request.Directory)
	checkParent, err := financialHistoryReadDirectory(parent)
	if err != nil {
		return nil, errFinancialCheckpointDestination
	}
	defer func() {
		if checkParent() != nil && failure == nil {
			result, failure = nil, errFinancialCheckpointDestination
		}
	}()
	input, info, err := openFinancialArchiveInput(request.ArchivePath)
	if err != nil {
		return nil, err
	}
	defer input.Close()
	if err := os.Mkdir(request.Directory, 0700); err != nil {
		return nil, errFinancialCheckpointDestination
	}
	created, err := os.Lstat(request.Directory)
	if err != nil || !sameCheckpointDirectory(request.Directory, created) {
		return nil, errFinancialCheckpointDestination
	}
	defer func() {
		if failure != nil && sameCheckpointDirectory(request.Directory, created) {
			if err := os.RemoveAll(request.Directory); err != nil {
				failure = errFinancialCheckpointDestination
			}
		}
	}()
	root, err := os.OpenRoot(request.Directory)
	if err != nil {
		return nil, errFinancialCheckpointDestination
	}
	defer root.Close()
	opened, err := root.Stat(".")
	if err != nil || !os.SameFile(created, opened) {
		return nil, errFinancialCheckpointDestination
	}
	output := financialCheckpointOutput{root: root, max: request.MaximumBytes}
	var checkpoint financialExecutionCheckpoint
	var ring [HistoryLimit]State
	ring[0] = initialState(request.Genesis, request.GenesisHash)
	retain := func(entry financialJournalEntry, _ []byte, cursor *financialArchiveReplay) error {
		ring[entry.Height%HistoryLimit] = copyState(cursor.state)
		return ctx.Err()
	}
	verified, err := readFinancialArchiveUsing(ctx, input, request.pin(), retain, func(cursor *financialArchiveReplay) error {
		checkpoint = financialExecutionCheckpoint{Schema: financialCheckpointWindowSchema, Frontiers: financialCheckpointFrontiers{
			Receipts: cursor.execution.receipts.peaks, Closed: cursor.execution.closed.peaks,
		}}
		return output.capture(ctx, cursor)
	})
	if err != nil {
		return nil, err
	}
	unchanged := unchangedFinancialArchive(input, info)
	if closeErr := input.Close(); !unchanged || closeErr != nil {
		return nil, errors.New("GG_FINANCIAL_ARCHIVE_CHANGED")
	}
	certificate, ok := verified["certificate"].(dagArchiveCertificate)
	if !ok {
		return nil, errFinancialCheckpointData
	}
	checkpoint.Certificate = certificate
	first, last := financialCheckpointWindowFirstHeight(certificate.State.Height), certificate.State.Height
	window := make([]State, 0, last-first+1)
	for height := first; height <= last; height++ {
		window = append(window, ring[height%HistoryLimit])
	}
	if err := validateFinancialCheckpointStateWindow(window, certificate.State, request.Genesis, request.GenesisHash); err != nil {
		return nil, err
	}
	windowRaw := canonical(window)
	if len(windowRaw) > financialCheckpointWindowMax {
		return nil, errFinancialCheckpointBudget
	}
	checkpoint.StateWindowHash = hashHex(windowRaw)
	if !sameCheckpointDirectory(request.Directory, created) {
		return nil, errFinancialCheckpointDestination
	}
	if err := verifyStoredFinancialCheckpoint(ctx, request.financialCheckpointCommand, checkpoint); err != nil {
		return nil, err
	}
	if err := output.put(financialCheckpointWindowFile, windowRaw, false); err != nil {
		return nil, err
	}
	if _, err := readFinancialCheckpointStateWindow(request.financialCheckpointCommand, checkpoint); err != nil {
		return nil, err
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	if err := output.put("manifest.pending", canonical(checkpoint), false); err != nil {
		return nil, err
	}
	if !sameCheckpointDirectory(request.Directory, created) ||
		financialHistoryPublish(filepath.Join(request.Directory, "manifest.pending"), filepath.Join(request.Directory, "manifest.json")) != nil {
		return nil, errFinancialCheckpointDestination
	}
	return map[string]any{
		"schema": "gg.financial.execution-checkpoint.result.v1", "verified": true,
		"application_height": certificate.State.Height, "certificate_height": certificate.State.Height + 1,
		"state_root": certificate.State.StateRoot, "checkpoint_bytes": output.bytes,
		"original_history_replayed": true, "validator_signing_state_restored": false,
	}, nil
}

func runFinancialCheckpointCreateCommand(raw []byte) (map[string]any, error) {
	var request financialCheckpointCreateCommand
	if len(raw) > 512*1024 || decodeStrictLimited(raw, &request, MaxBlockTxs, 64) != nil {
		return nil, errFinancialCheckpointData
	}
	return createFinancialCheckpoint(context.Background(), request)
}
