//go:build !js

package main

import (
	"bytes"
	"context"
	"encoding/base64"
	abci "github.com/cometbft/cometbft/abci/types"
	"sort"
	"strings"
	"testing"
	"time"
)

func orderedFinancialPackage(t *testing.T, base *financialDagExecution, wires ...[]byte) []byte {
	t.Helper()
	sort.Slice(wires, func(i, j int) bool {
		a, ea := decodeFinancialDagBlock(context.Background(), wires[i], base.source, base.anchor, base.epoch, 0)
		b, eb := decodeFinancialDagBlock(context.Background(), wires[j], base.source, base.anchor, base.epoch, 0)
		if ea != nil || eb != nil {
			t.Fatal(ea, eb)
		}
		return a.Block.Body.Rank < b.Block.Body.Rank || a.Block.Body.Rank == b.Block.Body.Rank && a.Hash < b.Hash
	})
	return financialDagBatchWire(t, base, wires...)
}

func TestFinancialSDKPreparedPaymentBudgetFallsBackToSameExecution(t *testing.T) {
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	base := backend.current
	sender := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	recipient := publicFixtureAddress(publicFixtureKey("prepare budget recipient"))
	payment := publicFixturePayment(base, sender, recipient, 0, "1")
	_, wire, core := publicFixtureBlock(t, base, producers[0], publicFixtureKey("prepare budget worker"), []Envelope{payment})
	raw := publicFixtureBatch(t, base, nil, wire)
	batch, err := decodeFinancialDagBatch(raw)
	if err != nil {
		t.Fatal(err)
	}
	charge := len(wire) + 256
	var expected string
	for _, budget := range []int{charge, charge - 1} {
		remaining := budget
		var records []financialProposalBlock
		next, err := base.applyDecodedBatch(context.Background(), batch, len(raw), base.timeNs+1000000,
			financialBatchAdmission{records: &records, preparation: &remaining})
		if err != nil || len(records) != 1 || next.applied != 1 {
			t.Fatal("optional preparation changed admission", err)
		}
		prepared := records[0].payments
		if budget == charge && (prepared.core != core || len(prepared.inputs) != 1 || remaining != 0) ||
			budget < charge && (prepared.decoded != nil || remaining != budget) {
			t.Fatal("unexpected preparation budget use")
		}
		commitment, err := next.commitmentHash()
		if err != nil || expected != "" && expected != commitment {
			t.Fatal("budget changed the resulting commitment", err)
		}
		expected = commitment
	}
}

func TestFinancialSDKCombinesFourIndependent5000PaymentCreatorsAndColdReplays(t *testing.T) {
	app, backend, accounts, producers, root := financialSDKFixture(t)
	txs := make([][]byte, 4)
	originals := map[string][]byte{}
	for creator := 0; creator < 4; creator++ {
		inputs := make([][]byte, 5000)
		for index := range inputs {
			inputs[index] = testTx(app.genesis, app.anchor, accounts, creator, (creator+1)%4, "1", uint64(index))
		}
		wire, id := financialDagSignedBlock(t, backend.current, producers, creator, inputs, nil)
		originals[id] = wire
		txs[creator] = financialDagBatchWire(t, backend.current, wire)
	}
	before := canonical(app.state)
	height := app.state.Height + 1
	when := time.Unix(0, backend.store.timeNs+1000000)
	prepared, err := app.PrepareProposal(context.Background(), &abci.RequestPrepareProposal{Height: height, Time: when, MaxTxBytes: 64 * 1024 * 1024, Txs: txs})
	if err != nil || len(prepared.Txs) != 1 {
		t.Fatal("independent packages were not combined", err)
	}
	var selected financialDagBatch
	if decodeStrict(prepared.Txs[0], &selected) != nil || len(selected.Blocks) != 4 {
		t.Fatal("lost independent creator")
	}
	for _, encoded := range selected.Blocks {
		wire, err := base64.StdEncoding.Strict().DecodeString(encoded)
		id := hashHex(append([]byte(financialDomain+"DAG-BLOCK\x00"), wire...))
		if err != nil || !bytes.Equal(originals[id], wire) {
			t.Fatal("changed creator original")
		}
	}
	checked, err := app.ProcessProposal(context.Background(), &abci.RequestProcessProposal{Height: height, Time: when, Txs: prepared.Txs})
	if err != nil || checked.Status != abci.ResponseProcessProposal_ACCEPT || !bytes.Equal(before, canonical(app.state)) {
		t.Fatal("verification bypass or premature state", err)
	}
	client := &ledgerQueryClient{app: app}
	query := &abci.RequestQuery{Path: "/gg/protocol/local-proposal-work"}
	app.mu.Lock()
	observed, err := client.Query(context.Background(), query)
	app.mu.Unlock()
	if err != nil || observed.Code != 0 {
		t.Fatal("proposal observation blocked by the working ledger", err)
	}
	var work struct {
		Schema  string                `json:"schema"`
		Prepare financialProposalWork `json:"prepare"`
		Process financialProposalWork `json:"process"`
	}
	if err := decodeStrict(observed.Value, &work); err != nil || work.Schema != "gg.financial.local-proposal-work.v2" {
		t.Fatal("proposal observation shape", err)
	}
	for _, phase := range []financialProposalWork{work.Prepare, work.Process} {
		if phase.Height != height || phase.ProposalBytes != len(prepared.Txs[0]) || phase.ExecutionNS <= 0 ||
			phase.TotalNS < phase.ExecutionNS+phase.DurableStageNS {
			t.Fatal("proposal observation disagrees with actual work", phase)
		}
	}
	if work.Prepare.Outcome != "PREPARED" || work.Prepare.InputCount != 4 || work.Process.Outcome != "ACCEPT" || work.Process.InputCount != 1 {
		t.Fatal("proposal outcomes or inputs were mixed", work)
	}
	if work.Prepare.Admission == nil || *work.Prepare.Admission != (financialProposalAdmission{Checked: 4}) || work.Process.Admission != nil {
		t.Fatal("selection admission counts came from the wrong phase", work)
	}
	t.Logf("local proposal %d bytes, prepare %d ns, stage %d ns, process %d ns", work.Prepare.ProposalBytes,
		work.Prepare.ExecutionNS, work.Prepare.DurableStageNS, work.Process.ExecutionNS)
	query.Prove = true
	if response, err := client.Query(context.Background(), query); err != nil || response.Code == 0 {
		t.Fatal("local telemetry must not be returned as a proof", err)
	}
	commitFinancialSDK(t, app, prepared.Txs[0])
	value := app.state.FinancialDAG
	if value.Blocks != 4 || value.Applied != 20000 || value.Rejected != 0 || value.Checkpoint != 1 {
		t.Fatal("not four real blocks in one SDK selection", value)
	}
	for _, account := range app.state.Accounts {
		if account.Nonce != 5000 || account.Balance != "250000000000" {
			t.Fatal("wrong monetary result", account)
		}
	}
	for block := range originals {
		proof, err := backend.Receipt(context.Background(), app.state, financialReceiptSelector{Block: block, Index: 4999})
		if err != nil || checkFinancialCertifiedReceipt(proof, app.state, app.genesis) != nil {
			t.Fatal("combined receipt failed", err)
		}
	}
	emptyHeight := app.state.Height + 1
	emptyTime := time.Unix(0, backend.store.timeNs+1000000)
	empty, err := app.PrepareProposal(context.Background(), &abci.RequestPrepareProposal{Height: emptyHeight, Time: emptyTime})
	if err != nil || len(empty.Txs) != 0 {
		t.Fatal("empty proposal changed", err)
	}
	checked, err = app.ProcessProposal(context.Background(), &abci.RequestProcessProposal{Height: emptyHeight, Time: emptyTime})
	if err != nil || checked.Status != abci.ResponseProcessProposal_ACCEPT {
		t.Fatal("empty proposal was not accepted", err)
	}
	query.Prove = false
	query.Data = []byte("v3")
	app.mu.Lock()
	observed, err = client.Query(context.Background(), query)
	app.mu.Unlock()
	var timing struct {
		Schema       string                  `json:"schema"`
		Prepare      financialProposalTiming `json:"prepare"`
		Process      financialProposalTiming `json:"process"`
		EmptyPrepare financialProposalTiming `json:"empty_prepare"`
		EmptyProcess financialProposalTiming `json:"empty_process"`
	}
	if err != nil || observed.Code != 0 || decodeStrict(observed.Value, &timing) != nil || timing.Schema != "gg.financial.local-proposal-work.v3" {
		t.Fatal("timed proposal observation shape", err)
	}
	if timing.Prepare.Height != height || timing.Process.Height != height || timing.EmptyPrepare.Outcome != "EMPTY" || timing.EmptyProcess.Outcome != "ACCEPT" {
		t.Fatal("empty callbacks displaced paid observations", timing)
	}
	for _, phase := range []financialProposalTiming{timing.EmptyPrepare, timing.EmptyProcess} {
		if phase.Height != emptyHeight || phase.InputCount != 0 || phase.ProposalBytes != 0 || phase.StartedUnixNS <= 0 ||
			phase.LockWaitNS < 0 || phase.TotalNS < phase.LockWaitNS+phase.ExecutionNS+phase.DurableStageNS {
			t.Fatal("empty callback timing disagrees with actual work", phase)
		}
	}
	saved := canonical(app.state)
	_ = app.Close()
	reopened, err := newDagEnabledLedger(app.genesis, app.anchor, root, false)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	if !bytes.Equal(saved, canonical(reopened.state)) {
		t.Fatal("combined original history did not replay")
	}
}

func TestFinancialSDKPrepareReportsMiningEpochChangeAfterMempoolAcceptance(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	base := backend.current
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	worker := publicFixtureKey("proposal epoch boundary worker")
	recipient := publicFixtureAddress(publicFixtureKey("proposal epoch boundary recipient"))
	payment := publicFixturePayment(base, payer, recipient, 0, "7")
	_, oldBlock, _ := publicFixtureBlock(t, base, producers[0], worker, []Envelope{payment})
	old := publicFixtureBatch(t, base, nil, oldBlock)
	admitted, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: old})
	if err != nil || admitted.Code != 0 {
		t.Fatal("valid work in the committed epoch did not enter the mempool", err)
	}
	epochEnd := app.genesis.GenesisTime + int64(base.money.Protocol.state.Economics.NextEpoch+1)*int64(app.genesis.Protocol.Economics.EpochSeconds)
	when := time.Unix(epochEnd, 0)
	request := &abci.RequestPrepareProposal{Height: 1, Time: when, MaxTxBytes: 4 << 20, Txs: [][]byte{old}}
	prepared, err := app.PrepareProposal(ctx, request)
	if err != nil || len(prepared.Txs) != 0 || backend.lastPrepare.Load().Outcome != "EMPTY" ||
		*backend.lastPrepare.Load().Admission != (financialProposalAdmission{Checked: 1, EpochMismatch: 1}) {
		t.Fatal("prepare did not identify the epoch change", err, backend.lastPrepare.Load())
	}
	advanced, err := advanceFinancialExecution(ctx, base, app.state, when.UnixNano())
	if err != nil {
		t.Fatal(err)
	}
	_, freshBlock, _ := publicFixtureBlock(t, advanced, producers[1], worker, []Envelope{payment})
	fresh := publicFixtureBatch(t, advanced, nil, freshBlock)
	request.Txs = [][]byte{old, old, []byte("{}"), fresh}
	prepared, err = app.PrepareProposal(ctx, request)
	if err != nil || len(prepared.Txs) != 1 || !bytes.Equal(prepared.Txs[0], fresh) ||
		*backend.lastPrepare.Load().Admission != (financialProposalAdmission{Checked: 3, EpochMismatch: 1, OtherRejected: 1}) {
		t.Fatal("mixed admission did not preserve the exact fresh block and distinguish rejected inputs", err, backend.lastPrepare.Load())
	}
	if _, err = app.FinalizeBlock(ctx, &abci.RequestFinalizeBlock{Height: 1, Time: when, Txs: prepared.Txs}); err != nil {
		t.Fatal(err)
	}
	if _, err = app.Commit(ctx, &abci.RequestCommit{}); err != nil || app.state.FinancialDAG.Applied != 1 {
		t.Fatal("fresh work did not commit the single original payment", err)
	}
}

func TestFinancialSDKSelectionDeduplicatesAndResolvesCreatorEquivocationWithoutArrivalOrder(t *testing.T) {
	app, backend, accounts, producers, _ := financialSDKFixture(t)
	base := backend.current
	ctx := context.Background()
	first, firstID := financialDagSignedBlock(t, base, producers, 0, [][]byte{testTx(app.genesis, app.anchor, accounts, 0, 1, "1", 0)}, nil)
	second, secondID := financialDagSignedBlock(t, base, producers, 0, [][]byte{testTx(app.genesis, app.anchor, accounts, 0, 1, "2", 0)}, nil)
	winner, loser := first, second
	if secondID < firstID {
		winner, loser = second, first
	}
	losing, err := base.applyBatch(ctx, financialDagBatchWire(t, base, loser), base.timeNs+1000000)
	if err != nil {
		t.Fatal(err)
	}
	child, _ := financialDagSignedBlock(t, losing, producers, 0, [][]byte{testTx(app.genesis, app.anchor, accounts, 0, 1, "1", 1)}, nil)
	other, _ := financialDagSignedBlock(t, base, producers, 1, [][]byte{testTx(app.genesis, app.anchor, accounts, 1, 2, "3", 0)}, nil)
	a, b, c := financialDagBatchWire(t, base, winner), orderedFinancialPackage(t, base, loser, child), financialDagBatchWire(t, base, other)
	var chosen []byte
	for _, inputs := range [][][]byte{{a, b, c, a}, {c, b, a}, {b, a, c}} {
		raw, candidate, err := selectFinancialProposalCandidate(ctx, base, inputs, base.timeNs+2000000, 64*1024*1024, nil, nil)
		if err != nil || len(raw) == 0 || candidate == nil {
			t.Fatal(err)
		}
		if chosen != nil && !bytes.Equal(raw, chosen) {
			t.Fatal("arrival order chose a different creator signature")
		}
		chosen = raw
		next, err := base.applyBatch(ctx, raw, base.timeNs+2000000)
		if err != nil || next.blocks != 2 || next.authors[0].Sequence != 1 || next.authors[1].Sequence != 1 || next.applied != 2 {
			t.Fatal("equivocation or missing descendant entered selection", err)
		}
		actual, e1 := candidate.commitment()
		replayed, e2 := next.commitment()
		if e1 != nil || e2 != nil || !bytes.Equal(canonical(actual), canonical(replayed)) {
			t.Fatal("prepared candidate differs from independent replay", e1, e2)
		}
	}
	if backend.current.blocks != 0 {
		t.Fatal("selection published state")
	}
}

func TestFinancialSDKSelectionNeverSalvagesAnUnauthenticatedPaymentPackage(t *testing.T) {
	app, backend, accounts, producers, _ := financialSDKFixture(t)
	base := backend.current
	valid, _ := financialDagSignedBlock(t, base, producers, 0, [][]byte{testTx(app.genesis, app.anchor, accounts, 0, 1, "1", 0)}, nil)
	badInput := testTx(app.genesis, app.anchor, accounts, 1, 2, "1", 0)
	var envelope Envelope
	if decodeStrict(badInput, &envelope) != nil {
		t.Fatal("fixture")
	}
	envelope.Signature = strings.Repeat("0", 128)
	invalid, _ := financialDagSignedBlock(t, base, producers, 1, [][]byte{canonical(envelope)}, nil)
	other, _ := financialDagSignedBlock(t, base, producers, 2, [][]byte{testTx(app.genesis, app.anchor, accounts, 2, 3, "1", 0)}, nil)
	raw, err := selectFinancialProposal(context.Background(), base, [][]byte{orderedFinancialPackage(t, base, valid, invalid), financialDagBatchWire(t, base, other)}, base.timeNs+1000000, 64*1024*1024)
	if err != nil {
		t.Fatal(err)
	}
	next, err := base.applyBatch(context.Background(), raw, base.timeNs+1000000)
	if err != nil || next.blocks != 1 || next.applied != 1 || next.authors[0].Sequence != 0 || next.authors[1].Sequence != 0 || next.authors[2].Sequence != 1 {
		t.Fatal("unauthenticated package leaked a block", err)
	}
}

func TestFinancialSDKSelectionHonorsWireAndInputScanBoundsAndCancellation(t *testing.T) {
	app, backend, accounts, producers, _ := financialSDKFixture(t)
	base := backend.current
	large := make([][]byte, 50)
	for index := range large {
		large[index] = testTx(app.genesis, app.anchor, accounts, 0, 1, "1", uint64(index))
	}
	first, _ := financialDagSignedBlock(t, base, producers, 0, large, nil)
	small, _ := financialDagSignedBlock(t, base, producers, 1, [][]byte{testTx(app.genesis, app.anchor, accounts, 1, 2, "1", 0)}, nil)
	a, b := financialDagBatchWire(t, base, first), financialDagBatchWire(t, base, small)
	raw, err := selectFinancialProposal(context.Background(), base, [][]byte{a, b}, base.timeNs+1000000, int64(len(b)+8))
	if err != nil || !bytes.Equal(raw, b) {
		t.Fatal("byte budget lost the fitting creator", err)
	}
	raw, err = selectFinancialProposal(context.Background(), base, [][]byte{b}, base.timeNs+1000000, int64(len(b)+7))
	if err != nil || len(raw) != 0 {
		t.Fatal("exceeded request byte budget", err)
	}
	flooded := make([][]byte, DagMaxBatchBlocks+1)
	for index := range flooded {
		flooded[index] = []byte("x")
	}
	flooded[DagMaxBatchBlocks] = b
	raw, err = selectFinancialProposal(context.Background(), base, flooded, base.timeNs+1000000, 64*1024*1024)
	if err != nil || len(raw) != 0 {
		t.Fatal("unbounded input scan", err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if _, err = selectFinancialProposal(ctx, base, [][]byte{b}, base.timeNs+1000000, 64*1024*1024); err != context.Canceled {
		t.Fatal("cancellation lost", err)
	}
}

func TestFinancialSDKAutomaticallyCutsARealFullCreatorWindowAndReplaysOriginals(t *testing.T) {
	app, backend, accounts, producers, root := financialSDKFixture(t)
	ctx := context.Background()
	target := DagMaxRecords - DagMaxBatchBlocks + 1
	firstID := ""
	for backend.current.activeBlocks < target {
		base := backend.current
		draft := base.clone()
		draft.previous, _ = base.commitmentHash()
		draft.checkpoint = base.checkpoint + 1
		draft.timeNs = base.timeNs + 1000000
		wires := make([][]byte, 0, DagMaxBatchBlocks)
		for len(wires) < DagMaxBatchBlocks && draft.activeBlocks < target {
			var inputs [][]byte
			if draft.blocks == 0 {
				inputs = [][]byte{testTx(app.genesis, app.anchor, accounts, 0, 1, "1", 0)}
			}
			wire, id := financialDagSignedBlock(t, draft, producers, 0, inputs, nil)
			if firstID == "" {
				firstID = id
			}
			record, err := decodeFinancialDagBlock(ctx, wire, draft.source, draft.anchor, draft.epoch, draft.timeNs)
			if err != nil {
				t.Fatal(err)
			}
			if err = draft.admit(ctx, record, nil); err != nil {
				t.Fatal(err)
			}
			wires = append(wires, wire)
		}
		commitFinancialSDK(t, app, financialDagBatchWire(t, base, wires...))
	}
	if backend.current.activeBlocks != target || app.state.FinancialDAG.Applied != 1 {
		t.Fatal("real signed window not filled")
	}
	before := canonical(app.state)
	when := time.Unix(0, backend.store.timeNs+1000000)
	proposal, err := app.PrepareProposal(ctx, &abci.RequestPrepareProposal{Time: when, MaxTxBytes: 64 * 1024 * 1024})
	if err != nil || len(proposal.Txs) != 1 || isDagBatch(proposal.Txs[0]) {
		t.Fatal("full window did not schedule a cut", err)
	}
	processed, err := app.ProcessProposal(ctx, &abci.RequestProcessProposal{Time: when, Txs: proposal.Txs})
	if err != nil || processed.Status != abci.ResponseProcessProposal_ACCEPT || !bytes.Equal(before, canonical(app.state)) {
		t.Fatal("uncertified cut changed state", err)
	}
	commitFinancialSDK(t, app, proposal.Txs[0])
	value := app.state.FinancialDAG
	if value.Epoch != 2 || value.ActiveBlocks != 0 || value.Blocks != uint64(target) || value.Authors[0].Sequence != uint64(target) || value.Applied != 1 {
		t.Fatal("cut lost original creator, money or counts", value)
	}
	proof, err := backend.Receipt(ctx, app.state, financialReceiptSelector{Block: firstID, Index: 0})
	if err != nil || checkFinancialCertifiedReceipt(proof, app.state, app.genesis) != nil {
		t.Fatal("old monetary receipt lost at automatic cut", err)
	}
	saved := canonical(app.state)
	_ = app.Close()
	reopened, err := newDagEnabledLedger(app.genesis, app.anchor, root, false)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	if !bytes.Equal(saved, canonical(reopened.state)) {
		t.Fatal("automatic cut original history did not replay")
	}
}

func TestPublicFinancialMergedPackagesRecomputeCompetingNonces(t *testing.T) {
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	base := backend.current
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	packages := make([][]byte, 2)
	for i := range packages {
		receiver := publicFixtureAddress(publicFixtureKey([]string{"merged-receiver-a", "merged-receiver-b"}[i]))
		payment := publicFixturePayment(base, payer, receiver, 0, "1")
		_, raw, _ := publicFixtureBlock(t, base, producers[i], publicFixtureKey("merged-selection-worker"), []Envelope{payment})
		packages[i] = publicFixtureBatch(t, base, nil, raw)
		isolated, err := base.applyBatch(context.Background(), packages[i], base.timeNs+1000000)
		if err != nil || isolated == nil || isolated.applied != 1 {
			t.Fatal("each independent fixture package must apply successfully", err)
		}

	}
	ctx := context.Background()
	when := base.timeNs + 1000000
	wire, combined, err := selectFinancialProposalCandidate(ctx, base, packages, when, 32<<20, nil, nil)
	if err != nil || combined == nil || combined.blocks != 2 || combined.applied != 1 || combined.rejected != 1 {
		t.Fatal("merged selection must re-execute conflicting payments in one order", err)
	}
	fresh, err := base.applyBatch(ctx, wire, when)
	if err != nil {
		t.Fatal(err)
	}
	mergedRoot, err := combined.commitmentHash()
	if err != nil {
		t.Fatal(err)
	}
	freshRoot, err := fresh.commitmentHash()
	if err != nil || mergedRoot != freshRoot {
		t.Fatal("proposal candidate differs from independent verification", err)
	}
	rejectedNonce := 0
	for id, actual := range combined.pending {
		for _, receipt := range actual.Receipts {
			if receipt.Outcome == "REJECTED_NONCE" {
				rejectedNonce++
			}
		}

		expected := fresh.pending[id]
		if !bytes.Equal(canonical(actual.Receipts), canonical(expected.Receipts)) {
			t.Fatal("candidate kept an outcome from the independent package", id)
		}
	}
	if rejectedNonce != 1 {
		t.Fatal("expected one rejected nonce after merging")
	}
}

func TestFinancialSDKSelectionRebasesOnlyTheUnsignedPackage(t *testing.T) {
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	base := backend.current
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	recipient := publicFixtureAddress(publicFixtureKey("rebase-recipient"))
	payment := publicFixturePayment(base, payer, recipient, 0, "1")
	_, signed, _ := publicFixtureBlock(t, base, producers[0], publicFixtureKey("rebase-worker"), []Envelope{payment})
	current := publicFixtureBatch(t, base, nil, signed)
	stale, err := decodeFinancialDagBatch(current)
	if err != nil {
		t.Fatal(err)
	}
	stale.Previous, stale.Sequence = strings.Repeat("0", 64), 999
	submitted := canonical(stale)
	when := time.Unix(0, base.timeNs+1000000)
	ctx := context.Background()
	ingress, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: submitted})
	if err != nil || ingress.Code != 0 {
		t.Fatal("unsigned predecessor prevented ordinary admission", ingress, err)
	}
	noncanonical := bytes.Replace(submitted, []byte(`,"genesis_hash"`), []byte(`, "genesis_hash"`), 1)
	ingress, err = app.CheckTx(ctx, &abci.RequestCheckTx{Tx: noncanonical})
	if err != nil || ingress.Code == 0 || bytes.Equal(noncanonical, submitted) {
		t.Fatal("noncanonical scheduling bytes admitted", ingress, err)
	}
	staleProposal, err := app.ProcessProposal(ctx, &abci.RequestProcessProposal{Time: when, Txs: [][]byte{submitted}})
	if err != nil || staleProposal.Status != abci.ResponseProcessProposal_REJECT {
		t.Fatal("consensus accepted a stale predecessor", staleProposal, err)
	}
	proposal, err := app.PrepareProposal(ctx, &abci.RequestPrepareProposal{
		Time: when, MaxTxBytes: int64(len(current) + 8), Txs: [][]byte{submitted},
	})
	if err != nil || len(proposal.Txs) != 1 || !bytes.Equal(proposal.Txs[0], current) {
		t.Fatal("rebased package changed signed bytes or exceeded its eligibility", err)
	}
}

func TestFinancialSDKSelectionReusesVerifiedFirstBlockV8(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	allocations := app.genesis.FinancialAccounts.Allocations
	upgrade := publicWalletUpgrade(t, backend.current, keys, keys[allocations[0].Address])
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{upgrade}))
	commitFinancialSDK(t, app, nil)
	commitFinancialSDK(t, app, nil)
	if !protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		t.Fatal("v8 rules did not activate")
	}
	wallet := publicFixtureKey("v8 funded peer")
	walletAddress := publicFixtureAddress(wallet)
	keys[walletAddress] = wallet
	registration := publicWalletRegistration(t, backend.current, wallet)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{registration}))
	fundedBase := backend.current
	payerAddress := allocations[0].Address
	payer, exists, err := fundedBase.money.Tree.get(ctx, payerAddress)
	if err != nil || !exists {
		t.Fatal("missing genesis payer", err)
	}
	funding := publicFixturePayment(fundedBase, keys[payerAddress], walletAddress, payer.Nonce, "10000")
	_, fundingBlock, _ := publicFixtureBlock(t, fundedBase, producers[2], publicFixtureKey("v8 funding worker"), []Envelope{funding})
	commitFinancialSDK(t, app, publicFixtureBatch(t, fundedBase, nil, fundingBlock))
	addresses := []string{payerAddress, walletAddress}
	base := backend.current
	when := base.timeNs + 1000000
	txs := make([][]byte, 2)
	for index := range txs {
		address := addresses[index]
		account, exists, err := base.money.Tree.get(ctx, address)
		if err != nil || !exists {
			t.Fatal("missing pre-registered payer", err)
		}
		payment := publicFixturePayment(base, keys[address], addresses[1-index], account.Nonce, "1")
		_, signed, _ := publicFixtureBlock(t, base, producers[index], publicFixtureKey("v8 proposal shared worker"), []Envelope{payment})
		txs[index] = publicFixtureBatch(t, base, nil, signed)
	}
	raw, candidate, err := selectFinancialProposalCandidate(ctx, base, txs, when, DagMaxBatchWire, nil, nil)
	if err != nil || candidate == nil || candidate.applied != base.applied+2 || candidate.blocks != base.blocks+2 {
		t.Fatal("two individually registered v8 payments did not execute", err)
	}
	replayed, err := base.applyBatch(ctx, raw, when)
	if err != nil {
		t.Fatal("independent v8 replay rejected the proposal", err)
	}
	actual, e1 := candidate.commitment()
	reference, e2 := replayed.commitment()
	if e1 != nil || e2 != nil || !bytes.Equal(canonical(actual), canonical(reference)) {
		t.Fatal("prepared v8 commitment differs from independent replay", e1, e2)
	}
	reversed, _, err := selectFinancialProposalCandidate(ctx, base, [][]byte{txs[1], txs[0]}, when, DagMaxBatchWire, nil, nil)
	if err != nil || !bytes.Equal(raw, reversed) {
		t.Fatal("arrival order changed the v8 proposal", err)
	}
}
