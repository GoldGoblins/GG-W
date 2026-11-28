//go:build !js

package main

import (
	"bytes"
	"context"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"testing"

	cmted "github.com/cometbft/cometbft/crypto/ed25519"
	cmtjson "github.com/cometbft/cometbft/libs/json"
	"github.com/syndtr/goleveldb/leveldb"
	"github.com/syndtr/goleveldb/leveldb/opt"
)

func TestCreateFinancialCheckpointFromSignedArchive(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, producers, root := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	worker := publicFixtureKey("checkpoint-export-worker")
	receiver := publicFixtureAddress(publicFixtureKey("checkpoint-export-receiver"))
	commitPayment := func(index int) {
		payment := publicFixturePayment(backend.current, payer, receiver, uint64(index), "17")
		_, block, _ := publicFixtureBlock(t, backend.current, producers[index], worker, []Envelope{payment})
		commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, block))
	}
	commitPayment(0)
	cut, err := backend.current.prepareCut()
	if err != nil {
		t.Fatal(err)
	}
	commitFinancialSDK(t, app, cut)
	commitPayment(1)
	commitFinancialSDK(t, app, nil)
	state := copyState(app.state)
	if err := app.Close(); err != nil {
		t.Fatal(err)
	}
	signers := make([]cmted.PrivKey, 0, len(app.genesis.Validators))
	for _, key := range app.genesis.Validators {
		signers = append(signers, cmted.PrivKey(keys[key]))
	}
	signed := financialFixtureSDKChain(t, app.genesis, app.anchor, root, state, signers)
	header, err := cmtjson.Marshal(signed)
	if err != nil {
		t.Fatal(err)
	}
	certificate := dagArchiveCertificate{
		Genesis: app.genesis, GenesisHash: app.anchor, SignedHeader: header,
		Schema: "gg.consensus.proof.v1", State: state,
	}
	parent := t.TempDir()
	request := financialCheckpointCreateCommand{
		financialCheckpointCommand: financialCheckpointCommand{
			Directory: filepath.Join(parent, "checkpoint"), Genesis: app.genesis, GenesisHash: app.anchor,
			MinimumCertificateHeight: signed.Height, MinimumCertificateBlock: hex.EncodeToString(signed.Commit.BlockID.Hash),
		},
		ArchivePath: filepath.Join(parent, "history.ggfin"), MaximumBytes: 1024 * 1024,
	}
	var archive bytes.Buffer
	_, err = exportFinancialArchive(ctx, &archive, financialArchiveCommand{
		Root: root, Genesis: app.genesis, GenesisHash: app.anchor, Certificate: &certificate,
	})
	if err != nil || !bytes.HasPrefix(archive.Bytes(), []byte(financialSDKArchiveMagic)) || state.FinancialDAG.Applied != 2 {
		t.Fatal("signed SDK archive fixture", err)
	}
	if err := os.WriteFile(request.ArchivePath, archive.Bytes(), 0600); err != nil {
		t.Fatal(err)
	}
	defer func() {
		got, err := os.ReadFile(request.ArchivePath)
		if err != nil || !bytes.Equal(got, archive.Bytes()) {
			t.Fatal("source archive changed", err)
		}
	}()

	t.Run("archive_roundtrip", func(t *testing.T) {
		result, err := runFinancialCheckpointCreateCommand(canonical(request))
		if err != nil || result["verified"] != true || result["state_root"] != state.StateRoot ||
			result["certificate_height"] != signed.Height || result["original_history_replayed"] != true {
			t.Fatal("checkpoint creation did not verify the archived originals", err)
		}
		verified, err := runFinancialCheckpointCommand(canonical(request.financialCheckpointCommand))
		if err != nil || verified["verified"] != true || verified["state_root"] != state.StateRoot ||
			verified["application_height"] != state.Height || verified["validator_signing_state_restored"] != false {
			t.Fatal("checkpoint could not be verified independently", err)
		}
		if _, found := verified["historical_states_verified"]; found {
			t.Fatal("standalone verification claimed to authenticate the historical states")
		}
	})

	t.Run("sdk_linked_original_journal", func(t *testing.T) {
		verify := request.financialCheckpointCommand
		verify.HistoryRoot = root
		result, err := runFinancialCheckpointCommand(canonical(verify))
		if err != nil || result["verified"] != true || result["state_root"] != state.StateRoot ||
			result["original_journal_verified_through"] != state.Height || result["original_history_replayed"] != false ||
			result["historical_states_verified"] != int(state.Height+1) {
			t.Fatal("checkpoint did not independently bind the original journal", err)
		}
	})

	t.Run("historical_state_disagrees_with_sdk", func(t *testing.T) {
		manifestPath := filepath.Join(request.Directory, "manifest.json")
		windowPath := filepath.Join(request.Directory, "state-window.json")
		manifestRaw, err := os.ReadFile(manifestPath)
		if err != nil {
			t.Fatal(err)
		}
		windowRaw, err := os.ReadFile(windowPath)
		if err != nil {
			t.Fatal(err)
		}
		var checkpoint financialExecutionCheckpoint
		var window []State
		if decodeStrict(manifestRaw, &checkpoint) != nil || checkpoint.StateWindowHash != hashHex(windowRaw) ||
			decodeStrict(windowRaw, &window) != nil || !bytes.Equal(windowRaw, canonical(window)) ||
			int64(len(window)) != state.Height+1 || len(window) < 3 ||
			!bytes.Equal(canonical(window[0]), canonical(initialState(app.genesis, app.anchor))) ||
			!bytes.Equal(canonical(window[len(window)-1]), canonical(state)) {
			t.Fatal("checkpoint did not contain its contiguous genesis-to-certificate state window")
		}
		t.Cleanup(func() {
			if err := os.WriteFile(windowPath, windowRaw, 0600); err != nil {
				t.Error(err)
			}
			if err := os.WriteFile(manifestPath, manifestRaw, 0600); err != nil {
				t.Error(err)
			}
		})
		writeWindow := func(states []State) {
			t.Helper()
			raw := canonical(states)
			checkpoint.StateWindowHash = hashHex(raw)
			if err := os.WriteFile(windowPath, raw, 0600); err != nil {
				t.Fatal(err)
			}
			if err := os.WriteFile(manifestPath, canonical(checkpoint), 0600); err != nil {
				t.Fatal(err)
			}
		}
		verify := request.financialCheckpointCommand
		writeWindow(append([]State{window[0]}, window[2:]...))
		if result, err := runFinancialCheckpointCommand(canonical(verify)); !errors.Is(err, errFinancialCheckpointData) || result != nil {
			t.Fatal("standalone verification accepted a gap in the state window", err)
		}

		altered := copyState(window[1])
		when, valid := dagDecimalNs(altered.Protocol.TimeNs)
		if !valid {
			t.Fatal("fixture state has no valid protocol time")
		}
		altered.Protocol.TimeNs = strconv.FormatInt(when+1, 10)
		sealState(&altered)
		if err := validateState(altered, app.genesis, app.anchor); err != nil || altered.StateRoot == window[1].StateRoot {
			t.Fatal("mutation must change the root of the earlier state and preserve its validity", err)
		}
		window[1] = altered
		writeWindow(window)
		if result, err := runFinancialCheckpointCommand(canonical(verify)); err != nil || result["verified"] != true {
			t.Fatal("altered state window was not structurally valid", err)
		}
		verify.HistoryRoot = root
		if result, err := runFinancialCheckpointCommand(canonical(verify)); !errors.Is(err, errFinancialCheckpointJournal) || result != nil {
			t.Fatal("modified historical state escaped SDK verification", err)
		}
	})

	t.Run("older_floor_ancestry", func(t *testing.T) {
		verify := request.financialCheckpointCommand
		verify.HistoryRoot = root
		verify.MinimumCertificateHeight = signed.Height - 1
		headerAt, _, closeHeaders, _, err := financialSDKHeaderSource(root, nil, financialStoreHead{}, signed.Height)
		if err != nil {
			t.Fatal(err)
		}
		raw, readErr := headerAt(verify.MinimumCertificateHeight)
		closeErr := closeHeaders()
		older, err := checkedFinancialSDKHeader(raw, verify.Genesis, verify.MinimumCertificateHeight)
		if readErr != nil || closeErr != nil || err != nil {
			t.Fatal("missing earlier SDK header", readErr, closeErr, err)
		}
		verify.MinimumCertificateBlock = hex.EncodeToString(older.Hash())
		standalone := verify
		standalone.HistoryRoot = ""
		if result, err := runFinancialCheckpointCommand(canonical(standalone)); !errors.Is(err, errFinancialCheckpointAncestry) || result != nil {
			t.Fatal("standalone checkpoint accepted an older floor without ancestry", err)
		}
		if result, err := runFinancialCheckpointCommand(canonical(verify)); err != nil || result["original_journal_verified_through"] != state.Height {
			t.Fatal("checkpoint rejected a proven earlier floor", err)
		}
		create := request
		create.financialCheckpointCommand = standalone
		create.Directory = filepath.Join(t.TempDir(), "older-floor")
		if result, err := runFinancialCheckpointCreateCommand(canonical(create)); err != nil || result["verified"] != true {
			t.Fatal("checkpoint creation rejected the earlier floor in the original SDK archive", err)
		}
		verify.MinimumCertificateBlock = hashHex([]byte("unrelated block at the earlier floor"))
		if result, err := runFinancialCheckpointCommand(canonical(verify)); err == nil || result != nil {
			t.Fatal("a newer checkpoint bypassed the conflicting earlier floor", err)
		}
		create.MinimumCertificateBlock = verify.MinimumCertificateBlock
		create.Directory = filepath.Join(t.TempDir(), "unrelated-floor")
		if result, err := runFinancialCheckpointCreateCommand(canonical(create)); err == nil || result != nil {
			t.Fatal("checkpoint creation bypassed the earlier floor in the original SDK archive", err)
		}
		export := create.pin()
		export.Root, export.Certificate = root, &certificate
		if result, err := exportFinancialArchive(ctx, io.Discard, export); err == nil || result != nil {
			t.Fatal("archive export bypassed the conflicting earlier floor", err)
		}
	})

	t.Run("canonical_original_bytes_disagree_with_sdk", func(t *testing.T) {
		dbPath := filepath.Join(root, "gg-financial-dag.leveldb")
		database, err := leveldb.OpenFile(dbPath, &opt.Options{ErrorIfMissing: true})
		if err != nil {
			t.Fatal(err)
		}
		defer database.Close()
		keys := [][]byte{[]byte(financialHeightKey(state.Height - 1)), []byte(financialHeightKey(state.Height)), []byte("head")}
		original := make([][]byte, len(keys))
		for i, key := range keys {
			if original[i], err = database.Get(key, nil); err != nil {
				t.Fatal(err)
			}
		}
		var payment, tail financialJournalEntry
		var head financialStoreHead
		var batch financialDagBatch
		if decodeStrict(original[0], &payment) != nil || decodeStrict(original[1], &tail) != nil ||
			decodeStrict(original[2], &head) != nil || decodeStrict(payment.Transaction, &batch) != nil || len(batch.Blocks) != 1 {
			t.Fatal("invalid source fixture")
		}
		var block financialProtocolBlock
		raw, err := base64.StdEncoding.DecodeString(batch.Blocks[0])
		if err != nil || decodeStrict(raw, &block) != nil || len(block.Signature) != 128 {
			t.Fatal("invalid signed block fixture", err)
		}
		replacement := "0"
		if block.Signature[0] == '0' {
			replacement = "1"
		}
		block.Signature = replacement + block.Signature[1:]
		batch.Blocks[0] = base64.StdEncoding.EncodeToString(canonical(block))
		payment.Transaction = canonical(batch)
		alteredPayment := canonical(payment)
		// Preserve the local journal hash chain and record sizes. Only the SDK
		// DataHash still points to the original signed block bytes.
		tail.Previous = financialJournalHash(alteredPayment)
		alteredTail := canonical(tail)
		head.Journal = financialJournalHash(alteredTail)
		altered := [][]byte{alteredPayment, alteredTail, canonical(head)}
		mutations := new(leveldb.Batch)
		for i, key := range keys {
			if len(altered[i]) != len(original[i]) || bytes.Equal(altered[i], original[i]) {
				t.Fatal("mutation must keep the original size and change its bytes")
			}
			mutations.Put(key, altered[i])
		}
		t.Cleanup(func() {
			db, err := leveldb.OpenFile(dbPath, &opt.Options{ErrorIfMissing: true})
			if err != nil {
				t.Error("reopen fixture to restore original records", err)
				return
			}
			undo := new(leveldb.Batch)
			for i, key := range keys {
				undo.Put(key, original[i])
			}
			if err := db.Write(undo, &opt.WriteOptions{Sync: true}); err != nil {
				t.Error("restore original fixture records", err)
			}
			if err := db.Close(); err != nil {
				t.Error("close restored fixture", err)
			}
		})
		if err := database.Write(mutations, &opt.WriteOptions{Sync: true}); err != nil {
			t.Fatal(err)
		}
		if err := database.Close(); err != nil {
			t.Fatal(err)
		}
		verify := request.financialCheckpointCommand
		verify.HistoryRoot = root
		if result, err := runFinancialCheckpointCommand(canonical(verify)); err == nil || result != nil {
			t.Fatal("modified canonical original bytes escaped SDK verification", err)
		}
	})

	for _, scenario := range []string{"conflicting_pin", "size_budget"} {
		t.Run(scenario, func(t *testing.T) {
			rejected := request
			rejected.Directory = filepath.Join(parent, scenario)
			if scenario == "conflicting_pin" {
				rejected.MinimumCertificateBlock = hashHex([]byte("other signed tip"))
			} else {
				rejected.MaximumBytes = 1
			}
			if result, err := createFinancialCheckpoint(ctx, rejected); err == nil || result != nil {
				t.Fatal("invalid export succeeded", err)
			}
			if _, err := os.Lstat(filepath.Join(rejected.Directory, "manifest.json")); !os.IsNotExist(err) {
				t.Fatal("failed export published a manifest", err)
			}
		})
	}

	t.Run("destination_ownership", func(t *testing.T) {
		occupied := request
		occupied.Directory = filepath.Join(parent, "occupied")
		if err := os.Mkdir(occupied.Directory, 0700); err != nil {
			t.Fatal(err)
		}
		name := filepath.Join(occupied.Directory, "keep.txt")
		want := []byte("existing owner content")
		if err := os.WriteFile(name, want, 0600); err != nil {
			t.Fatal(err)
		}
		if result, err := createFinancialCheckpoint(ctx, occupied); err == nil || result != nil {
			t.Fatal("export accepted an existing directory", err)
		}
		entries, err := os.ReadDir(occupied.Directory)
		if err != nil || len(entries) != 1 || entries[0].Name() != "keep.txt" {
			t.Fatal("existing destination inventory changed", err)
		}
		got, err := os.ReadFile(name)
		if err != nil || !bytes.Equal(got, want) {
			t.Fatal("existing destination bytes changed", err)
		}
	})
}

func TestFinancialCheckpointWindowFirstHeight(t *testing.T) {
	for _, height := range []struct {
		last  int64
		first int64
	}{{0, 0}, {255, 0}, {256, 1}, {44895, 44640}} {
		if got := financialCheckpointWindowFirstHeight(height.last); got != height.first {
			t.Errorf("window ending at %d starts at %d, want %d", height.last, got, height.first)
		}
	}
}
