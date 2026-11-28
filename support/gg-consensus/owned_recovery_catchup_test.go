//go:build !js

package main

// Real signed SDK headers/blockstore encodings and original ledger execution.
// These in-process gates do not claim live P2P catch-up; the actual owned-node
// restart cases in the same test group cover normal PREPARED/READY teardown.
import (
	"bytes"
	"context"
	"encoding/hex"
	"errors"
	"io"
	"path/filepath"
	"strings"
	"testing"
	"time"

	dbm "github.com/cometbft/cometbft-db"
	abci "github.com/cometbft/cometbft/abci/types"
	cmted "github.com/cometbft/cometbft/crypto/ed25519"
	cmtjson "github.com/cometbft/cometbft/libs/json"
	cmtstore "github.com/cometbft/cometbft/store"
	"github.com/cometbft/cometbft/types"
	"github.com/syndtr/goleveldb/leveldb/opt"
)

func recoveryFloorOrdinaryFixture(t *testing.T) (*Ledger, Bootstrap, ownedRecoveryFloor, *cmtstore.BlockStore, *cmtstore.BlockStore, types.PrivValidator) {
	t.Helper()
	source, _, root, _ := historyPublicFixture(t)
	state, genesis, anchor := copyState(source.state), source.genesis, source.anchor
	if err := source.Close(); err != nil {
		t.Fatal(err)
	}
	_, keyMap, _ := publicProtocolFixture(t)
	keys := []cmted.PrivKey{}
	for _, public := range genesis.Validators {
		keys = append(keys, cmted.PrivKey(keyMap[public]))
	}
	signed := financialFixtureSDKChain(t, genesis, anchor, root, state, keys)
	encoded, err := cmtjson.Marshal(signed)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = verifyHeaderWithSets(encoded, genesis, validatorSet(genesis), validatorSet(genesis)); err != nil {
		t.Fatal("actual quorum-signed remote LIGHT floor", err)
	}
	db, err := dbm.NewGoLevelDBWithOpts("blockstore", filepath.Join(root, "data"), &opt.Options{ReadOnly: true, ErrorIfMissing: true, Strict: opt.StrictAll})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = db.Close() })
	originals := cmtstore.NewBlockStore(db)
	targetRoot := t.TempDir()
	app, err := newFinancialLedger(genesis, anchor, targetRoot, true)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = app.Close() })
	mem := dbm.NewMemDB()
	t.Cleanup(func() { _ = mem.Close() })
	blocks := cmtstore.NewBlockStore(mem)
	fresh := true
	boot := Bootstrap{ExpectedFresh: &fresh, Genesis: genesis, GenesisHash: anchor, Root: targetRoot,
		public: &nativePublicBootstrap{Role: "REPLICA"}}
	pv, err := newNativeObserverPV(cmted.PrivKey(publicFixtureKey("ordinary-catchup-node")).PubKey().Bytes())
	if err != nil {
		t.Fatal(err)
	}
	return app, boot, ownedRecoveryFloor{height: signed.Height, block: hex.EncodeToString(signed.Header.Hash())}, blocks, originals, pv
}

func TestOwnedRecoveryFloorOrdinaryReplicaWaitsForExactSignedFloor(t *testing.T) {
	app, boot, floor, blocks, originals, pv := recoveryFloorOrdinaryFixture(t)
	if !canOwnedRecoveryNodeCatchup(context.Background(), boot, app, floor, blocks, pv) {
		t.Fatal("ordinary audited empty replica cannot catch up to its remote floor")
	}
	ctx, recovery := nativeRecoveryTestContext(t, io.Discard, "SDK_START")
	if err := recovery.sealSDKRecovery(0); err != nil {
		t.Fatal(err)
	}
	lifetime, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()
	done := make(chan error, 1)
	go func() { done <- waitOwnedRecoveryNodeFloor(lifetime, app, floor, blocks, 0) }()
	select {
	case err := <-done:
		t.Fatal("remote certificate/empty blockstore cannot satisfy readiness", err)
	case <-time.After(60 * time.Millisecond):
	}
	recovery.mu.Lock()
	work := recovery.work
	recovery.mu.Unlock()
	if work != 0 {
		t.Fatal("waiting invented completed work")
	}
	client, err := newOwnedLedgerClientCreator(app, lifetime).NewABCIClient()
	if err != nil {
		t.Fatal(err)
	}
	set := validatorSet(boot.Genesis)
	for height := int64(1); height < floor.height; height++ {
		block := originals.LoadBlock(height)
		commit := originals.LoadSeenCommit(height)
		encoded, err := cmtjson.Marshal(&types.SignedHeader{Header: &block.Header, Commit: commit})
		if err != nil {
			t.Fatal(err)
		}
		if _, err = verifyHeaderWithSets(encoded, boot.Genesis, set, set); err != nil {
			t.Fatal("SDK quorum must authenticate each received full block", err)
		}
		parts, err := block.MakePartSet(types.BlockPartSizeBytes)
		if err != nil {
			t.Fatal(err)
		}
		blocks.SaveBlock(block, parts, commit)
		txs := make([][]byte, len(block.Txs))
		for index, tx := range block.Txs {
			txs[index] = tx
		}
		if _, err = client.FinalizeBlock(context.TODO(), &abci.RequestFinalizeBlock{Height: height, Time: block.Time, Txs: txs}); err != nil {
			t.Fatal("actual SDK local-client execution of signed original", err)
		}
		if _, err = client.Commit(context.TODO(), &abci.RequestCommit{}); err != nil {
			t.Fatal(err)
		}
		app.mu.RLock()
		matches := bytes.Equal(mustOwnedFloorRoot(app.state.StateRoot), originals.LoadBlock(height+1).AppHash)
		app.mu.RUnlock()
		if !matches {
			t.Fatal("reexecuted state does not match the next quorum-signed SDK header")
		}
	}
	select {
	case err := <-done:
		t.Fatal("app height without the exact floor block satisfied readiness", err)
	case <-time.After(35 * time.Millisecond):
	}
	block := originals.LoadBlock(floor.height)
	parts, err := block.MakePartSet(types.BlockPartSizeBytes)
	if err != nil {
		t.Fatal(err)
	}
	blocks.SaveBlock(block, parts, originals.LoadSeenCommit(floor.height))
	if err := <-done; err != nil {
		t.Fatal("exact retained floor plus real committed originals", err)
	}
	recovery.mu.Lock()
	work, processed := recovery.work, recovery.processed
	recovery.mu.Unlock()
	if work != uint64(floor.height-1) || processed == nil || *processed != floor.height-1 {
		t.Fatal("catch-up progress must count only newly committed execution")
	}
	if cut, err := recovery.auditedColdCut(); err != nil || cut != 0 || recovery.sdkRecoveryActive.Load() {
		t.Fatal("live catch-up changed immutable constructor audit cut")
	}
	wrong := ownedRecoveryFloor{height: floor.height, block: strings.Repeat("0", 64)}
	if err := waitOwnedRecoveryNodeFloor(lifetime, app, wrong, blocks, floor.height-1); !errors.Is(err, errOwnedRecoveryFloor) {
		t.Fatal("equal-height wrong floor accepted", err)
	}
	if canOwnedRecoveryNodeCatchup(lifetime, boot, app, wrong, blocks, pv) {
		t.Fatal("an existing equal/wrong floor became a catch-up exemption")
	}
}

func TestOwnedRecoveryFloorCatchupEligibilityAndCancelledAppLock(t *testing.T) {
	app, boot, floor, blocks, _, pv := recoveryFloorOrdinaryFixture(t)
	validator := boot
	public := *boot.public
	public.Role = "VALIDATOR"
	validator.public = &public
	if canOwnedRecoveryNodeCatchup(context.Background(), validator, app, floor, blocks, pv) ||
		canOwnedRecoveryNodeCatchup(context.Background(), boot, app, floor, blocks, nil) {
		t.Fatal("validator/nonobserver entered replica catch-up")
	}
	backend := app.financial.(*financialNativeApplication)
	backend.store.head.Recovery = &financialStoreRecovery{}
	if canOwnedRecoveryNodeCatchup(context.Background(), boot, app, floor, blocks, pv) {
		t.Fatal("archive-restored state entered ordinary catch-up")
	}
	backend.store.head.Recovery = nil
	ctx, recovery := nativeRecoveryTestContext(t, io.Discard, "SDK_START")
	if err := recovery.sealSDKRecovery(0); err != nil {
		t.Fatal(err)
	}
	bounded, cancel := context.WithTimeout(ctx, 60*time.Millisecond)
	defer cancel()
	app.mu.Lock()
	done := make(chan error, 1)
	go func() { done <- waitOwnedRecoveryNodeFloor(bounded, app, floor, blocks, 0) }()
	select {
	case err := <-done:
		app.mu.Unlock()
		if !errors.Is(err, context.DeadlineExceeded) {
			t.Fatal("cancelled app-lock wait", err)
		}
	case <-time.After(time.Second):
		app.mu.Unlock()
		t.Fatal("app mutex hid owned cancellation")
	}
	if recovery.work != 0 {
		t.Fatal("contended/cancelled wait renewed progress")
	}
}
