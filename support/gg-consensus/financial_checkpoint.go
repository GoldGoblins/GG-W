//go:build !js

package main

import (
	"bytes"
	"context"
	"errors"
	"io"
	"path/filepath"
	"strconv"
	"time"
)

var errFinancialCheckpointData = errors.New("GG_FINANCIAL_CHECKPOINT_DATA")
var errFinancialCheckpointAncestry = errors.New("GG_FINANCIAL_CHECKPOINT_ANCESTRY_REQUIRED")

const financialCheckpointSchema = "gg.financial.execution-checkpoint.v1"
const financialCheckpointWindowSchema = "gg.financial.execution-checkpoint.v2"
const financialCheckpointWindowFile = "state-window.json"
const financialCheckpointWindowMax = HistoryLimit * dagArchiveHeaderLimit

type financialCheckpointFrontiers struct {
	Receipts [64]string `json:"receipt_peaks"`
	Closed   [64]string `json:"closed_peaks"`
}

// Readers supply content-addressed, read-consistent public nodes. A caller
// that keeps the returned execution must retain ownership of those readers.
type financialCheckpointReaders struct {
	account  func(string) (financialAccountNode, error)
	registry func(string) (protocolRegistryNode, error)
	dag      func(string) (dagHistoryBody, error)
	lineage  func(string) (dagHistoryBody, error)
}

type financialExecutionCheckpoint struct {
	Certificate     dagArchiveCertificate        `json:"certificate"`
	Frontiers       financialCheckpointFrontiers `json:"frontiers"`
	Schema          string                       `json:"schema"`
	StateWindowHash string                       `json:"state_window_hash,omitempty"`
}

func (checkpoint financialExecutionCheckpoint) validSchema() bool {
	return checkpoint.Schema == financialCheckpointSchema && checkpoint.StateWindowHash == "" ||
		checkpoint.Schema == financialCheckpointWindowSchema && pubPattern.MatchString(checkpoint.StateWindowHash)
}

func financialCheckpointWindowFirstHeight(last int64) int64 {
	return max(int64(0), last-(HistoryLimit-1))
}

func validateFinancialCheckpointStateWindow(window []State, terminal State, genesis Genesis, anchor string) error {
	first := financialCheckpointWindowFirstHeight(terminal.Height)
	if len(window) == 0 || len(window) > HistoryLimit || int64(len(window)) != terminal.Height-first+1 {
		return errFinancialCheckpointData
	}
	for index, state := range window {
		if state.Height != first+int64(index) || validateState(state, genesis, anchor) != nil {
			return errFinancialCheckpointData
		}
	}
	if !bytes.Equal(canonical(window[len(window)-1]), canonical(terminal)) {
		return errFinancialCheckpointData
	}
	return nil
}

// Uses the checked node links and also verifies the complete AVL shape and key
// ordering. Reaching a child is required even if no present query needs it.
func walkFinancialCheckpointHistory(ctx context.Context, tree dagHistory, expected uint64, visit func(dagHistoryBody) error) error {
	var visited uint64
	var walk func(dagHistoryRef, string, string, int) (int, error)
	walk = func(ref dagHistoryRef, lower, upper string, depth int) (int, error) {
		if err := ctx.Err(); err != nil {
			return 0, err
		}
		if ref.id() == DagZero {
			return 0, nil
		}
		if depth >= 64 || visited >= expected {
			return 0, errFinancialCheckpointData
		}
		node, err := tree.load(ref)
		if err != nil {
			return 0, err
		}
		key := node.body.Key
		if key <= lower || upper != "" && key >= upper {
			return 0, errFinancialCheckpointData
		}
		visited++
		left, err := walk(node.left, lower, key, depth+1)
		if err != nil {
			return 0, err
		}
		if err = visit(node.body); err != nil {
			return 0, err
		}
		right, err := walk(node.right, key, upper, depth+1)
		if err != nil {
			return 0, err
		}
		if left-right > 1 || right-left > 1 || node.body.Height != max(left, right)+1 {
			return 0, errFinancialCheckpointData
		}
		return node.body.Height, nil
	}
	if _, err := walk(tree.root, "", "", 0); err != nil {
		return err
	}
	if visited != expected {
		return errFinancialCheckpointData
	}
	return nil
}

func loadFinancialCheckpointHistory(ctx context.Context, execution *financialDagExecution, value financialDagCommitment, readers financialCheckpointReaders, ownedAudited bool) error {
	tree := func(root string, read func(string) (dagHistoryBody, error)) dagHistory {
		return dagHistory{root: dagHistoryRef{hash: root}, read: read, segmented: true, protocol: true}
	}
	if readers.lineage == nil {
		readers.lineage = readers.dag
	}
	execution.history = tree(value.IndexRoot, readers.dag)
	execution.lineage = tree(value.LineageRoot, readers.lineage)
	execution.summaries = tree(value.SummaryIndex, readers.dag)
	validateLineage := func(node dagHistoryBody) error {
		if node.Value.Record == nil || uint64(node.Value.Record.Rank) > value.LastRank {
			return errFinancialCheckpointData
		}
		return recoveryWork(ctx, 1, nil)
	}
	if ownedAudited {
		root, err := execution.lineage.load(execution.lineage.root)
		if err != nil {
			return err
		}
		if (root == nil) != (value.Blocks == 0) {
			return errFinancialCheckpointData
		}
		if root != nil {
			if err := validateLineage(root.body); err != nil {
				return err
			}
		}
	} else if err := walkFinancialCheckpointHistory(ctx, execution.lineage, value.Blocks, validateLineage); err != nil {
		return err
	}
	var records, activeBytes uint64
	if err := walkFinancialCheckpointHistory(ctx, execution.history, 2*uint64(value.ActiveBlocks), func(node dagHistoryBody) error {
		if record := node.Value.Record; record != nil {
			records++
			bytes := uint64(record.WireBytes)
			if record.Index > value.ActiveBlocks || uint64(record.Rank) > value.LastRank || bytes > value.ActiveBytes-activeBytes {
				return errFinancialCheckpointData
			}
			activeBytes += bytes
			leaf, exists, err := execution.history.get(historyOrderKey(record.Index))
			if err != nil || !exists || leaf.Order == nil || leaf.Order.Hash != record.Hash {
				return errFinancialCheckpointData
			}
			old, exists, err := execution.lineage.get(node.Key)
			if err != nil || !exists || old.Record == nil || *old.Record != *record {
				return errFinancialCheckpointData
			}
			return nil
		}
		leaf := node.Value.Order
		if leaf == nil || uint64(leaf.Index) != execution.order.count+1 || leaf.Index > value.ActiveBlocks {
			return errFinancialCheckpointData
		}
		execution.order.append(*leaf)
		return nil
	}); err != nil {
		return err
	}
	if records != uint64(value.ActiveBlocks) || activeBytes != value.ActiveBytes ||
		execution.order.count != uint64(value.ActiveBlocks) || execution.order.root() != value.ActiveOrderRoot {
		return errFinancialCheckpointData
	}
	return walkFinancialCheckpointHistory(ctx, execution.summaries, uint64(value.ActiveBlocks), func(node dagHistoryBody) error {
		leaf := node.Value.Order
		if leaf == nil || leaf.Index > value.ActiveBlocks {
			return errFinancialCheckpointData
		}
		order, exists, err := execution.history.get(node.Key)
		if err != nil || !exists || order.Order == nil || leaf.Producer != order.Order.Producer ||
			leaf.ProducerKey != order.Order.ProducerKey || leaf.Sequence != order.Order.Sequence ||
			leaf.Transactions != order.Order.Transactions {
			return errFinancialCheckpointData
		}
		return nil
	})
}

// Recover the data needed for the next deterministic application transition.
// Original history, old receipt availability and the SDK signing state have
// their own admission requirements. A checkpoint does not confer those.
func rehydrateFinancialExecutionCheckpoint(ctx context.Context, checkpoint financialExecutionCheckpoint,
	pin financialArchiveCommand, read financialCheckpointReaders) (*financialDagExecution, error) {
	return rehydrateFinancialExecutionCheckpointMode(ctx, checkpoint, pin, read, false)
}

// The caller verifies the private audit receipt and exact original ancestry before
// reusing this cut. Historical nodes still pass their normal checks on each read.
func rehydrateOwnedAuditedExecutionCheckpoint(ctx context.Context, checkpoint financialExecutionCheckpoint,
	pin financialArchiveCommand, read financialCheckpointReaders) (*financialDagExecution, error) {
	return rehydrateFinancialExecutionCheckpointMode(ctx, checkpoint, pin, read, true)
}

func rehydrateFinancialExecutionCheckpointMode(ctx context.Context, checkpoint financialExecutionCheckpoint,
	pin financialArchiveCommand, read financialCheckpointReaders, ownedAudited bool) (*financialDagExecution, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	if !checkpoint.validSchema() || !publicFinancialProtocol(pin.Genesis) ||
		read.account == nil || read.registry == nil || read.dag == nil || ownedAudited && read.lineage == nil {
		return nil, errFinancialCheckpointData
	}
	cert, _, err := checkedFinancialArchiveCertificate(checkpoint.Certificate, pin)
	if err != nil {
		return nil, err
	}
	state := cert.State
	value := *state.FinancialDAG
	if state.AccountTree == nil || value.Schema != "gg.financial-dag.commitment.v5" {
		return nil, errFinancialCheckpointData
	}
	accounts, err := loadFinancialCheckpointAccountTreeMode(ctx, pin.Genesis, pin.GenesisHash, *state.AccountTree, read.account, ownedAudited, stateSupplyRules(state.Protocol))
	if err != nil {
		return nil, err
	}
	protocol, err := loadFinancialCheckpointProtocolMode(ctx, pin.Genesis, pin.GenesisHash, state, read.registry, ownedAudited)
	if err != nil {
		return nil, err
	}
	execution, err := newFinancialDagExecution(pin.Genesis, pin.GenesisHash, *pin.Genesis.FinancialDAG)
	if err != nil {
		return nil, err
	}
	rank, err := strconv.ParseUint(value.EpochBaseRank, 10, 64)
	when, validTime := dagDecimalNs(value.TimeNs)
	if err != nil || !validTime {
		return nil, errFinancialCheckpointData
	}
	execution.money = financialMoneyState{AccountRoot: value.AccountRoot, GenesisHash: pin.GenesisHash, Tree: &accounts, Protocol: protocol}
	execution.epoch, execution.epochAnchor, execution.rankBase, execution.lastRank = value.Epoch, value.LastCut, rank, value.LastRank
	execution.blocks, execution.operations, execution.activeBlocks = value.Blocks, value.Operations, value.ActiveBlocks
	execution.activeBytes, execution.rawBytes, execution.attempts = value.ActiveBytes, value.RawBytes, value.Attempts
	execution.applied, execution.rejected, execution.checkpoint = value.Applied, value.Rejected, value.Checkpoint
	execution.previous, execution.timeNs = value.Previous, when
	execution.receipts = dagClosedSegments{count: value.Blocks, peaks: checkpoint.Frontiers.Receipts}
	execution.closed = dagClosedSegments{count: value.Epoch - 1, peaks: checkpoint.Frontiers.Closed}
	if err := loadFinancialCheckpointHistory(ctx, execution, value, read, ownedAudited); err != nil {
		return nil, err
	}
	validateProducerHead := func(_ string, raw []byte) error {
		var current protocolProducerRecord
		if decodeStrict(raw, &current) != nil {
			return errFinancialCheckpointData
		}
		if current.Sequence == 0 {
			return nil
		}
		parent, exists, err := execution.lineage.get("b/" + current.Head)
		if err != nil || !exists || parent.Record == nil || parent.Record.Rank != int64(current.Rank) {
			return errFinancialCheckpointData
		}
		return nil
	}
	producers := execution.money.Protocol.producers
	if ownedAudited {
		node, _, _, err := producers.load(ctx, producers.root, "", "")
		if err != nil {
			return nil, err
		}
		if node != nil {
			if err := validateProducerHead(node.Key, node.Value); err != nil {
				return nil, err
			}
		}
	} else if err := producers.walk(ctx, producers.root.link.Count, validateProducerHead); err != nil {
		return nil, err
	}
	// Reconstruction validates both frontier shapes and compares their roots as
	// part of the complete certified application State.
	actual, err := financialNativeState(state, execution, state.Height)
	if err != nil || !bytes.Equal(canonical(actual), canonical(state)) {
		return nil, errFinancialCheckpointData
	}
	return execution, ctx.Err()
}

type financialCheckpointCommand struct {
	Directory                string  `json:"directory"`
	HistoryRoot              string  `json:"history_root,omitempty"`
	Genesis                  Genesis `json:"genesis"`
	GenesisHash              string  `json:"genesis_hash"`
	MinimumCertificateHeight int64   `json:"minimum_certificate_height"`
	MinimumCertificateBlock  string  `json:"minimum_certificate_block,omitempty"`
}

func (request financialCheckpointCommand) valid() bool {
	return request.MinimumCertificateHeight > 0 && filepath.IsAbs(request.Directory) &&
		filepath.Clean(request.Directory) == request.Directory && publicFinancialProtocol(request.Genesis) &&
		validateGenesis(request.Genesis, request.GenesisHash) == nil
}

func (request financialCheckpointCommand) pin() financialArchiveCommand {
	return financialArchiveCommand{Genesis: request.Genesis, GenesisHash: request.GenesisHash,
		MinimumCertificateHeight: request.MinimumCertificateHeight, MinimumCertificateBlock: request.MinimumCertificateBlock}
}

func readFinancialCheckpointFile(directory, name string, limit int64) ([]byte, error) {
	file, info, err := checkedSegmentFile(filepath.Join(directory, name), false, limit)
	if err != nil {
		return nil, errFinancialCheckpointData
	}
	raw, readErr := io.ReadAll(io.LimitReader(file, limit+1))
	closeErr := file.Close()
	if readErr != nil || closeErr != nil || int64(len(raw)) != info.Size() {
		return nil, errFinancialCheckpointData
	}
	return raw, nil
}

func readFinancialCheckpointStateWindow(request financialCheckpointCommand, checkpoint financialExecutionCheckpoint) ([]State, error) {
	if checkpoint.Schema == financialCheckpointSchema {
		return nil, nil
	}
	raw, err := readFinancialCheckpointFile(request.Directory, financialCheckpointWindowFile, financialCheckpointWindowMax)
	if err != nil {
		return nil, err
	}
	return decodeFinancialCheckpointStateWindow(raw, request, checkpoint)
}

func decodeFinancialCheckpointStateWindow(raw []byte, request financialCheckpointCommand, checkpoint financialExecutionCheckpoint) ([]State, error) {
	var window []State
	if len(raw) > financialCheckpointWindowMax || hashHex(raw) != checkpoint.StateWindowHash || decodeStrictLimited(raw, &window, HistoryLimit, 64) != nil ||
		!streamCanonicalEqual(raw, window) || validateFinancialCheckpointStateWindow(window, checkpoint.Certificate.State, request.Genesis, request.GenesisHash) != nil {
		return nil, errFinancialCheckpointData
	}
	return window, nil
}

func runFinancialCheckpointCommand(raw []byte) (result map[string]any, failure error) {
	var request financialCheckpointCommand
	if len(raw) > 512*1024 || decodeStrict(raw, &request) != nil || !request.valid() {
		return nil, errFinancialCheckpointData
	}
	finish, err := financialHistoryReadDirectory(request.Directory)
	if err != nil {
		return nil, errFinancialCheckpointData
	}
	defer func() {
		if err := finish(); err != nil && failure == nil {
			result, failure = nil, errFinancialCheckpointData
		}
	}()
	manifest, err := readFinancialCheckpointFile(request.Directory, "manifest.json", dagArchiveHeaderLimit+16*1024)
	var checkpoint financialExecutionCheckpoint
	if err != nil || decodeStrictLimited(manifest, &checkpoint, MaxBlockTxs, 64) != nil ||
		!bytes.Equal(manifest, canonical(checkpoint)) {
		return nil, errFinancialCheckpointData
	}
	if request.HistoryRoot == "" && request.MinimumCertificateBlock != "" &&
		request.MinimumCertificateHeight <= checkpoint.Certificate.State.Height {
		return nil, errFinancialCheckpointAncestry
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()
	if err := verifyStoredFinancialCheckpoint(ctx, request, checkpoint); err != nil {
		return nil, err
	}
	window, err := readFinancialCheckpointStateWindow(request, checkpoint)
	if err != nil {
		return nil, err
	}
	state := checkpoint.Certificate.State
	result = map[string]any{
		"schema": "gg.financial.execution-checkpoint.result.v1", "verified": true,
		"application_height": state.Height, "certificate_height": state.Height + 1, "state_root": state.StateRoot,
		"original_history_replayed": false, "validator_signing_state_restored": false,
	}
	if request.HistoryRoot != "" {
		proof, err := verifyFinancialCheckpointOriginals(context.Background(), request.HistoryRoot, checkpoint.Certificate, request.pin(), window...)
		if err != nil {
			return nil, err
		}
		result["original_journal_verified_through"] = proof.through
		result["journal_sha256"] = proof.journal
		if len(proof.history) > 0 {
			result["historical_states_verified"] = len(proof.history)
		}
	}
	return result, nil
}

func verifyStoredFinancialCheckpoint(ctx context.Context, request financialCheckpointCommand, checkpoint financialExecutionCheckpoint) error {
	accountRules, err := financialAccountStorageRulesFor(request.Genesis, request.GenesisHash)
	if err != nil {
		return err
	}
	registryRules, err := protocolRulesIndex(request.Genesis, request.GenesisHash)
	if err != nil {
		return err
	}
	read := func(kind, hash string, limit int64) ([]byte, error) {
		if !pubPattern.MatchString(hash) {
			return nil, errFinancialCheckpointData
		}
		return readFinancialCheckpointFile(request.Directory, kind+"-"+hash+".json", limit)
	}
	readers := financialCheckpointReaders{
		account: func(hash string) (financialAccountNode, error) {
			raw, err := read("account", hash, financialAccountNodeMaxBytes)
			if err != nil {
				return financialAccountNode{}, err
			}
			return decodeFinancialStoredAccount(hash, raw, accountRules)
		},
		registry: func(hash string) (protocolRegistryNode, error) {
			raw, err := read("registry", hash, 2*16384+2048)
			if err != nil {
				return protocolRegistryNode{}, err
			}
			return decodeStoredProtocolRegistry(hash, raw, registryRules)
		},
		dag: func(hash string) (dagHistoryBody, error) {
			var body dagHistoryBody
			raw, err := read("dag", hash, dagMetadataNodeMax)
			if err != nil || decodeStrict(raw, &body) != nil || !bytes.Equal(raw, canonical(body)) {
				return dagHistoryBody{}, errFinancialCheckpointData
			}
			return body, nil // dagHistory.load authenticates the hash and typed contents.
		},
	}
	_, err = rehydrateFinancialExecutionCheckpoint(ctx, checkpoint, request.pin(), readers)
	return err
}
