package main

import (
	"bytes"
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"path/filepath"
	"slices"
	"strconv"
	"testing"

	dbm "github.com/cometbft/cometbft-db"
	abci "github.com/cometbft/cometbft/abci/types"
	cmted "github.com/cometbft/cometbft/crypto/ed25519"
	cmtjson "github.com/cometbft/cometbft/libs/json"
	cmtstore "github.com/cometbft/cometbft/store"
	"github.com/cometbft/cometbft/types"
)

func TestFinancialHistoryQueryReadsStoppedStoreAtPinnedCertificate(t *testing.T) {
	app, backend, keys, producers, root := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	receiver := publicFixtureAddress(publicFixtureKey("offline-query-receiver"))
	payment := publicFixturePayment(backend.current, payer, receiver, 0, "7")
	block, raw, id := publicFixtureBlock(t, backend.current, producers[0], publicFixtureKey("offline-query-worker"), []Envelope{payment})
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, raw))
	commitFinancialSDK(t, app, nil)
	second := publicFixturePayment(backend.current, payer, receiver, 1, "8")
	rejected := publicFixturePayment(backend.current, payer, receiver, 0, "9")
	_, secondRaw, secondID := publicFixtureBlock(t, backend.current, producers[1], publicFixtureKey("offline-query-worker"), []Envelope{second, rejected})
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, secondRaw))
	for range financialHistoryDetailedWindowLimit {
		commitFinancialSDK(t, app, nil)
	}
	packet := publicFixturePacket(t, app, keys)
	t.Run("live payment amount follows committed applied payments", func(t *testing.T) {
		for _, test := range []struct {
			selector     financialVolumeSelector
			start, count uint64
			total        string
			origin       bool
		}{
			{financialVolumeSelector{Start: 1, Live: true}, 1, 2, "15", true},
			{financialVolumeSelector{Start: 2, Previous: id, Live: true}, 2, 1, "8", false},
			{financialVolumeSelector{Start: 2, Previous: secondID, Live: true}, 1, 2, "15", true},
		} {
			reply, err := app.Query(context.Background(), &abci.RequestQuery{Path: "/gg/financial-dag/payment-volume",
				Height: packet.State.Height, Data: canonical(test.selector)})
			var page financialVolumePage
			if err != nil || reply.Code != 0 || decodeStrict(reply.Value, &page) != nil ||
				page.Schema != "gg.financial.payment-volume.live.v1" || page.Start != test.start ||
				page.End != 2 || page.LastBlock != secondID || page.Applied != test.count ||
				page.Atomic != test.total || page.Origin != test.origin || page.StateRoot != packet.State.StateRoot ||
				(test.start == 2 && page.BaseBlock != id) || (test.start == 1 && page.BaseBlock != "") {
				t.Fatalf("wrong applied volume at the certified SDK state: %+v, %v", page, err)
			}
		}
		earlier, err := app.Query(context.Background(), &abci.RequestQuery{Path: "/gg/financial-dag/payment-volume",
			Height: 2, Data: canonical(financialVolumeSelector{Start: 1, Live: true})})
		var page financialVolumePage
		if err != nil || earlier.Code != 0 || decodeStrict(earlier.Value, &page) != nil ||
			page.End != 1 || page.LastBlock != id || page.Applied != 1 || page.Atomic != "7" {
			t.Fatalf("later payments leaked into an earlier certificate: %+v, %v", page, err)
		}
	})
	tx := financialIntentID(canonical(payment))
	selector := func(start, tx string) []byte {
		return canonical(map[string]string{"start": start, "transaction_id": tx})
	}
	for _, tc := range []struct {
		name  string
		data  []byte
		code  uint32
		match any
	}{
		{"found", selector("2", tx), 0, map[string]any{"block": id, "index": 0}},
		{"absent", selector("2", hashHex([]byte("absent"))), 0, nil},
		{"above pinned state", selector("3", tx), 3, nil},
	} {
		t.Run(tc.name, func(t *testing.T) {
			reply, err := app.Query(context.Background(), &abci.RequestQuery{Path: "/gg/financial-dag/find-receipt", Height: packet.State.Height, Data: tc.data})
			if err != nil || reply.Code != tc.code || reply.Height != packet.State.Height {
				t.Fatalf("unexpected live receipt search code: %+v, %v", reply, err)
			}
			if tc.code == 0 && !bytes.Equal(reply.Value, canonical(map[string]any{
				"schema": "gg.financial.history-find.v1", "height": packet.State.Height,
				"state_root": packet.State.StateRoot, "match": tc.match, "next_start": nil,
			})) {
				t.Fatal("unexpected live receipt search result")
			}
		})
	}
	certificate := dagArchiveCertificate{Schema: packet.Schema, Genesis: packet.Genesis, GenesisHash: packet.GenesisHash,
		State: packet.State, SignedHeader: packet.SignedHeader}
	if err := app.Close(); err != nil {
		t.Fatal(err)
	}

	request := financialHistoryQuery{
		Schema: financialHistoryQuerySchema, Root: root, Genesis: packet.Genesis,
		GenesisHash: packet.GenesisHash, Certificate: &certificate,
	}
	query := func(action string, selector any) any {
		t.Helper()
		request.Action = action
		request.Selector = nil
		if selector != nil {
			request.Selector = json.RawMessage(canonical(selector))
		}
		answer, err := runFinancialHistoryQuery(canonical(request))
		if err != nil || answer["kind"] != action || answer["schema"] != financialHistoryQueryResultSchema {
			t.Fatalf("%s: %v", action, err)
		}
		return answer["result"]
	}

	header := query("certificate", nil).(dagArchiveCertificate)
	if header.State.StateRoot != packet.State.StateRoot {
		t.Fatal("retained certificate changed the committed app hash")
	}
	producer := protocolRegistrySelector{Namespace: "producers", Key: block.Body.ProducerKey}
	registry := query("registry", producer).(financialCertifiedRegistry)
	value, exists, err := checkFinancialCertifiedRegistry(context.Background(), registry, packet.State, packet.Genesis, producer)
	var record protocolProducerRecord
	if err != nil || !exists || decodeStrict(value, &record) != nil || record.Sequence != 1 || record.Head != id {
		t.Fatalf("offline producer proof does not certify the selected head: %v", err)
	}
	other := protocolRegistrySelector{Namespace: "producers", Key: hashHex([]byte("unregistered producer"))}
	if _, _, err := checkFinancialCertifiedRegistry(context.Background(), registry, packet.State, packet.Genesis, other); err == nil {
		t.Fatal("producer proof accepted for a different selector")
	}
	missing := query("registry", other).(financialCertifiedRegistry)
	if _, exists, err := checkFinancialCertifiedRegistry(context.Background(), missing, packet.State, packet.Genesis, other); err != nil || exists {
		t.Fatalf("offline producer absence is not certified: %v", err)
	}
	recent := query("recent", financialRecentSelector{Start: 1, Limit: 2}).(financialHistoryRecent)
	if len(recent.Blocks) != 2 || len(recent.Proofs) != 2 {
		t.Fatal("historical page lacks its complete block proofs")
	}
	for index, identifier := range []string{id, secondID} {
		position := uint64(index + 1)
		row, proof := recent.Blocks[index], recent.Proofs[index]
		if row.Block != identifier || row.Index != position || proof.Context.OrderIndex != position ||
			checkFinancialCertifiedBlock(proof, packet.State, packet.Genesis, identifier) != nil {
			t.Fatal("historical proof is invalid or out of page order")
		}
	}
	var encodedPage map[string]json.RawMessage
	if decodeStrict(canonical(recent), &encodedPage) != nil || encodedPage["blocks"] == nil || encodedPage["proofs"] == nil {
		t.Fatal("proofs are missing from the public page payload")
	}
	blockProof := query("block", financialHistoryQueryBlock{Block: id}).(financialCertifiedBlock)
	if checkFinancialCertifiedBlock(blockProof, packet.State, packet.Genesis, id) != nil {
		t.Fatal("historical block did not authenticate independently")
	}
	receipt := query("receipt", financialReceiptSelector{Block: id, Index: 0}).(financialCertifiedReceipt)
	if checkFinancialCertifiedReceipt(receipt, packet.State, packet.Genesis) != nil || receipt.Receipt.Leaf.TransactionID != tx ||
		receipt.Payment.Body.Amount != "7" || receipt.Payment.Body.Recipient != receiver || receipt.Receipt.Leaf.Outcome != "APPLIED" {
		t.Fatal("historical receipt did not authenticate the exact payment")
	}
	lookup := query("find", map[string]string{"start": "2", "transaction_id": tx}).(map[string]any)
	match := lookup["match"].(map[string]any)
	if match["block"] != id || match["index"] != 0 || !bytes.Equal(canonical(match["receipt"]), canonical(receipt)) {
		t.Fatal("hash search returned a different receipt")
	}
	miss := query("find", map[string]string{"start": "2", "transaction_id": hashHex([]byte("absent"))}).(map[string]any)
	if miss["match"] != nil || miss["next_start"] != nil {
		t.Fatal("search invented history after reading its last canonical position")
	}
	original := query("original", financialHistoryQueryBlock{Block: id}).(financialHistoryOriginal)
	if !bytes.Equal(original.Data, canonical(financialProtocolCore{Body: block.Body, Signature: block.Signature})) ||
		original.Block != id || original.TotalBytes != len(original.Data) || original.WireHash != hashHex(original.Data) {
		t.Fatal("offline reader changed the signed original")
	}

	request.Action, request.Selector, request.Certificate = "receipt", json.RawMessage(canonical(financialReceiptSelector{Block: id, Index: 0})), nil
	if _, err := runFinancialHistoryQuery(canonical(request)); err == nil {
		t.Fatal("query accepted a data request without a pinned certificate")
	}
	corrupt := certificate
	corrupt.State.StateRoot = hashHex([]byte("unauthenticated state"))
	request.Certificate = &corrupt
	if _, err := runFinancialHistoryQuery(canonical(request)); err == nil {
		t.Fatal("query trusted an unauthenticated state")
	}
	request.Certificate = &certificate
	request.Selector = json.RawMessage(canonical(financialHistoryQueryBlock{Block: id}))
	if _, err := runFinancialHistoryQuery(canonical(request)); err == nil {
		t.Fatal("query substituted index zero for an omitted receipt index")
	}

	signers := make([]cmted.PrivKey, 0, len(app.genesis.Validators))
	for _, validator := range app.genesis.Validators {
		signers = append(signers, cmted.PrivKey(keys[validator]))
	}
	tip := financialFixtureSDKChain(t, app.genesis, app.anchor, root, app.state, signers)
	request.Certificate = nil
	fromSDK := query("certificate", nil).(dagArchiveCertificate)
	if fromSDK.State.StateRoot != certificate.State.StateRoot || fromSDK.State.Height != certificate.State.Height {
		t.Fatal("successor SDK commit did not bind the retained head state")
	}

	request.Certificate = &fromSDK
	accountProof := query("account", map[string]string{"address": receiver}).(financialCertifiedAccount)
	account, exists, err := checkFinancialCertifiedAccount(context.Background(), accountProof, fromSDK.State, app.genesis)
	if err != nil || !exists || account.Address != receiver || account.Balance != "15" || account.Nonce != 0 {
		t.Fatal("stopped store did not produce the exact certified recipient account", err)
	}
	absentAddress := publicFixtureAddress(publicFixtureKey("offline-absent-account"))
	absentProof := query("account", map[string]string{"address": absentAddress}).(financialCertifiedAccount)
	if _, exists, err := checkFinancialCertifiedAccount(context.Background(), absentProof, fromSDK.State, app.genesis); err != nil || exists || absentProof.Proof.Address != absentAddress {
		t.Fatal("stopped store did not authenticate account absence", err)
	}
	page := query("inclusion", financialRecentSelector{Start: 1, Limit: 2}).(financialHistoryInclusionPage)
	if page.Schema != "gg.financial.history-inclusion.v1" || page.Height != fromSDK.State.Height ||
		page.StateRoot != fromSDK.State.StateRoot || len(page.Blocks) != 2 || page.SDKWindow != nil {
		t.Fatal("inclusion page failed its certificate binding")
	}
	first := query("volume", financialVolumeSelector{Start: 1, Limit: 1}).(financialVolumePage)
	volume := query("volume", financialVolumeSelector{Start: 2, Limit: 1, Previous: id}).(financialVolumePage)
	if first.Atomic != "7" || first.Applied != 1 || first.LastBlock != id ||
		volume.Atomic != "8" || volume.Applied != 1 || volume.LastBlock != secondID ||
		volume.Start != 2 || volume.End != 2 || volume.Height != fromSDK.State.Height || volume.StateRoot != fromSDK.State.StateRoot {
		t.Fatalf("incorrect certified payment volume: %+v %+v", first, volume)
	}
	wrongVolume := request
	wrongVolume.Action = "volume"
	wrongVolume.Selector = canonical(financialVolumeSelector{Start: 2, Limit: 1, Previous: secondID})
	if _, err := runFinancialHistoryQuery(canonical(wrongVolume)); err == nil {
		t.Fatal("volume continued from an unrelated predecessor")
	}
	sdk, closeSDK, err := openFinancialSDKBlockStore(root, 1, tip.Height)
	if err != nil {
		t.Fatal(err)
	}
	for i, identifier := range []string{id, secondID} {
		height := int64(2*i + 1)
		row := page.Blocks[i]
		header := sdk.LoadBlockMeta(height)
		if header == nil || row.Block != identifier || row.Index != uint64(i+1) || row.Height != height ||
			row.ProducerKey != publicFixtureAddress(producers[i]) ||
			row.Applied != 1 || row.Rejected != i || row.TimeNs != strconv.FormatInt(header.Header.Time.UnixNano(), 10) {
			t.Fatal("DAG row has incorrect authenticated inclusion data", row)
		}
	}
	detailed := query("inclusion", map[string]any{"start": "1", "limit": 2, "include_sdk_window": true}).(financialHistoryInclusionPage)
	if !bytes.Equal(canonical(detailed.Blocks), canonical(page.Blocks)) || len(detailed.SDKWindow) != 3 {
		t.Fatal("opt-in response changed DAG positions or omitted their SDK interval")
	}
	for i, kind := range []string{"FINANCIAL_DAG", "EMPTY", "FINANCIAL_DAG"} {
		height := int64(i + 1)
		header := sdk.LoadBlockMeta(height)
		wantBlocks := 1
		if kind == "EMPTY" {
			wantBlocks = 0
		}
		row := detailed.SDKWindow[i]
		if header == nil || row.Kind != kind || row.Height != height || row.DAGBlocks != wantBlocks ||
			row.Operations != 0 || row.TimeNs != strconv.FormatInt(header.Header.Time.UnixNano(), 10) {
			t.Fatal("incorrect SDK interval row", row)
		}
	}
	wallets := []string{receiver, payment.Body.Sender,
		publicFixtureAddress(publicFixtureKey("offline-route-three")),
		publicFixtureAddress(publicFixtureKey("offline-route-four")),
		publicFixtureAddress(publicFixtureKey("offline-route-five"))}
	routed := query("inclusion", map[string]any{"start": "1", "limit": 2, "route_wallets": wallets}).(financialHistoryInclusionPage)
	if !slices.Equal(routed.RouteWallets, wallets) || len(routed.Blocks) != 2 {
		t.Fatal("route query lost wallet or block order")
	}
	want := [][]int{{0, 0, 0, 0, 0}, {1, 0, 0, 0, 0}, {0, 0, 0, 0, 0}, {0, 0, 0, 0, 0}, {0, 0, 0, 0, 0}}
	for i, row := range routed.Blocks {
		if !bytes.Equal(canonical(row.AppliedRoutes), canonical(want)) || row.Rejected != i || row.Block != page.Blocks[i].Block {
			t.Fatal("route query counted an unapplied payment or reversed its direction", row)
		}
	}
	request.Selector = canonical(map[string]any{"start": "1", "limit": 1, "route_wallets": []string{receiver, receiver}})
	if _, err := runFinancialHistoryQuery(canonical(request)); !errors.Is(err, errFinancialHistoryQuery) {
		t.Fatal("route query accepted duplicate wallet addresses", err)
	}
	if err := closeSDK(); err != nil {
		t.Fatal(err)
	}
	// A quorum certificate for the same state with a different predecessor
	// can prove membership. It cannot authenticate this journal's timestamps.
	request.Certificate = &certificate
	request.Selector = canonical(financialRecentSelector{Start: 1, Limit: 2})
	if _, err := runFinancialHistoryQuery(canonical(request)); !errors.Is(err, errFinancialSDKBinding) {
		t.Fatal("inclusion query accepted an unrelated SDK predecessor", err)
	}
	request.Certificate = &fromSDK
	combined := query("inclusion", map[string]any{"start": "1", "limit": 2, "route_wallets": wallets, "include_sdk_window": true})
	t.Run("running store uses exact certificate and borrowed SDK handle", func(t *testing.T) {
		live, closeOwner := financialInclusionLiveFixture(t, root, fromSDK)
		pin := financialLiveInclusionRequest{CertificateHash: hex.EncodeToString(tip.Commit.BlockID.Hash), StateRoot: fromSDK.State.StateRoot,
			Selector: financialHistoryInclusionSelector{financialRecentSelector: financialRecentSelector{Limit: 2, Start: 1},
				IncludeSDKWindow: true, RouteWallets: wallets}}
		rpc := abci.RequestQuery{Path: "/gg/financial-dag/inclusion", Height: fromSDK.State.Height, Data: canonical(pin)}
		invoke := func(request abci.RequestQuery) *abci.ResponseQuery {
			t.Helper()
			response, err := live.Query(context.Background(), &request)
			if err != nil {
				t.Fatal(err)
			}
			return response
		}
		if reply := invoke(rpc); reply.Code != 0 || reply.Height != rpc.Height || !bytes.Equal(reply.Value, canonical(combined)) {
			t.Fatalf("live and stopped proofs differ at the exact same certified state: %d %s", reply.Code, reply.Log)
		}
		volumeRPC := abci.RequestQuery{Path: "/gg/financial-dag/payment-volume", Height: fromSDK.State.Height,
			Data: canonical(financialVolumeSelector{Start: 2, Limit: 1, Previous: id})}
		if reply := invoke(volumeRPC); reply.Code != 0 || !bytes.Equal(reply.Value, canonical(volume)) {
			t.Fatalf("live and stopped volume differ: %d %s", reply.Code, reply.Log)
		}
		volumeRPC.Data = canonical(financialVolumeSelector{Start: 1, Live: true})
		livePage := invoke(volumeRPC)
		var startingVolume financialVolumePage
		if livePage.Code != 0 || decodeStrict(livePage.Value, &startingVolume) != nil ||
			startingVolume.Start != 3 || startingVolume.End != 2 || startingVolume.Applied != 0 ||
			startingVolume.Atomic != "0" || startingVolume.BaseApplied != "2" ||
			startingVolume.BaseBlock != secondID || !startingVolume.Origin {
			t.Fatalf("recovered process did not use its verified starting point: %+v", startingVolume)
		}
		for _, tc := range []struct {
			name string
			edit func(*abci.RequestQuery)
			want error
		}{
			{"different state root", func(request *abci.RequestQuery) {
				other := pin
				other.StateRoot = hashHex([]byte("other state root"))
				request.Data = canonical(other)
			}, errFinancialLiveHistoryCertificate},
			{"different certificate", func(request *abci.RequestQuery) {
				other := pin
				other.CertificateHash = hashHex([]byte("other certificate"))
				request.Data = canonical(other)
			}, errFinancialLiveHistoryCertificate},
			{"uppercase key", func(request *abci.RequestQuery) {
				request.Data = bytes.Replace(request.Data, []byte("certificate_hash"), []byte("Certificate_Hash"), 1)
			}, errFinancialHistoryQuery},
			{"wrong optional type", func(request *abci.RequestQuery) {
				request.Data = bytes.Replace(request.Data, []byte(`"include_sdk_window":true`), []byte(`"include_sdk_window":null`), 1)
			}, errFinancialHistoryQuery},
			{"unpinned height", func(request *abci.RequestQuery) { request.Height = 0 }, errFinancialHistoryQuery},
			{"proof flag", func(request *abci.RequestQuery) { request.Prove = true }, errFinancialHistoryQuery},
			{"future height", func(request *abci.RequestQuery) { request.Height++ }, errFinancialLiveHistoryUnavailable},
		} {
			t.Run(tc.name, func(t *testing.T) {
				changed := rpc
				tc.edit(&changed)
				if reply := invoke(changed); reply.Code != 3 || reply.Log != tc.want.Error() || len(reply.Value) != 0 {
					t.Fatalf("rejection was %d %s, expected %s", reply.Code, reply.Log, tc.want)
				}
			})
		}
		live.mu.Lock()
		reply := invoke(rpc)
		live.mu.Unlock()
		if reply.Code != 3 || reply.Log != errFinancialLiveHistoryUnavailable.Error() || len(reply.Value) != 0 {
			t.Fatal("live query was not rejected while ledger is busy")
		}
		closeOwner()
		if reply := invoke(rpc); reply.Code != 3 || reply.Log != errFinancialLiveHistoryUnavailable.Error() || len(reply.Value) != 0 {
			t.Fatal("live query outlived its node")
		}
	})
}

func financialInclusionLiveFixture(t *testing.T, root string, certificate dagArchiveCertificate) (*Ledger, context.CancelFunc) {
	t.Helper()
	live, err := newFinancialLedger(certificate.Genesis, certificate.GenesisHash, root, false)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = live.Close() })
	// Hold the SDK's writable handle so the query cannot reopen a second SDK
	// blockstore. Production borrows the handle already owned by CometBFT.
	db, err := dbm.NewGoLevelDB("blockstore", filepath.Join(root, "data"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = db.Close() })
	owner, cancel := context.WithCancel(context.Background())
	t.Cleanup(cancel)
	live.enableFinancialLiveInclusion(owner, cmtstore.NewBlockStore(db))
	return live, cancel
}

func TestFinancialHistoryRoutesRejectAlteredReceiptLeaves(t *testing.T) {
	contextHash := hashHex([]byte("route-context"))
	leaf := financialReceipt{Schema: "gg.financial.receipt.v3", ContextHash: contextHash,
		Outcome: "APPLIED", TransactionID: hashHex([]byte("certified-payment"))}
	archive := financialReceiptArchive{Receipts: []financialReceipt{leaf},
		Summary: financialSummary{ContextHash: contextHash, Transactions: 1, Applied: 1}}
	archive.Summary.ReceiptsRoot = sealFinancialReceiptRoot(archive.Summary, financialReceiptTreeRoot(archive.Receipts))
	ids, err := financialHistoryAppliedReceipts(context.Background(), archive)
	if err != nil || !slices.Equal(ids, []string{leaf.TransactionID}) {
		t.Fatal("matching leaf was not authenticated", err)
	}
	archive.Receipts[0].TransactionID = hashHex([]byte("substituted-payment"))
	if _, err := financialHistoryAppliedReceipts(context.Background(), archive); !errors.Is(err, errFinancialReceipt) {
		t.Fatal("altered leaf survived the receipt commitment", err)
	}
}

func TestStoppedHistoryRecoversExactCertificateAfterCommitteeChange(t *testing.T) {
	app, backend, keys, producers, root := publicProtocolSDKFixture(t)
	historyCommitGovernance(t, app, backend, keys)
	decision := copyState(app.state)
	historySealAll(t, backend.store)
	commitFinancialSDK(t, app, nil)
	commitFinancialSDK(t, app, nil)
	if app.state.Protocol.Committee.Epoch != 1 {
		t.Fatal("committee did not activate at H+2")
	}
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	receiver := publicFixtureAddress(publicFixtureKey("offline-rotated-committee-receiver"))
	payment := publicFixturePayment(backend.current, payer, receiver, 1, "7")
	_, raw, identifier := publicFixtureBlock(t, backend.current, producers[0], publicFixtureKey("offline-rotated-worker"), []Envelope{payment})
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, raw))
	state := copyState(app.state)
	if err := app.Close(); err != nil {
		t.Fatal(err)
	}
	oldSet, err := committeeValidatorSet(decision.Protocol.Committee)
	if err != nil {
		t.Fatal(err)
	}
	newSet, err := committeeValidatorSet(state.Protocol.Committee)
	if err != nil {
		t.Fatal(err)
	}
	signers := make([]cmted.PrivKey, 0, len(app.genesis.Validators))
	for _, key := range app.genesis.Validators {
		signers = append(signers, cmted.PrivKey(keys[key]))
	}
	signed := financialFixtureSDKChainWithSchedule(t, app.genesis, app.anchor, root, state, signers,
		func(height int64) (*types.ValidatorSet, *types.ValidatorSet) {
			switch {
			case height == decision.Height+1:
				return oldSet, newSet
			case height > decision.Height+1:
				return newSet, newSet
			default:
				return oldSet, oldSet
			}
		})
	header, err := cmtjson.Marshal(signed)
	if err != nil {
		t.Fatal(err)
	}
	bare := dagArchiveCertificate{Schema: "gg.consensus.proof.v1", Genesis: app.genesis, GenesisHash: app.anchor,
		State: state, SignedHeader: header}
	request := financialHistoryQuery{Schema: financialHistoryQuerySchema, Root: root, Genesis: app.genesis,
		GenesisHash: app.anchor, Action: "certificate"}
	check := func(value any) dagArchiveCertificate {
		t.Helper()
		cert := value.(dagArchiveCertificate)
		if cert.State.StateRoot != state.StateRoot || !bytes.Equal(cert.SignedHeader, bare.SignedHeader) ||
			len(cert.CommitteeTransitions) != 1 || !bytes.Equal(canonical(cert.CommitteeTransitions[0].State), canonical(decision)) {
			t.Fatal("history changed the pinned state or omitted the sealed decision")
		}
		if _, err := verifyInput(cert.packet()); err != nil {
			t.Fatal("detached SDK verification", err)
		}
		return cert
	}
	answer, err := runFinancialHistoryQuery(canonical(request))
	if err != nil {
		t.Fatal("discover rotated head", err)
	}
	check(answer["result"])
	request.Certificate = &bare
	answer, err = runFinancialHistoryQuery(canonical(request))
	if err != nil {
		t.Fatal("complete exact stored certificate", err)
	}
	complete := check(answer["result"])
	archived := request
	archived.Root = ""
	archiveHead := financialStoreHead{State: state, Recovery: &financialStoreRecovery{Complete: true, Certificate: &complete}}
	fromArchive, err := financialHistoryCertificate(context.Background(), archived, archiveHead, func() (*financialStore, error) {
		t.Fatal("retained witnesses must not need the old SDK or journal files")
		return nil, nil
	})
	if err != nil {
		t.Fatal("detached witness recovery from retained prefix", err)
	}
	check(fromArchive)
	request.Action, request.Selector = "receipt", json.RawMessage(canonical(financialReceiptSelector{Block: identifier, Index: 0}))
	if _, err := runFinancialHistoryQuery(canonical(request)); err == nil {
		t.Fatal("data query accepted a certificate without its transition witness")
	}
	request.Certificate = &complete
	answer, err = runFinancialHistoryQuery(canonical(request))
	if err != nil {
		t.Fatal("stopped-store receipt", err)
	}
	receipt := answer["result"].(financialCertifiedReceipt)
	if checkFinancialCertifiedReceipt(receipt, state, app.genesis) != nil || receipt.Receipt.Leaf.Outcome != "APPLIED" ||
		receipt.Receipt.Leaf.TransactionID != financialIntentID(canonical(payment)) {
		t.Fatal("receipt differs from the signed payment")
	}
	corrupt := bare
	corrupt.State.StateRoot = hashHex([]byte("other application state"))
	request.Certificate, request.Action, request.Selector = &corrupt, "certificate", nil
	if _, err := runFinancialHistoryQuery(canonical(request)); err == nil {
		t.Fatal("transition witnesses authenticated a different state")
	}
	request.Certificate, request.Action, request.Selector = &complete, "inclusion", json.RawMessage(canonical(financialRecentSelector{Start: 1, Limit: 1}))
	answer, err = runFinancialHistoryQuery(canonical(request))
	if err != nil {
		t.Fatal("stopped-store inclusion after committee change", err)
	}
	live, _ := financialInclusionLiveFixture(t, root, complete)
	pagePin := financialLiveInclusionRequest{CertificateHash: hex.EncodeToString(signed.Commit.BlockID.Hash), StateRoot: state.StateRoot,
		Selector: financialHistoryInclusionSelector{financialRecentSelector: financialRecentSelector{Start: 1, Limit: 1}}}
	reply, err := live.Query(context.Background(), &abci.RequestQuery{Path: "/gg/financial-dag/inclusion", Height: state.Height, Data: canonical(pagePin)})
	if err != nil || reply.Code != 0 || reply.Height != state.Height || !bytes.Equal(reply.Value, canonical(answer["result"])) {
		t.Fatal("borrowed ledger omitted the exact committee-authenticated inclusion page", err, reply.Log)
	}
}
