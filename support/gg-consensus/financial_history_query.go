//go:build !js

package main

import (
	"context"
	"encoding/json"
	"errors"
	"math/big"
	"path/filepath"
	"strconv"
	"time"

	cmtstore "github.com/cometbft/cometbft/store"
	"github.com/syndtr/goleveldb/leveldb"
	"github.com/syndtr/goleveldb/leveldb/opt"
)

const financialHistoryQuerySchema = "gg.financial.history-query.v1"
const financialHistoryQueryResultSchema = "gg.financial.history-query.result.v1"

var (
	errFinancialHistoryQuery       = errors.New("GG_FINANCIAL_HISTORY_QUERY")
	errFinancialHistoryQuerySource = errors.New("GG_FINANCIAL_HISTORY_QUERY_SOURCE")
	errFinancialHistoryQueryCert   = errors.New("GG_FINANCIAL_HISTORY_QUERY_CERTIFICATE")
)

type financialHistoryQuery struct {
	Action      string                 `json:"action"`
	Certificate *dagArchiveCertificate `json:"certificate,omitempty"`
	Genesis     Genesis                `json:"genesis"`
	GenesisHash string                 `json:"genesis_hash"`
	Root        string                 `json:"root"`
	Schema      string                 `json:"schema"`
	Selector    json.RawMessage        `json:"selector,omitempty"`
}

type financialHistoryQueryBlock struct {
	Block string `json:"block"`
}

type financialHistoryRecent struct {
	financialRecentBlocks
	Proofs []financialCertifiedBlock `json:"proofs"`
}

type financialHistoryOriginal struct {
	Block      string `json:"block"`
	Data       []byte `json:"data"`
	Schema     string `json:"schema"`
	TotalBytes int    `json:"total_bytes"`
	WireHash   string `json:"wire_hash"`
}

func (store *financialStore) paymentVolume(ctx context.Context, state State, genesis Genesis, selector financialVolumeSelector, pageBudget time.Duration) (financialVolumePage, error) {
	var page financialVolumePage
	if selector.Live || !publicFinancialProtocol(genesis) || state.FinancialDAG == nil || selector.Start == 0 ||
		selector.Start > state.FinancialDAG.Blocks || selector.Limit < 1 || selector.Limit > 64 ||
		(selector.Start == 1 && selector.Previous != "") || (selector.Start > 1 && !pubPattern.MatchString(selector.Previous)) {
		return page, errFinancialHistoryQuery
	}
	read, release, err := store.protocolQueryRead(ctx)
	if err != nil {
		return page, err
	}
	defer release()
	if selector.Start > 1 {
		archive, err := store.financialArchiveAtPosition(ctx, read, state, genesis, selector.Start-1)
		if err != nil || archive.Context.BlockHash != selector.Previous {
			return page, errFinancialHistoryQuerySource
		}
		if _, err := store.proveFinancialBlock(ctx, read, state, genesis, archive); err != nil {
			return page, err
		}
	}
	amount := new(big.Int)
	value := new(big.Int)
	page = financialVolumePage{Schema: "gg.financial.payment-volume.v1", Height: state.Height, StateRoot: state.StateRoot, Start: selector.Start}
	end := min(state.FinancialDAG.Blocks, selector.Start+uint64(selector.Limit)-1)
	started := time.Now()
	for position := selector.Start; position <= end; position++ {
		if position != selector.Start && time.Since(started) >= pageBudget {
			break
		}
		archive, err := store.financialArchiveAtPosition(ctx, read, state, genesis, position)
		if err != nil {
			return financialVolumePage{}, err
		}
		if _, err := store.proveFinancialBlock(ctx, read, state, genesis, archive); err != nil {
			return financialVolumePage{}, err
		}
		if archive.Summary.Applied > 0 {
			core, err := store.selectedProtocolCore(ctx, read, genesis, archive)
			if err != nil {
				return financialVolumePage{}, err
			}
			if len(core.Body.Payments) != archive.Summary.Transactions {
				return financialVolumePage{}, errFinancialReceipt
			}
			// The certified summary and its exact block identity establish the
			// all-applied case. Mixed blocks must also prove each included receipt.
			var applied []string
			if archive.Summary.Rejected != 0 {
				applied, err = financialHistoryAppliedReceipts(ctx, archive)
				if err != nil {
					return financialVolumePage{}, err
				}
			}
			for i, payment := range core.Body.Payments {
				if err := ctx.Err(); err != nil {
					return financialVolumePage{}, err
				}
				if applied != nil && applied[i] == "" {
					continue
				}
				atomic, err := strconv.ParseUint(payment.Body.Amount, 10, 64)
				if err != nil || atomic == 0 || (applied != nil && financialIntentID(canonical(payment)) != applied[i]) {
					return financialVolumePage{}, errFinancialReceipt
				}
				amount.Add(amount, value.SetUint64(atomic))
			}
		}
		page.Applied += uint64(archive.Summary.Applied)
		page.End, page.LastBlock = position, archive.Context.BlockHash
	}
	page.Atomic = amount.String()
	return page, nil
}

// A stopped node's application journal can be one height ahead of its most
// recent signed header. Use the head only when the exact successor commit
// exists and authenticates its app hash, including quorum and committee rules.
func financialHistorySDKCertificate(ctx context.Context, request financialHistoryQuery, head financialStoreHead,
	openJournal func() (*financialStore, error)) (certificate *dagArchiveCertificate) {
	value := dagArchiveCertificate{Genesis: request.Genesis, GenesisHash: request.GenesisHash,
		State: head.State, Schema: "gg.consensus.proof.v1"}
	if request.Certificate != nil {
		value = *request.Certificate
	}
	epoch := financialCertificateCommitteeEpoch(value.State)
	if ctx.Err() != nil || value.State.Height < 0 || epoch > 128 {
		return nil
	}
	var retained []financialCommitteeTransition
	if head.Recovery != nil && head.Recovery.Complete && head.Recovery.Certificate != nil {
		retained = head.Recovery.Certificate.CommitteeTransitions
	}
	var blocks *cmtstore.BlockStore
	if request.Certificate == nil || epoch > uint64(len(retained)) {
		height := value.State.Height + 1
		opened, closeStore, err := openFinancialSDKBlockStore(request.Root, height, height)
		if err != nil {
			return nil
		}
		defer func() {
			if closeStore() != nil {
				certificate = nil
			}
		}()
		blocks = opened
	}
	if request.Certificate == nil {
		value.SignedHeader = liveCheckpointSignedHeader(blocks, value.State, request.Genesis)
		if value.SignedHeader == nil {
			return nil
		}
	}
	if !attachFinancialCommitteeTransitions(ctx, &value, blocks, func(ctx context.Context, epoch uint64) (State, error) {
		journal, err := openJournal()
		if err != nil {
			return State{}, err
		}
		return journal.committeeState(ctx, request.Genesis, epoch)
	}, retained) {
		return nil
	}
	return &value
}

func financialHistoryCertificate(ctx context.Context, request financialHistoryQuery, head financialStoreHead,
	openJournal func() (*financialStore, error)) (dagArchiveCertificate, error) {
	pin := financialArchiveCommand{Genesis: request.Genesis, GenesisHash: request.GenesisHash}
	verify := func(candidate *dagArchiveCertificate) (dagArchiveCertificate, error) {
		if candidate == nil || candidate.State.Height > head.State.Height || ctx.Err() != nil {
			return dagArchiveCertificate{}, errFinancialHistoryQueryCert
		}
		checked, _, err := checkedFinancialArchiveCertificate(*candidate, pin)
		return checked, err
	}
	if request.Certificate != nil {
		checked, err := verify(request.Certificate)
		if err == nil || request.Action != "certificate" || len(request.Certificate.CommitteeTransitions) != 0 ||
			financialCertificateCommitteeEpoch(request.Certificate.State) == 0 || request.Certificate.State.Height > head.State.Height {
			return checked, err
		}
		// A stopped profile can contain a header previously verified using its
		// resident journal. Complete that same header with detached witnesses.
		return verify(financialHistorySDKCertificate(ctx, request, head, openJournal))
	}
	if checked, err := verify(financialHistorySDKCertificate(ctx, request, head, openJournal)); err == nil {
		return checked, nil
	}
	var retained dagArchiveCertificate
	found := false
	if head.Recovery != nil {
		retained, _ = verify(head.Recovery.Certificate)
		found = retained.Schema != ""
	}
	if ctx.Err() == nil {
		if cache, err := readFinancialCheckpointCache(request.Root); err == nil {
			if checked, err := verify(&cache.Checkpoint.Certificate); err == nil && (!found || checked.State.Height > retained.State.Height) {
				retained, found = checked, true
			}
		}
	}
	if !found {
		return dagArchiveCertificate{}, errFinancialHistoryQueryCert
	}
	return retained, nil
}

func financialHistoryQueryData(ctx context.Context, store *financialStore, request financialHistoryQuery, certificate dagArchiveCertificate) (any, error) {
	state := certificate.State
	switch request.Action {
	case "account":
		var selector struct {
			Address string `json:"address"`
		}
		if decodeStrict(request.Selector, &selector) != nil || !financialAccountAddress(selector.Address) {
			return nil, errFinancialHistoryQuery
		}
		return store.accountProof(ctx, state, request.Genesis, selector.Address)
	case "registry":
		var selector protocolRegistrySelector
		if decodeStrict(request.Selector, &selector) != nil || selector.Namespace != "producers" ||
			!canonicalFinancialHex(selector.Key) {
			return nil, errFinancialHistoryQuery
		}
		return store.registryProof(ctx, state, request.Genesis, selector)
	case "inclusion":
		var selector financialHistoryInclusionSelector
		if decodeStrictLimited(request.Selector, &selector, 5, 4) != nil {
			return nil, errFinancialHistoryQuery
		}
		return store.historyInclusion(ctx, request.Root, certificate, selector, nil)
	case "volume":
		var selector financialVolumeSelector
		if decodeStrict(request.Selector, &selector) != nil {
			return nil, errFinancialHistoryQuery
		}
		return store.paymentVolume(ctx, state, request.Genesis, selector, 5*time.Second)
	case "recent":
		var selector financialRecentSelector
		if decodeStrict(request.Selector, &selector) != nil {
			return nil, errFinancialHistoryQuery
		}
		recent, proofs, err := store.recentBlocksWithProofs(ctx, state, request.Genesis, selector, true)
		if err != nil {
			return nil, err
		}
		return financialHistoryRecent{financialRecentBlocks: recent, Proofs: proofs}, nil
	case "receipt":
		// A pointer distinguishes an intentionally selected index zero from
		// an omitted index. Existing live receipt selectors remain unchanged.
		var selector struct {
			Block string `json:"block"`
			Index *int   `json:"index"`
		}
		if decodeStrict(request.Selector, &selector) != nil || selector.Index == nil {
			return nil, errFinancialHistoryQuery
		}
		return store.receipt(ctx, state, request.Genesis, financialReceiptSelector{Block: selector.Block, Index: *selector.Index})
	case "block", "original":
		var selector financialHistoryQueryBlock
		if decodeStrict(request.Selector, &selector) != nil || !pubPattern.MatchString(selector.Block) {
			return nil, errFinancialHistoryQuery
		}
		proof, err := store.blockProof(ctx, state, request.Genesis, selector.Block)
		if err != nil || request.Action == "block" {
			return proof, err
		}
		core, err := store.originalCore(ctx, request.Genesis, selector.Block, state.Height)
		if err != nil {
			return nil, err
		}
		return financialHistoryOriginal{
			Block: selector.Block, Data: core, Schema: "gg.financial.original-core.v1",
			TotalBytes: len(core), WireHash: hashHex(core),
		}, nil
	case "find":
		var selector struct {
			Start         uint64 `json:"start,string"`
			TransactionID string `json:"transaction_id"`
		}
		if decodeStrict(request.Selector, &selector) != nil || !pubPattern.MatchString(selector.TransactionID) ||
			selector.Start < 1 || selector.Start > state.FinancialDAG.Blocks {
			return nil, errFinancialHistoryQuery
		}
		block, index, next, err := store.findFinancialHistoryBlock(ctx, state, request.Genesis, selector.TransactionID, selector.Start)
		if err != nil {
			return nil, err
		}
		result := map[string]any{"schema": "gg.financial.history-find.v1", "next_start": nil, "match": nil}
		if next > 0 {
			result["next_start"] = strconv.FormatUint(next, 10)
		}
		if block != "" {
			proof, err := store.receipt(ctx, state, request.Genesis, financialReceiptSelector{Block: block, Index: index})
			if err != nil || proof.Receipt.Leaf.TransactionID != selector.TransactionID {
				return nil, errFinancialReceipt
			}
			result["match"] = map[string]any{"block": block, "index": index, "receipt": proof}
		}
		return result, nil
	default:
		return nil, errFinancialHistoryQuery
	}
}

// A page proves every visited archive's membership and transaction-ID tree.
// Hence damage or omission within a visited position is an error, not a miss.
func (store *financialStore) findFinancialHistoryBlock(ctx context.Context, state State, genesis Genesis, transaction string, start uint64) (string, int, uint64, error) {
	read, release, err := store.protocolQueryRead(ctx)
	if err != nil {
		return "", 0, 0, err
	}
	defer release()
	for position := start; position > 0; position-- {
		if start-position == 64 {
			return "", 0, position, nil
		}
		if deadline, ok := ctx.Deadline(); ok && position != start && time.Until(deadline) < 2*time.Second {
			return "", 0, position, nil
		}
		identifier, err := store.history.requiredRead(ctx, read, financialBlockOrderKey(position))
		if err != nil || !pubPattern.Match(identifier) {
			return "", 0, 0, errFinancialHistoryQuerySource
		}
		block := string(identifier)
		raw, err := store.history.requiredRead(ctx, read, "p/"+block)
		if err != nil {
			return "", 0, 0, err
		}
		archive, err := store.decodeReceiptArchive(ctx, raw, block, genesis)
		if err != nil || archive.Context.OrderIndex != position {
			return "", 0, 0, errFinancialHistoryQuerySource
		}
		if _, err := store.proveFinancialBlock(ctx, read, state, genesis, archive); err != nil {
			return "", 0, 0, err
		}
		if sealFinancialReceiptRoot(archive.Summary, financialReceiptTreeRoot(archive.Receipts)) != archive.Summary.ReceiptsRoot {
			return "", 0, 0, errFinancialReceipt
		}
		for index, receipt := range archive.Receipts {
			if receipt.TransactionID == transaction {
				return block, index, 0, nil
			}
		}
	}
	return "", 0, 0, nil
}

// This command acquires no signing state and creates no node or writable
// database. Every returned proof is checked against the separately pinned
// quorum certificate. Disk head and traversal indexes are discovery only.
func runFinancialHistoryQuery(raw []byte) (result map[string]any, failure error) {
	var request financialHistoryQuery
	if len(raw) > 512*1024 || decodeStrict(raw, &request) != nil || request.Schema != financialHistoryQuerySchema ||
		!filepath.IsAbs(request.Root) || filepath.Clean(request.Root) != request.Root || len(request.Root) > 4096 ||
		validateGenesis(request.Genesis, request.GenesisHash) != nil || !publicFinancialProtocol(request.Genesis) ||
		request.Genesis.Protocol.Environment != "TESTNET" {
		return nil, errFinancialHistoryQuery
	}
	selectorLimit := 256
	if request.Action == "inclusion" {
		selectorLimit = 512
	}
	if len(request.Selector) > selectorLimit {
		return nil, errFinancialHistoryQuery
	}
	switch request.Action {
	case "certificate":
		if len(request.Selector) != 0 {
			return nil, errFinancialHistoryQuery
		}
	case "recent", "block", "receipt", "original", "find", "inclusion", "account", "registry", "volume":
		if request.Certificate == nil || len(request.Selector) == 0 || request.Selector[0] != '{' {
			return nil, errFinancialHistoryQuery
		}
	default:
		return nil, errFinancialHistoryQuery
	}
	timeout := 15 * time.Second
	if request.Action == "find" {
		// Leave time to return the continuation within the client's 10-second read.
		timeout = 8 * time.Second
	}
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	finishRoot, err := financialHistoryReadDirectory(request.Root)
	if err != nil {
		return nil, errFinancialHistoryQuerySource
	}
	defer func() {
		if err := finishRoot(); err != nil && failure == nil {
			result, failure = nil, errFinancialHistoryQuerySource
		}
	}()
	path := filepath.Join(request.Root, "gg-financial-dag.leveldb")
	if !realArchiveDirectory(path) {
		return nil, errFinancialHistoryQuerySource
	}
	db, err := leveldb.OpenFile(path, &opt.Options{ReadOnly: true, ErrorIfMissing: true, Strict: opt.StrictAll,
		BlockCacheCapacity: 4 * 1024 * 1024, OpenFilesCacheCapacity: 32})
	if err != nil {
		return nil, errFinancialHistoryQuerySource
	}
	defer func() {
		if err := db.Close(); err != nil && failure == nil {
			result, failure = nil, errFinancialHistoryQuerySource
		}
	}()
	source := request.Genesis.FinancialDAG.hash()
	headRaw, err := db.Get([]byte("head"), nil)
	var head financialStoreHead
	if err != nil || len(headRaw) > financialStoreHeadMaxWire || decodeStrict(headRaw, &head) != nil ||
		!streamCanonicalEqual(headRaw, head) || !validFinancialStoreRecovery(head, request.Genesis, request.GenesisHash, false) ||
		head.Anchor != request.GenesisHash || head.Source != source || !pubPattern.MatchString(head.Journal) ||
		validateState(head.State, request.Genesis, request.GenesisHash) != nil {
		return nil, errFinancialHistoryQuerySource
	}
	var store *financialStore
	openJournal := func() (*financialStore, error) {
		if store == nil {
			var history *financialHistory
			var err error
			switch request.Action {
			case "recent", "block", "receipt", "original", "inclusion", "account", "registry", "find", "volume":
				history, err = openFinancialHistoryForProof(ctx, db, request.Root, request.GenesisHash, source)
			default:
				history, err = openFinancialHistory(ctx, db, request.Root, request.GenesisHash, source, false)
			}
			if err != nil {
				return nil, err
			}
			history.retainedThrough.Store(head.State.Height)
			store = &financialStore{db: db, history: history, head: head, receiptSlots: make(chan struct{}, 1)}
		}
		return store, nil
	}
	certificate, err := financialHistoryCertificate(ctx, request, head, openJournal)
	if err != nil {
		return nil, err
	}
	var value any = certificate
	if request.Action != "certificate" {
		view, err := openJournal()
		if err != nil {
			return nil, err
		}
		if request.Action == "account" {
			view.accountRules, err = financialAccountStorageRulesFor(request.Genesis, request.GenesisHash)
			if err != nil {
				return nil, err
			}
		}
		if request.Action == "registry" {
			view.protocolRules, err = protocolRulesIndex(request.Genesis, request.GenesisHash)
			if err != nil {
				return nil, err
			}
		}
		value, err = financialHistoryQueryData(ctx, view, request, certificate)
		if err != nil {
			return nil, err
		}
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	return map[string]any{"schema": financialHistoryQueryResultSchema, "kind": request.Action, "result": value}, nil
}
