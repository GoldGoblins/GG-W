//go:build !js

package main

import (
	"bytes"
	"context"
	"encoding/hex"
	"errors"
	"path/filepath"

	cmtjson "github.com/cometbft/cometbft/libs/json"
	"github.com/cometbft/cometbft/types"
	"github.com/syndtr/goleveldb/leveldb"
	"github.com/syndtr/goleveldb/leveldb/opt"
)

var errFinancialCheckpointJournal = errors.New("GG_FINANCIAL_CHECKPOINT_JOURNAL")

type financialCheckpointSDKHeader struct {
	header *types.Header
	id     *types.BlockID // A retained header can lack its original block metadata.
}

func openFinancialCheckpointHeaders(root string, read func(string) ([]byte, error), head financialStoreHead, genesis Genesis, last int64) (func(int64) (financialCheckpointSDKHeader, error), func() error, error) {
	if head.Recovery != nil {
		load, _, closeStore, _, err := financialSDKHeaderSource(root, read, head, last)
		if err != nil {
			return nil, nil, err
		}
		return func(height int64) (financialCheckpointSDKHeader, error) {
			raw, err := load(height)
			if err != nil {
				return financialCheckpointSDKHeader{}, err
			}
			header, err := checkedFinancialSDKHeader(raw, genesis, height)
			return financialCheckpointSDKHeader{header: header}, err
		}, closeStore, nil
	}
	store, closeStore, err := openFinancialSDKBlockStore(root, 1, last)
	if err != nil {
		return nil, nil, err
	}
	return func(height int64) (value financialCheckpointSDKHeader, failure error) {
		defer func() {
			if recover() != nil {
				value, failure = financialCheckpointSDKHeader{}, errFinancialCheckpointJournal
			}
		}()
		meta := store.LoadBlockMeta(height)
		if meta == nil || !validFinancialSDKHeader(&meta.Header, genesis, height) || !meta.BlockID.IsComplete() ||
			!bytes.Equal(meta.BlockID.Hash, meta.Header.Hash()) {
			return value, errFinancialCheckpointJournal
		}
		return financialCheckpointSDKHeader{header: &meta.Header, id: &meta.BlockID}, nil
	}, closeStore, nil
}

type financialCheckpointJournalProof struct {
	through int64
	journal string
	timeNs  int64
	cuts    *financialHistoryCutCursor
	history []State
}

func checkedFinancialCheckpointJournalCertificate(ctx context.Context, certificate dagArchiveCertificate, pin financialArchiveCommand, stateWindow []State) (dagArchiveCertificate, error) {
	if pin.MinimumCertificateHeight < 1 || !pubPattern.MatchString(pin.MinimumCertificateBlock) || !publicFinancialProtocol(pin.Genesis) {
		return dagArchiveCertificate{}, errFinancialCheckpointJournal
	}
	if err := ctx.Err(); err != nil {
		return dagArchiveCertificate{}, err
	}
	checked, _, err := checkedFinancialArchiveCertificate(certificate, pin)
	if err != nil {
		return dagArchiveCertificate{}, err
	}
	if len(stateWindow) > 0 && validateFinancialCheckpointStateWindow(stateWindow, checked.State, pin.Genesis, pin.GenesisHash) != nil {
		return dagArchiveCertificate{}, errFinancialCheckpointJournal
	}
	return checked, nil
}

func verifyFinancialCheckpointOriginals(ctx context.Context, root string, certificate dagArchiveCertificate, pin financialArchiveCommand, stateWindow ...State) (proof financialCheckpointJournalProof, failure error) {
	if !filepath.IsAbs(root) || filepath.Clean(root) != root {
		return proof, errFinancialCheckpointJournal
	}
	checked, err := checkedFinancialCheckpointJournalCertificate(ctx, certificate, pin, stateWindow)
	if err != nil {
		return proof, err
	}
	finishRoot, err := financialHistoryReadDirectory(root)
	if err != nil {
		return proof, errFinancialCheckpointJournal
	}
	defer func() {
		if err := finishRoot(); err != nil && failure == nil {
			proof, failure = financialCheckpointJournalProof{}, errFinancialCheckpointJournal
		}
	}()
	path := filepath.Join(root, "gg-financial-dag.leveldb")
	if !realArchiveDirectory(path) {
		return proof, errFinancialCheckpointJournal
	}
	db, err := leveldb.OpenFile(path, &opt.Options{ReadOnly: true, ErrorIfMissing: true, Strict: opt.StrictAll,
		BlockCacheCapacity: 4 * 1024 * 1024, OpenFilesCacheCapacity: 32})
	if err != nil {
		return proof, errFinancialCheckpointJournal
	}
	defer func() {
		if err := db.Close(); err != nil && failure == nil {
			proof, failure = financialCheckpointJournalProof{}, errFinancialCheckpointJournal
		}
	}()
	source := pin.Genesis.FinancialDAG.hash()
	raw, err := db.Get([]byte("head"), nil)
	var head financialStoreHead
	if err != nil || len(raw) > financialStoreHeadMaxWire || decodeStrict(raw, &head) != nil || !streamCanonicalEqual(raw, head) {
		return proof, errFinancialCheckpointJournal
	}
	history, err := openFinancialHistory(ctx, db, root, pin.GenesisHash, source, false)
	if err != nil {
		return proof, err
	}
	proof, err = verifyFinancialCheckpointCheckedOriginals(ctx, history, head, checked, pin, stateWindow, nil, nil)
	proof.cuts = nil // The cut cursor requires the caller to retain the open history.
	return proof, err
}

// The caller owns the open history and its saved head, and keeps them stable
// throughout verification and subsequent use of the returned cut cursor.
func verifyFinancialCheckpointOpenedOriginals(ctx context.Context, history *financialHistory, head financialStoreHead, certificate dagArchiveCertificate, pin financialArchiveCommand, stateWindow ...State) (financialCheckpointJournalProof, error) {
	checked, err := checkedFinancialCheckpointJournalCertificate(ctx, certificate, pin, stateWindow)
	if err != nil {
		return financialCheckpointJournalProof{}, err
	}
	return verifyFinancialCheckpointCheckedOriginals(ctx, history, head, checked, pin, stateWindow, nil, nil)
}

// A previously certified checkpoint can seed an owned restart when the local
// SDK store proves its complete ancestry to the owner's newer known block.
// Public archive and verification commands keep their own floor semantics.
func verifyFinancialCheckpointStartupOriginals(ctx context.Context, history *financialHistory, head financialStoreHead, certificate dagArchiveCertificate, pin financialArchiveCommand, audit *ownedFinancialCheckpointAudit, stateWindow ...State) (financialCheckpointJournalProof, error) {
	if audit == nil && certificate.State.Height+1 >= pin.MinimumCertificateHeight {
		return verifyFinancialCheckpointOpenedOriginals(ctx, history, head, certificate, pin, stateWindow...)
	}
	floor := ownedRecoveryFloor{height: pin.MinimumCertificateHeight, block: pin.MinimumCertificateBlock}
	if err := ctx.Err(); err != nil {
		return financialCheckpointJournalProof{}, err
	}
	if floor.height <= 1 || !pubPattern.MatchString(floor.block) || floor.height-1 > head.State.Height ||
		head.Recovery != nil || !publicFinancialProtocol(pin.Genesis) {
		return financialCheckpointJournalProof{}, errFinancialCheckpointJournal
	}
	pin.MinimumCertificateHeight, pin.MinimumCertificateBlock = 0, ""
	checked, block, err := checkedFinancialArchiveCertificate(certificate, pin)
	if err != nil {
		return financialCheckpointJournalProof{}, err
	}
	if validateFinancialCheckpointStateWindow(stateWindow, checked.State, pin.Genesis, pin.GenesisHash) != nil {
		return financialCheckpointJournalProof{}, errFinancialCheckpointJournal
	}
	if audit != nil && (!history.usingDescriptorAudit || !audit.validFor(pin.GenesisHash, history.source, floor) ||
		audit.CertificateHeight != checked.State.Height+1 || audit.CertificateBlock != block || audit.StateRoot != checked.State.StateRoot) {
		return financialCheckpointJournalProof{}, errFinancialCheckpointJournal
	}
	if checked.State.Height+1 > floor.height || checked.State.Height+1 == floor.height && block != floor.block {
		return financialCheckpointJournalProof{}, errFinancialCheckpointJournal
	}
	pin.MinimumCertificateHeight, pin.MinimumCertificateBlock = checked.State.Height+1, block
	var descendant *ownedRecoveryFloor
	if floor.height > pin.MinimumCertificateHeight {
		descendant = &floor
	}
	return verifyFinancialCheckpointCheckedOriginals(ctx, history, head, checked, pin, stateWindow, descendant, audit)
}

// Check existing original bytes without executing them. The certified block
// commits to the last app root and every ancestor header. Each prior app root,
// time and original SDK transaction is checked against that authenticated path.
func verifyFinancialCheckpointCheckedOriginals(ctx context.Context, history *financialHistory, head financialStoreHead, checked dagArchiveCertificate, pin financialArchiveCommand, stateWindow []State, descendant *ownedRecoveryFloor, audit *ownedFinancialCheckpointAudit) (proof financialCheckpointJournalProof, failure error) {
	source := pin.Genesis.FinancialDAG.hash()
	if history == nil || history.db == nil || history.pending != nil || history.failed.Load() ||
		history.anchor != pin.GenesisHash || history.source != source || head.Anchor != pin.GenesisHash || head.Source != source ||
		head.State.Height < checked.State.Height || !validFinancialStoreRecovery(head, pin.Genesis, pin.GenesisHash, false) ||
		validateState(head.State, pin.Genesis, pin.GenesisHash) != nil {
		return proof, errFinancialCheckpointJournal
	}
	last := checked.State.Height + 1
	// Bind every proof of committee authorization and the terminal certificate
	// to the same SDK chain as the caller's independently known floor.
	anchors := make(map[int64]types.BlockID, len(checked.CommitteeTransitions)+1)
	remember := func(raw []byte, h int64) error {
		var signed types.SignedHeader
		if h < 1 || h > last || cmtjson.Unmarshal(raw, &signed) != nil || signed.Header == nil || signed.Commit == nil || signed.Height != h {
			return errFinancialCheckpointJournal
		}
		if prior, exists := anchors[h]; exists && !prior.Equals(signed.Commit.BlockID) {
			return errFinancialCheckpointJournal
		}
		anchors[h] = signed.Commit.BlockID
		return nil
	}
	for _, transition := range checked.CommitteeTransitions {
		if err := remember(transition.SignedHeader, transition.State.Height+1); err != nil {
			return proof, err
		}
	}
	if err := remember(checked.SignedHeader, last); err != nil {
		return proof, err
	}
	if head.Recovery != nil && head.Recovery.Height <= last {
		if err := remember(head.Recovery.Certificate.SignedHeader, head.Recovery.Height); err != nil {
			return proof, err
		}
	}
	read := func(key string) ([]byte, error) {
		return history.requiredRead(ctx, func(name string) ([]byte, error) { return history.get(ctx, name) }, key)
	}
	tip := last
	if descendant != nil {
		tip = descendant.height
	}
	load, closeHeaders, err := openFinancialCheckpointHeaders(history.root, read, head, pin.Genesis, tip)
	if err != nil {
		return proof, err
	}
	defer func() {
		if err := closeHeaders(); err != nil && failure == nil {
			proof, failure = financialCheckpointJournalProof{}, errFinancialCheckpointJournal
		}
	}()
	checkedHeader := func(height int64) (financialCheckpointSDKHeader, error) {
		value, err := load(height)
		if err != nil {
			return value, err
		}
		if height == pin.MinimumCertificateHeight && hex.EncodeToString(value.header.Hash()) != pin.MinimumCertificateBlock {
			return value, errFinancialCheckpointJournal
		}
		if expected, exists := anchors[height]; exists && (!bytes.Equal(value.header.Hash(), expected.Hash) ||
			value.id != nil && !value.id.Equals(expected)) {
			return value, errFinancialCheckpointJournal
		}
		return value, nil
	}
	initial := initialState(pin.Genesis, pin.GenesisHash)
	windowStart := financialCheckpointWindowFirstHeight(checked.State.Height)
	if len(stateWindow) > 0 && windowStart == 0 && !bytes.Equal(canonical(stateWindow[0]), canonical(initial)) {
		return proof, errFinancialCheckpointJournal
	}
	first := int64(1)
	base := initial
	cuts := &financialHistoryCutCursor{h: history, sequence: 1}
	journal, stateRoot, journalTime := DagZero, initial.StateRoot, pin.Genesis.FinancialDAG.StartedAtNs
	if audit != nil {
		first, base = last, checked.State
		journal, stateRoot, journalTime = audit.Journal, audit.StateRoot, audit.TimeNs
		cuts.sequence = audit.NextSegment
	}
	if cuts.load() != nil || cuts.check(base.Height, stateRoot, journal) != nil {
		return proof, errFinancialCheckpointJournal
	}
	current, err := checkedHeader(first)
	if err != nil || financialSDKStateBinding(current.header, base) != nil {
		return proof, errFinancialCheckpointJournal
	}
	measured := tip - first
	if measured > 0 {
		if err := measureRecoveryStep(ctx, "CHECKPOINT_HEIGHTS", 0, measured); err != nil {
			return proof, err
		}
		defer func() {
			if err := measureRecoveryStep(ctx, "", 0, 0); err != nil && failure == nil {
				proof, failure = financialCheckpointJournalProof{}, err
			}
		}()
	}
	for height := first; height < last; height++ {
		raw, err := read(financialHeightKey(height))
		var entry financialJournalEntry
		if err != nil || len(raw) > financialJournalMaxWire || decodeStrictLimited(raw, &entry, DagMaxBatchBlocks, 64) != nil ||
			!streamCanonicalEqual(raw, entry) || entry.Schema != "gg.financial-dag.journal-entry.v1" ||
			entry.Height != height || entry.Previous != journal || !pubPattern.MatchString(entry.After) {
			return proof, errFinancialCheckpointJournal
		}
		next, err := checkedHeader(height + 1)
		if err != nil || financialSDKJournalBinding(current.header, next.header, entry, State{Height: height, StateRoot: entry.After}) != nil ||
			current.id != nil && !next.header.LastBlockID.Equals(*current.id) {
			return proof, errFinancialCheckpointJournal
		}
		if expected, exists := anchors[height]; exists && !next.header.LastBlockID.Equals(expected) {
			return proof, errFinancialCheckpointJournal
		}
		if len(stateWindow) > 0 && height >= windowStart && stateWindow[height-windowStart].StateRoot != entry.After {
			return proof, errFinancialCheckpointJournal
		}
		journal, stateRoot, journalTime, current = financialJournalHash(raw), entry.After, entry.TimeNs, next
		if err := cuts.check(height, stateRoot, journal); err != nil {
			return proof, err
		}
		if height < measured {
			if err := measureRecoveryStep(ctx, "CHECKPOINT_HEIGHTS", height, measured); err != nil {
				return proof, err
			}
		}
		if err := recoveryWork(ctx, uint64(len(raw))+1, nil); err != nil {
			return proof, err
		}
	}
	if stateRoot != checked.State.StateRoot || financialSDKStateBinding(current.header, checked.State) != nil ||
		head.State.Height == checked.State.Height && (head.Journal != journal || head.TimeNs != journalTime || cuts.next != nil ||
			!bytes.Equal(canonical(head.State), canonical(checked.State))) {
		return proof, errFinancialCheckpointJournal
	}
	if descendant != nil {
		suffixJournal := journal
		for height := last + 1; height <= tip; height++ {
			if err := ctx.Err(); err != nil {
				return proof, err
			}
			next, err := load(height)
			if err != nil || current.id == nil || next.id == nil || !next.header.LastBlockID.Equals(*current.id) ||
				!next.header.Time.After(current.header.Time) {
				return proof, errFinancialCheckpointJournal
			}
			raw, err := read(financialHeightKey(height - 1))
			var entry financialJournalEntry
			if err != nil || len(raw) > financialJournalMaxWire || decodeStrictLimited(raw, &entry, DagMaxBatchBlocks, 64) != nil ||
				!streamCanonicalEqual(raw, entry) || entry.Schema != "gg.financial-dag.journal-entry.v1" ||
				entry.Height != height-1 || entry.Previous != suffixJournal ||
				financialSDKJournalBinding(current.header, next.header, entry, State{Height: entry.Height, StateRoot: entry.After}) != nil {
				return proof, errFinancialCheckpointJournal
			}
			suffixJournal = financialJournalHash(raw)
			current = next
			if height < tip {
				if err := measureRecoveryStep(ctx, "CHECKPOINT_HEIGHTS", height-first, measured); err != nil {
					return proof, err
				}
			}
			if err := recoveryWork(ctx, uint64(len(raw))+1, nil); err != nil {
				return proof, err
			}
		}
		if current.id == nil || hex.EncodeToString(current.id.Hash) != descendant.block {
			return proof, errFinancialCheckpointJournal
		}
	}
	when, ok := dagDecimalNs(journalTime)
	if !ok {
		return proof, errFinancialCheckpointJournal
	}
	if measured > 0 {
		if err := measureRecoveryStep(ctx, "CHECKPOINT_HEIGHTS", measured, measured); err != nil {
			return proof, err
		}
	}
	return financialCheckpointJournalProof{through: checked.State.Height, journal: journal, timeNs: when, cuts: cuts, history: stateWindow}, ctx.Err()
}
