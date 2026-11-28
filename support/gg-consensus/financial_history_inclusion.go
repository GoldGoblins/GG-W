//go:build !js

package main

import (
	"bytes"
	"context"
	"encoding/base64"
	"errors"
	"slices"

	cmtstore "github.com/cometbft/cometbft/store"
	"github.com/cometbft/cometbft/types"
)

const financialHistoryDetailedWindowLimit = 128

var (
	errFinancialHistoryInclusionRange    = errors.New("GG_FINANCIAL_HISTORY_INCLUSION_RANGE")
	errFinancialHistoryInclusionOriginal = errors.New("GG_FINANCIAL_HISTORY_INCLUSION_ORIGINAL")
)

type financialHistoryInclusionRow struct {
	Applied       int     `json:"applied"`
	Block         string  `json:"block"`
	Height        int64   `json:"height"`
	Index         uint64  `json:"index,string"`
	ProducerKey   string  `json:"producer_key"`
	Rejected      int     `json:"rejected"`
	TimeNs        string  `json:"time_ns"`
	AppliedRoutes [][]int `json:"applied_routes,omitempty"`
}

type financialHistoryInclusionPage struct {
	Blocks       []financialHistoryInclusionRow `json:"blocks"`
	Height       int64                          `json:"height"`
	RouteWallets []string                       `json:"route_wallets,omitempty"`
	Schema       string                         `json:"schema"`
	SDKWindow    []financialHistorySDKRow       `json:"sdk_window,omitempty"`
	StateRoot    string                         `json:"state_root"`
}

type financialHistoryInclusionSelector struct {
	financialRecentSelector
	IncludeSDKWindow bool     `json:"include_sdk_window,omitempty"`
	RouteWallets     []string `json:"route_wallets,omitempty"`
}

type financialHistorySDKRow struct {
	Height     int64  `json:"height"`
	TimeNs     string `json:"time_ns"`
	Kind       string `json:"kind"`
	DAGBlocks  int    `json:"dag_blocks"`
	Operations int    `json:"operations"`
}

type financialHistoryInclusionTarget struct {
	archive financialReceiptArchive
	applied []string
	row     int
}

func financialHistoryWalletIndex(wallets []string) (map[string]int, error) {
	if wallets == nil {
		return nil, nil
	}
	if len(wallets) < 2 || len(wallets) > 5 {
		return nil, errFinancialHistoryQuery
	}
	index := make(map[string]int, len(wallets))
	for i, wallet := range wallets {
		if _, duplicate := index[wallet]; duplicate || !financialAccountAddress(wallet) {
			return nil, errFinancialHistoryQuery
		}
		index[wallet] = i
	}
	return index, nil
}

// The caller has already authenticated the summary against the certificate.
// Retain only applied transaction IDs while walking the signed SDK headers.
func financialHistoryAppliedReceipts(ctx context.Context, archive financialReceiptArchive) ([]string, error) {
	if len(archive.Receipts) != archive.Summary.Transactions ||
		sealFinancialReceiptRoot(archive.Summary, financialReceiptTreeRoot(archive.Receipts)) != archive.Summary.ReceiptsRoot {
		return nil, errFinancialReceipt
	}
	ids := make([]string, len(archive.Receipts))
	applied := 0
	for i, leaf := range archive.Receipts {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		if leaf.Index != i || leaf.ContextHash != archive.Summary.ContextHash || leaf.Schema != "gg.financial.receipt.v3" ||
			!pubPattern.MatchString(leaf.TransactionID) {
			return nil, errFinancialReceipt
		}
		if leaf.Outcome == "APPLIED" {
			ids[i] = leaf.TransactionID
			applied++
		}
	}
	if applied != archive.Summary.Applied {
		return nil, errFinancialReceipt
	}
	return ids, nil
}

func financialHistoryPaymentRoutes(ctx context.Context, genesis Genesis, anchor string, payments []Envelope, applied []string, wallets map[string]int) ([][]int, error) {
	if len(payments) != len(applied) {
		return nil, errFinancialReceipt
	}
	routes := make([][]int, len(wallets))
	for i := range routes {
		routes[i] = make([]int, len(wallets))
	}
	for i, id := range applied {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		if id == "" {
			continue
		}
		payment := payments[i]
		original := canonical(payment)
		if len(original) > MaxTxBytes || financialIntentID(original) != id {
			return nil, errFinancialReceipt
		}
		from, hasSender := wallets[payment.Body.Sender]
		to, hasRecipient := wallets[payment.Body.Recipient]
		if hasSender && hasRecipient {
			if _, err := validateEnvelopeValue(payment, genesis, anchor); err != nil {
				return nil, errFinancialReceipt
			}
			routes[from][to]++
		}
	}
	return routes, nil
}

// The certificate proves the requested DAG membership. The time must also be
// proved independently by following SDK header hashes back to the exact SDK
// block whose DataHash commits the selected original batch.
func (store *financialStore) historyInclusion(ctx context.Context, root string, certificate dagArchiveCertificate, selector financialHistoryInclusionSelector, borrowed *cmtstore.BlockStore) (result financialHistoryInclusionPage, failure error) {
	state, genesis := certificate.State, certificate.Genesis
	if state.FinancialDAG == nil || selector.Start < 1 || selector.Start > state.FinancialDAG.Blocks ||
		selector.Limit < 1 || selector.Limit > 16 {
		return result, errFinancialHistoryQuery
	}
	wallets, err := financialHistoryWalletIndex(selector.RouteWallets)
	if err != nil {
		return result, err
	}
	signed, _, err := verifyFinancialCertificate(certificate.packet())
	if err != nil {
		return result, err
	}
	read, release, head, err := store.protocolQueryReadSnapshot(ctx)
	if err != nil {
		return result, err
	}
	defer release()
	required := func(key string) ([]byte, error) { return store.history.requiredRead(ctx, read, key) }
	result = financialHistoryInclusionPage{Schema: "gg.financial.history-inclusion.v1", Height: state.Height,
		StateRoot: state.StateRoot, RouteWallets: selector.RouteWallets, Blocks: make([]financialHistoryInclusionRow, 0, selector.Limit)}
	targets := make(map[int64][]financialHistoryInclusionTarget)
	oldest := signed.Height
	var newest int64
	for position := selector.Start; position <= state.FinancialDAG.Blocks && len(result.Blocks) < selector.Limit; position++ {
		archive, err := store.financialArchiveAtPosition(ctx, read, state, genesis, position)
		if err != nil {
			return financialHistoryInclusionPage{}, err
		}
		if archive.Height < 1 || archive.Height >= signed.Height {
			return financialHistoryInclusionPage{}, errFinancialHistoryInclusionRange
		}
		proof, err := store.proveFinancialBlock(ctx, read, state, genesis, archive)
		if err != nil {
			return financialHistoryInclusionPage{}, err
		}
		result.Blocks = append(result.Blocks, financialHistoryInclusionRow{
			Block: proof.Context.BlockHash, Index: proof.Context.OrderIndex, Height: archive.Height,
			ProducerKey: proof.Creator.Key,
			Applied:     proof.Summary.Applied, Rejected: proof.Summary.Rejected,
		})
		var applied []string
		if wallets != nil {
			applied, err = financialHistoryAppliedReceipts(ctx, archive)
			if err != nil {
				return financialHistoryInclusionPage{}, err
			}
		}
		archive.Receipts = nil
		targets[archive.Height] = append(targets[archive.Height], financialHistoryInclusionTarget{
			archive: archive, applied: applied, row: len(result.Blocks) - 1,
		})
		oldest = min(oldest, archive.Height)
		newest = max(newest, archive.Height)
	}
	// The optional SDK timeline includes journal bodies and grows with the
	// span of the requested positions. A later certificate only adds header
	// links, which are streamed under the existing query deadline below.
	if selector.IncludeSDKWindow && newest-oldest >= financialHistoryDetailedWindowLimit {
		return financialHistoryInclusionPage{}, errFinancialHistoryInclusionRange
	}
	if borrowed != nil {
		origin := int64(0)
		if head.Recovery != nil && head.Recovery.Complete {
			origin = head.Recovery.Height
		}
		if signed.Height-oldest > 4096 || signed.Height-1 > origin && borrowed.Base() > max(origin+1, oldest) {
			return financialHistoryInclusionPage{}, errFinancialLiveHistoryUnavailable
		}
	}
	load, _, closeHeaders, _, err := financialSDKHeaderSourceWithBlockStore(root, required, head, signed.Height-1, borrowed)
	if err != nil {
		return financialHistoryInclusionPage{}, err
	}
	defer func() {
		if err := closeHeaders(); err != nil && failure == nil {
			result, failure = financialHistoryInclusionPage{}, errFinancialSDKBinding
		}
	}()
	next := signed.Header
	for height := signed.Height - 1; height >= oldest; height-- {
		if err := ctx.Err(); err != nil {
			return financialHistoryInclusionPage{}, err
		}
		raw, err := load(height)
		if err != nil {
			return financialHistoryInclusionPage{}, err
		}
		header, err := checkedFinancialSDKHeader(raw, genesis, height)
		if err != nil || !bytes.Equal(next.LastBlockID.Hash, header.Hash()) || !next.Time.After(header.Time) {
			return financialHistoryInclusionPage{}, errFinancialSDKBinding
		}
		archives := targets[height]
		include := selector.IncludeSDKWindow && height <= newest
		if len(archives) > 0 || include {
			journal, err := required(financialHeightKey(height))
			if err != nil {
				return financialHistoryInclusionPage{}, err
			}
			var row financialHistorySDKRow
			if len(archives) > 0 {
				row, err = authenticateFinancialInclusionBatch(ctx, genesis, header, next, journal, archives, wallets, result.Blocks)
			} else {
				row, err = authenticateInterveningSDKBlock(ctx, genesis, certificate.GenesisHash, header, next, journal)
			}
			if err != nil {
				return financialHistoryInclusionPage{}, err
			}
			for _, target := range archives {
				result.Blocks[target.row].TimeNs = row.TimeNs
			}
			if include {
				result.SDKWindow = append(result.SDKWindow, row)
			}
		}
		next = header
	}
	slices.Reverse(result.SDKWindow)
	return result, nil
}

// Only the committed transaction is classified. An empty SDK block can still
// advance application time or affect epoch processing.
func authenticateInterveningSDKBlock(ctx context.Context, genesis Genesis, anchor string, header, next *types.Header, journal []byte) (financialHistorySDKRow, error) {
	if err := ctx.Err(); err != nil {
		return financialHistorySDKRow{}, err
	}
	entry, err := checkedFinancialJournalHeader(journal, header.Height)
	if err != nil || financialSDKJournalBinding(header, next, entry, State{Height: entry.Height, StateRoot: entry.After}) != nil {
		return financialHistorySDKRow{}, errFinancialSDKBinding
	}
	row := financialHistorySDKRow{Height: entry.Height, TimeNs: entry.TimeNs}
	if bytes.Equal(entry.Transaction, []byte("null")) {
		row.Kind = "EMPTY"
		return row, nil
	}
	source := genesis.FinancialDAG.hash()
	if isDagBatch(entry.Transaction) {
		batch, err := decodeFinancialDagBatch(entry.Transaction)
		if err != nil || batch.Schema != "gg.financial-dag.batch.v2" ||
			batch.GenesisHash != anchor || batch.SourceHash != source ||
			batch.Sequence == 0 || !pubPattern.MatchString(batch.Previous) ||
			batch.Blocks == nil || len(batch.Blocks) != 0 ||
			len(batch.Operations) == 0 || len(batch.Operations) > protocolMaxOperations {
			// A financial DAG batch inside the requested range would have a
			// requested DAG position and must take the endpoint proof path.
			return financialHistorySDKRow{}, errFinancialHistoryInclusionOriginal
		}
		row.Kind, row.Operations = "OPERATIONS_ONLY", len(batch.Operations)
		return row, nil
	}
	var cut financialDagCut
	if len(entry.Transaction) > 1024 || decodeStrict(entry.Transaction, &cut) != nil ||
		!streamCanonicalEqual(entry.Transaction, cut) ||
		cut.Schema != "gg.financial-dag.cut.v1" || cut.Genesis != anchor || cut.SourceHash != source ||
		cut.Epoch == 0 || !pubPattern.MatchString(cut.Before) {
		return financialHistorySDKRow{}, errFinancialHistoryInclusionOriginal
	}
	row.Kind = "CUT"
	return row, nil
}

// Parse the exact original journal package once for each distinct SDK height,
// even when the requested page contains several DAG blocks from that package.
func authenticateFinancialInclusionBatch(ctx context.Context, genesis Genesis, header, next *types.Header, journal []byte, archives []financialHistoryInclusionTarget, wallets map[string]int, rows []financialHistoryInclusionRow) (financialHistorySDKRow, error) {
	base := archives[0].archive
	entry, batch, err := checkedFinancialJournalEntry(journal, base, genesis)
	if err != nil || financialSDKJournalBinding(header, next, entry, State{Height: entry.Height, StateRoot: entry.After}) != nil {
		return financialHistorySDKRow{}, errFinancialSDKBinding
	}
	wanted := make(map[string]financialHistoryInclusionTarget, len(archives))
	for _, target := range archives {
		archive := target.archive
		if archive.Context.Checkpoint != base.Context.Checkpoint || archive.Context.Epoch != base.Context.Epoch {
			return financialHistorySDKRow{}, errFinancialHistoryInclusionOriginal
		}
		wanted[archive.Context.BlockHash] = target
	}
	remaining := DagMaxWire
	for _, encoded := range batch.Blocks {
		if err := ctx.Err(); err != nil {
			return financialHistorySDKRow{}, err
		}
		if len(encoded) > base64.StdEncoding.EncodedLen(remaining) {
			return financialHistorySDKRow{}, errFinancialHistoryInclusionOriginal
		}
		wire, err := base64.StdEncoding.Strict().DecodeString(encoded)
		if err != nil || len(wire) > remaining {
			return financialHistorySDKRow{}, errFinancialHistoryInclusionOriginal
		}
		remaining -= len(wire)
		record, err := decodeFinancialProtocolBlock(ctx, wire, *genesis.FinancialDAG, batch.GenesisHash,
			base.Context.Epoch, header.Time.UnixNano())
		if err != nil {
			return financialHistorySDKRow{}, err
		}
		if target, ok := wanted[record.Hash]; ok {
			if wallets != nil {
				routes, err := financialHistoryPaymentRoutes(ctx, genesis, batch.GenesisHash, record.Block.Body.Payments, target.applied, wallets)
				if err != nil {
					return financialHistorySDKRow{}, err
				}
				rows[target.row].AppliedRoutes = routes
			}
			delete(wanted, record.Hash)
		}
	}
	if len(wanted) > 0 {
		return financialHistorySDKRow{}, errFinancialHistoryInclusionOriginal
	}
	return financialHistorySDKRow{Height: entry.Height, TimeNs: entry.TimeNs, Kind: "FINANCIAL_DAG",
		DAGBlocks: len(batch.Blocks), Operations: len(batch.Operations)}, nil
}
