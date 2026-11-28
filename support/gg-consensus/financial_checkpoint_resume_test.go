//go:build !js

package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"strconv"
	"testing"

	abci "github.com/cometbft/cometbft/abci/types"
	cmted "github.com/cometbft/cometbft/crypto/ed25519"
	cmtjson "github.com/cometbft/cometbft/libs/json"
	"github.com/cometbft/cometbft/types"
	"github.com/syndtr/goleveldb/leveldb"
	"github.com/syndtr/goleveldb/leveldb/opt"
)

func TestFinancialCheckpointResumeWithSuffixAndFullReplayFallback(t *testing.T) {
	ctx := context.Background()
	model, keys, producers := publicProtocolFixture(t)
	genesis, anchor := model.genesis, model.anchor
	parent := t.TempDir()
	native := filepath.Join(parent, "native")
	if err := os.Mkdir(native, 0700); err != nil {
		t.Fatal(err)
	}
	app, err := newFinancialLedgerContext(ctx, genesis, anchor, native, true)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = app.Close() })
	backend := app.financial.(*financialNativeApplication)
	payer := keys[genesis.FinancialAccounts.Allocations[0].Address]
	worker := publicFixtureKey("checkpoint-resume-worker")
	receiver := publicFixtureAddress(publicFixtureKey("checkpoint-resume-receiver"))
	pay := func(index int) string {
		payment := publicFixturePayment(backend.current, payer, receiver, uint64(index), "17")
		_, block, id := publicFixtureBlock(t, backend.current, producers[index], worker, []Envelope{payment})
		commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, block))
		return id
	}
	firstBlock := pay(0)
	checkpointState := copyState(app.state)
	if err := backend.store.history.drainTo(ctx, backend.store.head, 0); err != nil {
		t.Fatal(err)
	}
	archiveSegments := int64(backend.store.history.head.Segments)
	cut, err := backend.current.prepareCut()
	if err != nil {
		t.Fatal(err)
	}
	commitFinancialSDK(t, app, cut)
	secondBlock := pay(1)
	commitFinancialSDK(t, app, nil)
	wantState, wantHistory := canonical(app.state), canonical(app.history)
	queryReceipt := func(t *testing.T, ledger *Ledger, block string, at State) []byte {
		t.Helper()
		query, err := ledger.Query(ctx, &abci.RequestQuery{
			Path: "/gg/financial-dag/receipt", Height: at.Height,
			Data: canonical(financialReceiptSelector{Block: block, Index: 0}),
		})
		var receipt financialCertifiedReceipt
		if err != nil || query == nil || query.Code != 0 || query.Height != at.Height ||
			decodeStrict(query.Value, &receipt) != nil || checkFinancialCertifiedReceipt(receipt, at, genesis) != nil {
			t.Fatal("receipt query failed at its exact retained height", at.Height, err, query)
		}
		return query.Value
	}
	priorReceipt := queryReceipt(t, app, firstBlock, checkpointState)
	latestReceipt := queryReceipt(t, app, secondBlock, app.state)
	latestHeight := app.state.Height
	logicalRecords, err := backend.store.history.logicalKeyCount(ctx)
	if err != nil {
		t.Fatal(err)
	}
	if err := app.Close(); err != nil {
		t.Fatal(err)
	}

	signers := make([]cmted.PrivKey, 0, len(genesis.Validators))
	for _, validator := range genesis.Validators {
		signers = append(signers, cmted.PrivKey(keys[validator]))
	}
	tip := financialFixtureSDKChain(t, genesis, anchor, native, app.state, signers)
	sdk, closeSDK, err := openFinancialSDKBlockStore(native, 1, tip.Height)
	if err != nil {
		t.Fatal(err)
	}
	certificateHeight := checkpointState.Height + 1
	metadata, commit := sdk.LoadBlockMeta(certificateHeight), sdk.LoadBlockCommit(certificateHeight)
	if err := closeSDK(); err != nil {
		t.Fatal(err)
	}
	if metadata == nil || commit == nil || certificateHeight >= tip.Height {
		t.Fatal("fixture did not retain a signed non-tip certificate")
	}
	header, err := cmtjson.Marshal(&types.SignedHeader{Header: &metadata.Header, Commit: commit})
	if err != nil {
		t.Fatal(err)
	}
	certificate := dagArchiveCertificate{Genesis: genesis, GenesisHash: anchor, Schema: "gg.consensus.proof.v1", SignedHeader: header, State: checkpointState}
	floor := ownedRecoveryFloor{height: certificateHeight, block: hex.EncodeToString(commit.BlockID.Hash)}
	var archive bytes.Buffer
	if _, err := exportFinancialArchive(ctx, &archive, financialArchiveCommand{Root: native,
		Genesis: genesis, GenesisHash: anchor, Certificate: &certificate}); err != nil {
		t.Fatal("export earlier certified history", err)
	}
	archivePath := filepath.Join(parent, "history.ggfin")
	if err := os.WriteFile(archivePath, archive.Bytes(), 0600); err != nil {
		t.Fatal(err)
	}
	directory := filepath.Join(parent, financialOwnedCheckpointDirectory)
	if _, err := createFinancialCheckpoint(ctx, financialCheckpointCreateCommand{
		ArchivePath: archivePath, MaximumBytes: 1024 * 1024,
		financialCheckpointCommand: financialCheckpointCommand{Directory: directory, Genesis: genesis, GenesisHash: anchor,
			MinimumCertificateHeight: floor.height, MinimumCertificateBlock: floor.block},
	}); err != nil {
		t.Fatal("create execution checkpoint", err)
	}
	start := context.WithValue(ctx, ownedRecoveryFloorKey{}, floor)
	checkOpen := func(t *testing.T, start context.Context, used bool) {
		t.Helper()
		cold, err := newFinancialLedgerContext(start, genesis, anchor, native, false)
		if err != nil {
			t.Fatal("cold start", err)
		}
		t.Cleanup(func() { _ = cold.Close() })
		backend := cold.financial.(*financialNativeApplication)
		if backend.store.checkpointUsed != used || !bytes.Equal(canonical(cold.state), wantState) || !bytes.Equal(canonical(cold.history), wantHistory) {
			t.Fatal("cold recovery selected the wrong path or changed retained state", backend.store.checkpointUsed, used)
		}
		mode := "FULL_REPLAY"
		if used {
			mode = "CHECKPOINT_AND_SUFFIX"
		}
		status, height, err := backend.LocalHistoryStatus(ctx)
		if err != nil || height != latestHeight || status["mode"] != mode || status["checkpoint_trusted"] != used ||
			status["full_replay_required_on_cold_start"] != !used || status["verified_through"] != strconv.FormatInt(latestHeight, 10) {
			t.Fatal("cold history report does not describe the recovery path", status, err)
		}
		if got := queryReceipt(t, cold, firstBlock, checkpointState); !bytes.Equal(got, priorReceipt) {
			t.Fatal("recovery altered the historical prefix receipt")
		}
		if got := queryReceipt(t, cold, secondBlock, cold.state); !bytes.Equal(got, latestReceipt) {
			t.Fatal("recovery altered the replayed suffix receipt")
		}
	}

	t.Run("checkpoint_and_signed_suffix", func(t *testing.T) {
		checkOpen(t, start, true)
	})
	t.Run("older_checkpoint_is_anchored_at_newer_local_sdk_floor", func(t *testing.T) {
		newer := ownedRecoveryFloor{height: tip.Height, block: hex.EncodeToString(tip.Commit.BlockID.Hash)}
		checkOpen(t, context.WithValue(ctx, ownedRecoveryFloorKey{}, newer), true)
	})
	t.Run("reports_verified_step_counts_without_claiming_readiness", func(t *testing.T) {
		var frames bytes.Buffer
		measured, recovery := nativeRecoveryTestContext(t, &frames, "VERIFY_HISTORY")
		recovery.stepProgressEnabled = true
		newer := ownedRecoveryFloor{height: tip.Height, block: hex.EncodeToString(tip.Commit.BlockID.Hash)}
		checkOpen(t, context.WithValue(measured, ownedRecoveryFloorKey{}, newer), true)

		want := map[string]int64{
			"ARCHIVE_SEGMENTS":   archiveSegments,
			"STORE_RECORDS":      logicalRecords,
			"CHECKPOINT_HEIGHTS": tip.Height - 1,
			"HISTORY_REPLAY":     latestHeight - checkpointState.Height,
		}
		completed := make(map[string]int64)
		scanner := bufio.NewScanner(&frames)
		for scanner.Scan() {
			var frame struct {
				Ready bool `json:"native_node_ready"`
				Step  *struct {
					Step        string
					Done, Total int64
				} `json:"step_progress"`
			}
			if err := json.Unmarshal(scanner.Bytes(), &frame); err != nil || frame.Ready {
				t.Fatal("invalid recovery progress frame", err)
			}
			if step := frame.Step; step != nil {
				if step.Total <= 0 || step.Total != want[step.Step] || step.Done < completed[step.Step] || step.Done > step.Total {
					t.Fatal("wrong measured recovery range", step)
				}
				completed[step.Step] = step.Done
			}
		}
		if err := scanner.Err(); err != nil {
			t.Fatal(err)
		}
		for step, total := range want {
			if total <= 0 || completed[step] != total {
				t.Fatal("missing completed step", step, completed[step], total)
			}
		}
	})
	t.Run("older_checkpoint_does_not_bypass_conflicting_newer_floor", func(t *testing.T) {
		conflict := ownedRecoveryFloor{height: tip.Height, block: hashHex([]byte("conflicting newer SDK block"))}
		checkOpen(t, context.WithValue(ctx, ownedRecoveryFloorKey{}, conflict), false)
	})
	t.Run("damaged_optional_checkpoint_uses_full_replay", func(t *testing.T) {
		window := filepath.Join(directory, financialCheckpointWindowFile)
		saved, err := os.ReadFile(window)
		if err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() {
			if err := os.WriteFile(window, saved, 0600); err != nil {
				t.Error(err)
			}
		})
		if err := os.WriteFile(window, []byte("[]"), 0600); err != nil {
			t.Fatal(err)
		}
		checkOpen(t, start, false)
	})
	t.Run("damaged_prefix_receipt_index_never_opens", func(t *testing.T) {
		db, err := leveldb.OpenFile(filepath.Join(native, "gg-financial-dag.leveldb"), &opt.Options{ErrorIfMissing: true})
		if err != nil {
			t.Fatal(err)
		}
		writeErr := db.Put([]byte(financialBlockOrderKey(1)), []byte(secondBlock), &opt.WriteOptions{Sync: true})
		closeErr := db.Close()
		if writeErr != nil || closeErr != nil {
			t.Fatal("could not modify the fixture's first derived index entry", writeErr, closeErr)
		}
		cold, err := newFinancialLedgerContext(start, genesis, anchor, native, false)
		if cold != nil {
			_ = cold.Close()
		}
		if err == nil || cold != nil {
			t.Fatal("cold startup accepted a mismatching durable receipt index", err)
		}
	})
}
