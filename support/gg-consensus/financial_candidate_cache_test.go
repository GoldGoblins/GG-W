//go:build !js

package main

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"reflect"
	"sort"
	"strconv"
	"strings"
	"testing"
	"time"

	abci "github.com/cometbft/cometbft/abci/types"
)

func preparePublicCandidate(t *testing.T, count int) (*Ledger, *financialNativeApplication, []byte, time.Time, map[string]ed25519.PrivateKey, string) {
	t.Helper()
	app, backend, keys, producers, root := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	payments := make([]Envelope, count)
	for index := range payments {
		payments[index] = publicFixturePayment(backend.current, payer, publicFixtureAddress(publicFixtureKey("cache-recipient:"+strconv.Itoa(index))), uint64(index), "7")
	}
	_, block, _ := publicFixtureBlock(t, backend.current, producers[0], publicFixtureKey("cache-independent-worker"), payments)
	raw := publicFixtureBatch(t, backend.current, nil, block)
	when := time.Unix(0, backend.store.timeNs+1000000)
	prepared, err := app.PrepareProposal(context.Background(), &abci.RequestPrepareProposal{Height: 1, Time: when, MaxTxBytes: 48 << 20, Txs: [][]byte{raw}})
	if err != nil || len(prepared.Txs) != 1 || !bytes.Equal(prepared.Txs[0], raw) {
		t.Fatal("exact single valid package changed or rejected", err)
	}
	if backend.candidate.entry == nil {
		t.Fatalf("ordinary %d-payment candidate unexpectedly bypassed bounded cache; wire=%d", count, len(raw))
	}
	if backend.candidate.entry.estimated > financialTransitionRetainedLimit {
		t.Fatal("retained candidate exceeded actual-walk budget")
	}
	return app, backend, prepared.Txs[0], when, keys, root
}

func TestFinancialCandidate5000ActualPaymentsReusePendingReceiptsAndColdReplay(t *testing.T) {
	app, backend, raw, when, keys, root := preparePublicCandidate(t, 5000)
	entry := backend.candidate.entry
	full := entry.execution
	if full.provisional || len(full.pending) != 1 || full.applied != 5000 || app.state.Height != 0 {
		t.Fatal("cached native candidate published or lost actual execution")
	}
	var identifier string
	for id, record := range full.pending {
		identifier = id
		if len(record.Receipts) != 5000 || record.Summary.Applied != 5000 {
			t.Fatal("full candidate lost originals or receipts")
		}
	}
	processed, err := app.ProcessProposal(context.Background(), &abci.RequestProcessProposal{Height: 1, Time: when, Txs: [][]byte{raw}})
	if err != nil || processed.Status != abci.ResponseProcessProposal_ACCEPT || backend.candidate.entry != entry || app.state.Height != 0 {
		t.Fatal("Process did not reuse private candidate without publishing it", err)
	}
	finalized, err := app.FinalizeBlock(context.Background(), &abci.RequestFinalizeBlock{Height: 1, Time: when, Txs: [][]byte{raw}})
	if err != nil || len(finalized.AppHash) != 32 || backend.staged != full || backend.candidate.entry != nil || app.state.Height != 0 {
		t.Fatal("Finalize failed to TAKE the full candidate", err)
	}
	if _, err := app.Commit(context.Background(), &abci.RequestCommit{}); err != nil {
		t.Fatal(err)
	}
	if app.state.FinancialDAG.Applied != 5000 || len(backend.current.pending) != 0 || backend.candidate.entry != nil {
		t.Fatal("commit lost payments or kept transient cache/originals")
	}
	before := canonical(app.state)
	if err := app.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := newDagEnabledLedger(app.genesis, app.anchor, root, false)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	cold := reopened.financial.(*financialNativeApplication)
	if cold.candidate.entry != nil || !bytes.Equal(before, canonical(reopened.state)) {
		t.Fatal("cache serialized or cold cryptographic replay changed state")
	}
	receipt, err := cold.Receipt(context.Background(), reopened.state, financialReceiptSelector{Block: identifier, Index: 4999})
	if err != nil || receipt.Receipt.Leaf.Outcome != "APPLIED" || checkFinancialCertifiedReceipt(receipt, reopened.state, reopened.genesis) != nil {
		t.Fatal("pending selected receipt was lost by cache reuse", err)
	}
	packet := publicFixturePacket(t, reopened, keys)
	packet.FinancialReceipt = &receipt
	index := 4999
	packet.ExpectedFinancialReceipt = &financialReceiptExpectation{Block: identifier, Index: &index, TransactionID: receipt.Receipt.Leaf.TransactionID}
	if result, err := verifyInput(packet); err != nil || result["financial_receipt_verified"] != true {
		t.Fatal("actual cold receipt and SDK certificate did not verify", err)
	}
	t.Logf("cache admitted real5000: wire=%d conservative-retained=%d limit=%d", len(raw), entry.estimated, financialTransitionRetainedLimit)
}

func TestFinancialCandidateIdentityUsesFullRootClockHeightGenesisSourceAndExactBytes(t *testing.T) {
	_, backend, raw, _, _, _ := preparePublicCandidate(t, 1)
	entry := *backend.candidate.entry
	for _, field := range []string{"genesis", "source", "state-root", "height", "time", "wire"} {
		backend.candidate.entry = &entry
		key := entry.key
		switch field {
		case "genesis":
			key.genesis = strings.Repeat("e", 64)
		case "source":
			key.source = strings.Repeat("e", 64)
		case "state-root":
			key.before = strings.Repeat("e", 64)
		case "height":
			key.height++
		case "time":
			key.when++
		case "wire":
			key.wire = strings.Repeat("e", 64)
		}
		if backend.candidate.matches(key, raw) || backend.candidate.entry != nil {
			t.Fatal("different candidate identity reused", field)
		}
	}
	backend.candidate.entry = &entry
	changed := append([]byte(nil), raw...)
	changed[len(changed)-1] ^= 1
	// Even a deliberately forced equal digest cannot authorize other bytes.
	if backend.candidate.matches(entry.key, changed) {
		t.Fatal("digest-only candidate match")
	}
	backend.candidate.entry = &entry
	if got := backend.candidate.take(entry.key, raw); got != entry.execution || backend.candidate.entry != nil {
		t.Fatal("TAKE leaked or cloned full pending execution")
	}
}

func TestFinancialCandidateProposalByteAliasDoesNotChangePrivateOriginal(t *testing.T) {
	_, backend, raw, _, _, _ := preparePublicCandidate(t, 1)
	owned := append([]byte(nil), backend.candidate.entry.raw...)
	raw[len(raw)-1] ^= 1
	if !bytes.Equal(backend.candidate.entry.raw, owned) || backend.candidate.matches(backend.candidate.entry.key, raw) {
		t.Fatal("proposal caller mutated a cached original or hit its key")
	}
}

func TestFinancialCandidateNeverReusesProvisionalMempoolEvaluation(t *testing.T) {
	app, backend, raw, when, _, _ := preparePublicCandidate(t, 1)
	backend.candidate.clear()
	checked, err := app.CheckTx(context.Background(), &abci.RequestCheckTx{Tx: raw})
	if err != nil || checked.Code != 0 || backend.candidate.entry != nil {
		t.Fatal("CheckTx cached a provisional outcome", err)
	}
	provisional, err := financialTransition(context.Background(), backend.current, raw, 0)
	key, ok := financialCandidateIdentity(backend.current, app.state, raw, when.UnixNano())
	if err != nil || !ok || !provisional.provisional || backend.candidate.retain(context.Background(), key, raw, provisional) {
		t.Fatal("provisional transition admitted to definitive cache", err)
	}
	if _, ok := financialCandidateIdentity(backend.current, app.state, raw, 0); ok {
		t.Fatal("zero consensus clock entered definitive identity")
	}
	processed, err := app.ProcessProposal(context.Background(), &abci.RequestProcessProposal{Height: 1, Time: when, Txs: [][]byte{raw}})
	if err != nil || processed.Status != abci.ResponseProcessProposal_ACCEPT || backend.candidate.entry == nil || backend.candidate.entry.execution.provisional {
		t.Fatal("independent definitive Process evaluation failed", err)
	}
}

func TestFinancialCandidateCancellationAndFailedFinalizeClearPrivateState(t *testing.T) {
	for _, phase := range []string{"prepare", "process", "finalize", "height", "close"} {
		t.Run(phase, func(t *testing.T) {
			app, backend, raw, when, _, _ := preparePublicCandidate(t, 1)
			ctx, cancel := context.WithCancel(context.Background())
			cancel()
			switch phase {
			case "prepare":
				if _, err := app.PrepareProposal(ctx, &abci.RequestPrepareProposal{Height: 1, Time: when, MaxTxBytes: 48 << 20, Txs: [][]byte{raw}}); err == nil {
					t.Fatal("cancelled prepare accepted")
				}
			case "process":
				response, err := app.ProcessProposal(ctx, &abci.RequestProcessProposal{Height: 1, Time: when, Txs: [][]byte{raw}})
				if err == nil && response.Status == abci.ResponseProcessProposal_ACCEPT {
					t.Fatal("cancelled Process accepted cached candidate")
				}
			case "finalize":
				if _, err := app.FinalizeBlock(ctx, &abci.RequestFinalizeBlock{Height: 1, Time: when, Txs: [][]byte{raw}}); err == nil {
					t.Fatal("cancelled finalize accepted")
				}
			case "height":
				if _, err := app.FinalizeBlock(context.Background(), &abci.RequestFinalizeBlock{Height: 2, Time: when, Txs: [][]byte{raw}}); err == nil {
					t.Fatal("wrong-height finalize accepted")
				}
			case "close":
				if err := app.Close(); err != nil {
					t.Fatal(err)
				}
			}
			if backend.candidate.entry != nil || backend.staged != nil || app.staged != nil || app.state.Height != 0 {
				t.Fatal("cancel/failure/close retained a candidate or published state")
			}
		})
	}
}

func TestFinancialCandidateHitStillChecksStoreAndExactDurableOriginals(t *testing.T) {
	for _, phase := range []string{"health", "process-stage", "finalize-stage"} {
		t.Run(phase, func(t *testing.T) {
			app, backend, raw, when, _, _ := preparePublicCandidate(t, 1)
			if phase == "health" {
				backend.store.failed = true
			} else if err := backend.store.db.Delete([]byte("c/"+hashHex(raw)), nil); err != nil {
				t.Fatal(err)
			}
			if phase == "finalize-stage" {
				if _, err := app.FinalizeBlock(context.Background(), &abci.RequestFinalizeBlock{Height: 1, Time: when, Txs: [][]byte{raw}}); err == nil {
					t.Fatal("cache bypassed missing durable original")
				}
			} else if _, err := app.ProcessProposal(context.Background(), &abci.RequestProcessProposal{Height: 1, Time: when, Txs: [][]byte{raw}}); err == nil {
				t.Fatal("cache bypassed store health or exact staged original")
			}
			if backend.candidate.entry != nil || backend.staged != nil || app.state.Height != 0 {
				t.Fatal("failed store published cached money")
			}
		})
	}
}

func TestFinancialCandidateChangedGenesisIsRevalidatedBeforeCacheHit(t *testing.T) {
	app, backend, raw, when, _, _ := preparePublicCandidate(t, 1)
	app.genesis.Protocol.MaxWorkHeights++
	response, err := app.ProcessProposal(context.Background(), &abci.RequestProcessProposal{Height: 1, Time: when, Txs: [][]byte{raw}})
	if err == nil && response.Status == abci.ResponseProcessProposal_ACCEPT || backend.candidate.entry != nil || app.state.Height != 0 {
		t.Fatal("mutated pinned genesis escaped entry validation")
	}
}

func TestFinancialCandidateResourceAndOperationsBypassChangeCostOnly(t *testing.T) {
	app, backend, raw, when, keys, _ := preparePublicCandidate(t, 1)
	entry := backend.candidate.entry
	backend.candidate.clear()
	if backend.candidate.retain(context.Background(), entry.key, make([]byte, financialTransitionWireLimit+1), entry.execution) {
		t.Fatal("oversize wire entered private cache")
	}
	var id string
	var record financialDagRecord
	for key, value := range entry.execution.pending {
		id, record = key, value
	}
	original := record.Raw
	record.Raw = make([]byte, financialTransitionRetainedLimit+1)
	entry.execution.pending[id] = record
	if backend.candidate.retain(context.Background(), entry.key, raw, entry.execution) {
		t.Fatal("large retained backing buffer bypassed actual memory walk")
	}
	record.Raw = original
	entry.execution.pending[id] = record
	if _, ok := financialCandidateIdentity(backend.current, app.state, []byte(`{"before":"cut"}`), when.UnixNano()); ok {
		t.Fatal("CUT entered ordinary-block cache")
	}
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	operation := protocolOperation{Schema: "gg.financial.protocol-operation.v1", Cancel: &protocolCancelBody{
		Genesis: app.anchor, Nonce: 0, Replaces: strings.Repeat("e", 64), Schema: "gg.financial.nonce-cancel.v1", Sender: publicFixtureAddress(payer)}}
	operation = publicFixtureAuthorize(t, backend.current, operation, payer, 0)
	opRaw := publicFixtureBatch(t, backend.current, []protocolOperation{operation})
	prepared, err := app.PrepareProposal(context.Background(), &abci.RequestPrepareProposal{Height: 1, Time: when, MaxTxBytes: 48 << 20, Txs: [][]byte{opRaw}})
	if err != nil || len(prepared.Txs) != 1 || backend.candidate.entry != nil {
		t.Fatal("ordinary operation changed validity or entered block cache", err)
	}
}

func TestFinancialRetainedWalkCountsSharedStringAllocationsOnce(t *testing.T) {
	value := strings.Repeat("c", 256)
	clone := strings.Clone(value)
	walk := financialRetainedWalk{ctx: context.Background(), strings: map[financialRetainedString]struct{}{}}
	for index, text := range []string{value, value, clone, clone} {
		if !walk.dynamic(reflect.ValueOf(text)) {
			t.Fatal("could not account for string")
		}
		allocations := uint64(index/2 + 1)
		if expected := allocations * (2*uint64(len(value)) + 64); walk.bytes != expected {
			t.Fatalf("step %d counted %d bytes, expected %d", index, walk.bytes, expected)
		}
	}
}

func TestFinancialCandidateReusesThreeFullProducerBlocksAndColdReplay(t *testing.T) {
	const producersCount, paymentsPerBlock = 3, 5000
	model, keys, producers := publicProtocolFixture(t)
	genesis := model.genesis
	accounts := *genesis.FinancialAccounts
	accounts.Allocations = nil
	const supply = 1_000_000_000_000
	for i := 0; i < producersCount; i++ {
		sender := publicFixtureKey("cache-funded-sender:" + strconv.Itoa(i))
		address := publicFixtureAddress(sender)
		keys[address] = sender
		funds := uint64(supply / producersCount)
		if i == 0 {
			funds += supply % producersCount
		}
		accounts.Allocations = append(accounts.Allocations, financialAccountAllocation{
			Address: address, Balance: strconv.FormatUint(funds, 10),
		})
	}
	sort.Slice(accounts.Allocations, func(i, j int) bool {
		return accounts.Allocations[i].Address < accounts.Allocations[j].Address
	})
	genesis.FinancialAccounts = &accounts

	root := t.TempDir()
	app, err := newDagEnabledLedger(genesis, hashHex(canonical(genesis)), root, true)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = app.Close() })
	backend := app.financial.(*financialNativeApplication)
	base := backend.current

	packages := make([][]byte, producersCount)
	ids := make([]string, producersCount)
	for i := range packages {
		sender := keys[accounts.Allocations[i].Address]
		payments := make([]Envelope, paymentsPerBlock)
		for j := range payments {
			label := "cache-full-recipient:" + strconv.Itoa(i) + ":" + strconv.Itoa(j)
			recipient := publicFixtureAddress(publicFixtureKey(label))
			payments[j] = publicFixturePayment(base, sender, recipient, uint64(j), "7")
		}
		_, block, id := publicFixtureBlock(t, base, producers[i],
			publicFixtureKey("cache-full-worker:"+strconv.Itoa(i)), payments)
		packages[i], ids[i] = publicFixtureBatch(t, base, nil, block), id
	}
	when := time.Unix(0, backend.store.timeNs+1000000)
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()

	proposal, err := app.PrepareProposal(ctx, &abci.RequestPrepareProposal{
		Height: 1, Time: when, MaxTxBytes: 48 << 20, Txs: packages,
	})
	if err != nil || len(proposal.Txs) != 1 {
		t.Fatal("prepare did not merge the valid producer packages", err)
	}
	work := backend.lastPrepare.Load()
	t.Logf("15000 signed protocol payments; prepare %d ns, durable stage %d ns", work.ExecutionNS, work.DurableStageNS)
	entry := backend.candidate.entry
	if entry == nil || len(entry.execution.pending) != producersCount || entry.execution.applied != producersCount*paymentsPerBlock ||
		entry.estimated > financialTransitionRetainedLimit || app.state.Height != 0 {
		t.Fatal("three-block transition was not retained within the memory budget")
	}
	response, err := app.ProcessProposal(ctx, &abci.RequestProcessProposal{Height: 1, Time: when, Txs: proposal.Txs})
	if err != nil || response.Status != abci.ResponseProcessProposal_ACCEPT ||
		backend.candidate.entry != entry || app.state.Height != 0 {
		t.Fatal("process did not reuse the exact private transition", err)
	}
	if _, err := app.FinalizeBlock(ctx, &abci.RequestFinalizeBlock{Height: 1, Time: when, Txs: proposal.Txs}); err != nil ||
		backend.staged != entry.execution || backend.candidate.entry != nil || app.state.Height != 0 {
		t.Fatal("finalize did not take the exact transition", err)
	}
	if _, err := app.Commit(ctx, &abci.RequestCommit{}); err != nil {
		t.Fatal(err)
	}
	if app.state.FinancialDAG.Applied != producersCount*paymentsPerBlock || app.state.FinancialDAG.Rejected != 0 {
		t.Fatal("the merged blocks did not apply every payment")
	}
	expected := canonical(app.state)
	if err := app.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := newDagEnabledLedger(app.genesis, app.anchor, root, false)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	if !bytes.Equal(expected, canonical(reopened.state)) {
		t.Fatal("replay changed the committed state")
	}
	cold := reopened.financial.(*financialNativeApplication)
	packet := publicFixturePacket(t, reopened, keys)
	index := paymentsPerBlock - 1
	for _, id := range ids {
		receipt, err := cold.Receipt(ctx, reopened.state, financialReceiptSelector{Block: id, Index: index})
		if err != nil || receipt.Receipt.Leaf.Outcome != "APPLIED" {
			t.Fatal("cold receipt was not applied", err)
		}
		packet.FinancialReceipt = &receipt
		packet.ExpectedFinancialReceipt = &financialReceiptExpectation{
			Block: id, Index: &index, TransactionID: receipt.Receipt.Leaf.TransactionID,
		}
		if result, err := verifyInput(packet); err != nil || result["financial_receipt_verified"] != true {
			t.Fatal("cold receipt failed certified verification", err)
		}
	}
	t.Logf("retained three-block candidate: %d bytes", entry.estimated)
}

func TestFinancialProcessProposalCachesOnlyExactPaymentAuthenticationOnTransitionMiss(t *testing.T) {
	const paymentCount = 20000
	ctx := context.Background()
	app, backend, keys, producers, root := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	activate := func(operation protocolOperation) {
		commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{operation}))
		for uint64(app.state.Height) < operation.Upgrade.Body.ActivationHeight {
			commitFinancialSDK(t, app, nil)
		}
	}
	activate(publicWalletUpgrade(t, backend.current, keys, payer))
	activate(publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 3))
	base := backend.current
	if cursor := base.money.Protocol.state.RuleUpgrades; cursor == nil || cursor.Version != 9 || cursor.ProducerWorkReceipt != "" {
		t.Fatal("fixture did not activate the v9 rule")
	}
	account, exists, err := base.money.Tree.get(ctx, publicFixtureAddress(payer))
	if err != nil || !exists {
		t.Fatal("fixture payer", err)
	}
	recipient := publicFixtureKey("process cache recipient")
	registration := publicCurrentRuleWallet(t, base, recipient)
	payments := make([]Envelope, paymentCount)
	for i := range payments {
		payments[i] = publicFixturePayment(base, payer, publicFixtureAddress(recipient), account.Nonce+uint64(i), "1")
	}
	_, original, core := publicFixtureBlock(t, base, producers[0], publicFixtureKey("process cache worker"), payments)
	// The valid operation intentionally prevents retaining the full transition.
	raw := publicFixtureBatch(t, base, []protocolOperation{registration}, original)
	height, when := app.state.Height+1, time.Unix(0, backend.store.timeNs+1000000)
	proposal := &abci.RequestProcessProposal{Height: height, Time: when, Txs: [][]byte{raw}}
	if backend.paymentAuthentication.lookup(core).anchor != "" {
		t.Fatal("fixture unexpectedly started with payment authentication")
	}
	response, err := app.ProcessProposal(ctx, proposal)
	if err != nil || response.Status != abci.ResponseProcessProposal_ACCEPT || backend.candidate.entry != nil || app.state.Height != height-1 {
		t.Fatal("Process changed acceptance, retention policy, or committed state", err)
	}
	work := backend.lastProcess.Load()
	authentication := backend.paymentAuthentication.lookup(core)
	_, decoded, err := prepareFinancialDecodedPayments(payments)
	if err != nil || authentication.anchor != app.anchor || authentication.inputs != decoded.orderedWireDigest() {
		t.Fatal("successful staged Process did not retain its exact detached authentication", err)
	}
	request := &abci.RequestFinalizeBlock{Height: height, Time: when, Txs: proposal.Txs}
	finalize := func() (*abci.ResponseFinalizeBlock, time.Duration) {
		started := time.Now()
		result, err := app.FinalizeBlock(ctx, request)
		elapsed := time.Since(started)
		if err != nil || !bytes.Equal(backend.stagedRaw, raw) || backend.staged.applied != paymentCount || backend.staged.rejected != 0 {
			t.Fatal("Finalize lost the exact original or payment result", err)
		}
		return result, elapsed
	}
	// Compare the same native transition with and without detached reuse.
	backend.paymentAuthentication.mu.Lock()
	delete(backend.paymentAuthentication.values, core)
	backend.paymentAuthentication.mu.Unlock()
	without, cold := finalize()
	if err := backend.paymentAuthentication.remember(ctx, []financialPaymentAuthenticationEntry{{core, authentication}}); err != nil {
		t.Fatal(err)
	}
	with, warm := finalize()
	if !bytes.Equal(without.AppHash, with.AppHash) || !bytes.Equal(canonical(without.TxResults), canonical(with.TxResults)) {
		t.Fatal("detached authentication changed the accepted result")
	}
	if _, err = app.Commit(ctx, &abci.RequestCommit{}); err != nil || app.state.FinancialDAG.Applied != paymentCount {
		t.Fatal("Commit did not select every exact payment", err)
	}
	committed := canonical(app.state)
	if err = app.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := newDagEnabledLedger(app.genesis, app.anchor, root, false)
	if err != nil {
		t.Fatal("cold replay refused the original", err)
	}
	defer reopened.Close()
	coldBackend := reopened.financial.(*financialNativeApplication)
	if coldBackend.paymentAuthentication.lookup(core).anchor != "" || !bytes.Equal(committed, canonical(reopened.state)) {
		t.Fatal("detached authentication persisted or replay changed state")
	}
	index := paymentCount - 1
	receipt, err := coldBackend.Receipt(ctx, reopened.state, financialReceiptSelector{Block: core, Index: index})
	if err != nil || receipt.Receipt.Leaf.Outcome != "APPLIED" {
		t.Fatal("cold selected receipt missing", err)
	}
	packet := publicFixturePacket(t, reopened, keys)
	packet.FinancialReceipt = &receipt
	packet.ExpectedFinancialReceipt = &financialReceiptExpectation{Block: core, Index: &index, TransactionID: receipt.Receipt.Leaf.TransactionID}
	if result, err := verifyInput(packet); err != nil || result["financial_receipt_verified"] != true {
		t.Fatal("cold receipt failed SDK verification", err)
	}
	t.Logf("v9 %d payments, %d wire bytes: Process %s stage %s, Finalize without/with auth %s/%s",
		paymentCount, len(raw), time.Duration(work.ExecutionNS), time.Duration(work.DurableStageNS), cold, warm)
}

func TestFinancialProcessProposalDoesNotCachePaymentAuthenticationOnStageFailure(t *testing.T) {
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	payment := publicFixturePayment(backend.current, payer, publicFixtureAddress(publicFixtureKey("failed process recipient")), 0, "1")
	_, original, core := publicFixtureBlock(t, backend.current, producers[0], publicFixtureKey("failed process worker"), []Envelope{payment})
	raw := publicFixtureBatch(t, backend.current, nil, original)
	// Simulate losing the durable original behind the store's candidate index.
	backend.store.candidates["c/"+hashHex(raw)] = len(raw)
	response, err := app.ProcessProposal(context.Background(), &abci.RequestProcessProposal{
		Height: 1, Time: time.Unix(0, backend.store.timeNs+1000000), Txs: [][]byte{raw},
	})
	if err != errFinancialStore || response != nil || backend.paymentAuthentication.lookup(core).anchor != "" ||
		backend.candidate.entry != nil || app.state.Height != 0 {
		t.Fatal("failed durable stage exposed detached authentication or transition", err)
	}
}
