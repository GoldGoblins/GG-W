//go:build !js

package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"strconv"
)

const (
	financialCheckpointCacheFile     = "financial-checkpoint-cache.json"
	financialCheckpointCandidateFile = "financial-checkpoint-candidate.json"
	financialCheckpointCacheSchema   = "gg.financial.owned-checkpoint-cache.v1"
	financialCheckpointCacheLimit    = 32 << 20
)

// A derived cache beside the native root. Original databases and earlier
// versions of their readers need no migration to support its presence.
type financialCheckpointCache struct {
	Checkpoint financialExecutionCheckpoint `json:"checkpoint"`
	DAG        []dagHistoryBody             `json:"dag"`
	Schema     string                       `json:"schema"`
	Window     json.RawMessage              `json:"window"`
	fileDigest string
}

func readFinancialCheckpointCache(root string) (financialCheckpointCache, error) {
	return readFinancialCheckpointCacheSlot(root, financialCheckpointCacheFile, "")
}

func readOwnedFinancialCheckpointCache(root string, digest string) (financialCheckpointCache, error) {
	for _, name := range [...]string{"financial-checkpoint-cache-a.json", "financial-checkpoint-cache-b.json", financialCheckpointCacheFile} {
		if cache, err := readFinancialCheckpointCacheSlot(root, name, digest); err == nil {
			return cache, nil
		}
	}
	return financialCheckpointCache{}, errFinancialCheckpointData
}

func readFinancialCheckpointCacheSlot(root, name, expectedDigest string) (financialCheckpointCache, error) {
	var cache financialCheckpointCache
	parent := filepath.Dir(root)
	finish, err := financialHistoryReadDirectory(parent)
	if err != nil {
		return cache, err
	}
	raw, err := readFinancialCheckpointFile(parent, name, financialCheckpointCacheLimit)
	closeErr := finish()
	if err != nil || closeErr != nil {
		return cache, errFinancialCheckpointData
	}
	fileDigest := hashHex(raw)
	if expectedDigest != "" && fileDigest != expectedDigest ||
		decodeStrictLimited(raw, &cache, max(3*DagMaxRecords, MaxBlockTxs), 64) != nil || !streamCanonicalEqual(raw, cache) ||
		cache.Schema != financialCheckpointCacheSchema || cache.Checkpoint.Schema != financialCheckpointWindowSchema ||
		cache.DAG == nil || len(cache.DAG) > 3*DagMaxRecords {
		return cache, errFinancialCheckpointData
	}
	cache.fileDigest = fileDigest
	return cache, nil
}

type financialCheckpointCapture struct {
	certificate *dagArchiveCertificate
	window      []State
	raw         []byte
	audit       *ownedFinancialCheckpointAudit
}

const ownedFinancialCheckpointAuditSchema = "gg.native.owned-audit-checkpoint.v1"

type ownedFinancialCheckpointAudit struct {
	Schema            string                               `json:"schema"`
	GenesisHash       string                               `json:"genesis_hash"`
	Source            string                               `json:"source"`
	CertificateHeight int64                                `json:"certificate_height"`
	CertificateBlock  string                               `json:"certificate_block"`
	StateRoot         string                               `json:"state_root"`
	Journal           string                               `json:"journal"`
	TimeNs            string                               `json:"time_ns"`
	NextSegment       uint64                               `json:"next_segment"`
	CacheSHA256       string                               `json:"cache_sha256"`
	Archives          financialHistoryDescriptorCommitment `json:"archives"`
}

func (audit ownedFinancialCheckpointAudit) validFor(anchor, source string, floor ownedRecoveryFloor) bool {
	_, validTime := dagDecimalNs(audit.TimeNs)
	return audit.Schema == ownedFinancialCheckpointAuditSchema && audit.GenesisHash == anchor && audit.Source == source &&
		audit.CertificateHeight > 1 && audit.CertificateHeight <= floor.height && validTime &&
		(audit.CertificateHeight != floor.height || audit.CertificateBlock == floor.block) &&
		pubPattern.MatchString(audit.CertificateBlock) && pubPattern.MatchString(audit.StateRoot) && pubPattern.MatchString(audit.Journal) &&
		pubPattern.MatchString(audit.CacheSHA256) && pubPattern.MatchString(audit.Archives.Digest) && audit.Archives.Segments <= dagSegmentCounterMax &&
		audit.NextSegment > 0 && audit.NextSegment <= audit.Archives.Segments+1
}

func (audit ownedFinancialCheckpointAudit) matchesCache(cache financialCheckpointCache) bool {
	return cache.fileDigest == audit.CacheSHA256 && cache.Checkpoint.Certificate.State.Height+1 == audit.CertificateHeight &&
		cache.Checkpoint.Certificate.State.StateRoot == audit.StateRoot
}

func (capture *financialCheckpointCapture) recordAudit(ctx context.Context, store *financialStore, cuts *financialHistoryCutCursor, state State) {
	if capture == nil || len(capture.raw) == 0 || state.Height != capture.certificate.State.Height {
		return
	}
	capture.audit = makeOwnedCheckpointAudit(ctx, store, state, store.head.Journal, store.timeNs, cuts.sequence, hashHex(capture.raw))
}

func makeOwnedCheckpointAudit(ctx context.Context, store *financialStore, state State, journal string, timeNs int64, nextSegment uint64, cacheDigest string) *ownedFinancialCheckpointAudit {
	owner := recoveryFrom(ctx)
	if owner == nil || !owner.checkpointAuditRequested {
		return nil
	}
	floor, ok := ctx.Value(ownedRecoveryFloorKey{}).(ownedRecoveryFloor)
	archives := store.history.auditedDescriptors
	if !ok || floor.height != state.Height+1 {
		return nil
	}
	return newOwnedCheckpointAudit(store.history.anchor, store.history.source, state, floor, journal, timeNs, nextSegment, cacheDigest, archives)
}

func newOwnedCheckpointAudit(anchor, source string, state State, floor ownedRecoveryFloor, journal string, timeNs int64, nextSegment uint64, cacheDigest string, archives financialHistoryDescriptorCommitment) *ownedFinancialCheckpointAudit {
	audit := &ownedFinancialCheckpointAudit{
		Schema: ownedFinancialCheckpointAuditSchema, GenesisHash: anchor, Source: source,
		CertificateHeight: floor.height, CertificateBlock: floor.block, StateRoot: state.StateRoot,
		Journal: journal, TimeNs: strconv.FormatInt(timeNs, 10), NextSegment: nextSegment,
		CacheSHA256: cacheDigest, Archives: archives,
	}
	if floor.height != state.Height+1 || !audit.validFor(anchor, source, floor) {
		return nil
	}
	return audit
}

func (capture *financialCheckpointCapture) checkOriginalSDKBinding(ctx context.Context, store *financialStore, saved financialStoreHead, genesis Genesis, anchor string) error {
	var cache financialCheckpointCache
	if err := decodeStrictLimited(capture.raw, &cache, max(3*DagMaxRecords, MaxBlockTxs), 64); err != nil {
		return err
	}
	pin := financialCheckpointCommand{Genesis: genesis, GenesisHash: anchor,
		MinimumCertificateHeight: capture.audit.CertificateHeight, MinimumCertificateBlock: capture.audit.CertificateBlock}
	window, err := decodeFinancialCheckpointStateWindow(cache.Window, pin, cache.Checkpoint)
	if err != nil {
		return err
	}
	proof, err := verifyFinancialCheckpointStartupOriginals(ctx, store.history, saved, *capture.certificate, pin.pin(), nil, window...)
	if err != nil {
		return err
	}
	if capture.audit.Journal != proof.journal || capture.audit.TimeNs != strconv.FormatInt(proof.timeNs, 10) || capture.audit.NextSegment != proof.cuts.sequence {
		return errFinancialCheckpointJournal
	}
	return nil
}

func newFinancialCheckpointCapture(ctx context.Context, saved financialStoreHead, resume *financialCheckpointResume) *financialCheckpointCapture {
	certificate, _ := ctx.Value(ownedRecoveryCheckpointCertificateKey{}).(*dagArchiveCertificate)
	if certificate == nil || saved.Recovery != nil || certificate.State.Height <= 0 ||
		certificate.State.Height > saved.State.Height || resume != nil && certificate.State.Height <= resume.journal.through {
		return nil
	}
	return &financialCheckpointCapture{certificate: certificate, window: make([]State, 0, HistoryLimit)}
}

func (capture *financialCheckpointCapture) retain(ctx context.Context, state State, execution *financialDagExecution) {
	if capture == nil {
		return
	}
	terminal := capture.certificate.State
	if state.Height < financialCheckpointWindowFirstHeight(terminal.Height) || state.Height > terminal.Height {
		return
	}
	capture.window = append(capture.window, state)
	if state.Height != terminal.Height || execution == nil {
		return
	}
	if bytes.Equal(canonical(state), canonical(terminal)) {
		capture.raw = encodeFinancialCheckpointCache(ctx, *capture.certificate, capture.window, execution)
	}
	capture.window = nil
}

func encodeFinancialCheckpointCache(ctx context.Context, certificate dagArchiveCertificate, window []State, execution *financialDagExecution) []byte {
	if validateFinancialCheckpointStateWindow(window, certificate.State, execution.genesis, execution.anchor) != nil {
		return nil
	}
	windowRaw := canonical(window)
	remaining := financialCheckpointCacheLimit - len(windowRaw) - len(canonical(certificate)) - 16*1024
	if remaining <= 0 {
		return nil
	}
	cache := financialCheckpointCache{
		Checkpoint: financialExecutionCheckpoint{Certificate: certificate, Schema: financialCheckpointWindowSchema,
			StateWindowHash: hashHex(windowRaw), Frontiers: financialCheckpointFrontiers{
				Receipts: execution.receipts.peaks, Closed: execution.closed.peaks,
			}},
		DAG: make([]dagHistoryBody, 0), Schema: financialCheckpointCacheSchema, Window: windowRaw,
	}
	seen := make(map[string]bool)
	visit := func(node dagHistoryBody) error {
		id := historyDigest(node)
		if !seen[id] {
			remaining -= len(canonical(node)) + 1
			if remaining <= 0 {
				return errFinancialCheckpointBudget
			}
			seen[id] = true
			cache.DAG = append(cache.DAG, node)
		}
		return recoveryWork(ctx, 1, nil)
	}
	if walkFinancialCheckpointHistory(ctx, execution.history, 2*uint64(execution.activeBlocks), visit) != nil ||
		walkFinancialCheckpointHistory(ctx, execution.summaries, uint64(execution.activeBlocks), visit) != nil {
		return nil
	}
	raw := canonical(cache)
	if len(raw) > financialCheckpointCacheLimit {
		return nil
	}
	return raw
}

// Publication is optional. The protected owner only remembers the audit after
// its own READY and listener checks. Without that receipt the cache is derived data.
func (store *financialStore) publishOwnedCheckpoint(ctx context.Context) error {
	raw := store.pendingCheckpoint
	store.pendingCheckpoint = nil
	return publishFinancialCheckpointCache(ctx, store.history.root, financialCheckpointCacheFile, raw)
}

func publishFinancialCheckpointCache(ctx context.Context, root, filename string, raw []byte) error {
	if len(raw) == 0 {
		return nil
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	if err := recoveryRootCurrent(ctx, root); err != nil {
		return err
	}
	parent := filepath.Dir(root)
	finish, err := financialHistoryReadDirectory(parent)
	if err != nil {
		return err
	}
	defer finish()
	owned, err := os.OpenRoot(parent)
	if err != nil {
		return err
	}
	defer owned.Close()
	var suffix [16]byte
	if _, err := rand.Read(suffix[:]); err != nil {
		return err
	}
	stage := ".gg-checkpoint-" + hex.EncodeToString(suffix[:])
	file, err := owned.OpenFile(stage, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return err
	}
	defer owned.Remove(stage)
	_, err = file.Write(raw)
	if err == nil {
		err = file.Sync()
	}
	closeErr := file.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	if err := recoveryRootCurrent(ctx, root); err != nil {
		return err
	}
	return owned.Rename(stage, filename)
}

func (store *financialStore) offerOwnedCheckpointAudit(ctx context.Context, candidate bool) *ownedFinancialCheckpointAudit {
	audit := store.pendingCheckpointAudit
	store.pendingCheckpointAudit = nil
	if audit == nil || store.health() != nil || ctx.Err() != nil {
		return nil
	}
	name := financialCheckpointCacheFile
	if candidate {
		name = financialCheckpointCandidateFile
	}
	raw := store.pendingCheckpoint
	store.pendingCheckpoint = nil
	if err := publishFinancialCheckpointCache(ctx, store.history.root, name, raw); err != nil {
		return nil
	}
	return audit
}
