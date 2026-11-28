//go:build !js

package main

import (
	"bytes"
	"context"
	"errors"
	"strconv"
	"strings"
	"testing"
	"time"

	abci "github.com/cometbft/cometbft/abci/types"
)

func TestFinancialPaymentAuthenticationFromCheckTxKeepsProposalChecks(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	base := backend.current
	sender := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	recipient := publicFixtureAddress(publicFixtureKey("checked payment recipient"))
	payment := publicFixturePayment(base, sender, recipient, 0, "7")
	worker := publicFixtureKey("checked payment worker")
	block, wire, core := publicFixtureBlock(t, base, producers[0], worker, []Envelope{payment})
	raw := publicFixtureBatch(t, base, nil, wire)
	before := canonical(app.state)
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if _, err := app.CheckTx(cancelled, &abci.RequestCheckTx{Tx: raw}); !errors.Is(err, context.Canceled) ||
		backend.paymentAuthentication.lookup(core).anchor != "" {
		t.Fatal("cancelled admission published payment authentication", err)
	}
	block.Work.Signature = strings.Repeat("0", 128)
	if financialProtocolBlockID(block) != core {
		t.Fatal("fixture changed the warmed core")
	}
	badWorkWire := canonical(block)
	failedBatch := publicFixtureBatch(t, base, nil, wire, badWorkWire)
	failed, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: failedBatch})
	if err != nil || failed.Code == 0 || backend.paymentAuthentication.lookup(core).anchor != "" {
		t.Fatal("failed batch published a partially checked block", err)
	}
	checked, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: raw})
	_, decoded, decodeErr := prepareFinancialDecodedPayments([]Envelope{payment})
	reused := backend.paymentAuthentication.lookup(core)
	if err != nil || checked.Code != 0 || decodeErr != nil || reused.anchor != base.anchor ||
		reused.inputs != decoded.orderedWireDigest() || backend.candidate.entry != nil {
		t.Fatal("CheckTx did not retain only exact payment authentication", err, decodeErr)
	}
	when := time.Unix(0, base.timeNs+1000000)
	prepare := func(txs ...[]byte) *abci.ResponsePrepareProposal {
		t.Helper()
		result, err := app.PrepareProposal(ctx, &abci.RequestPrepareProposal{Time: when, Height: 1,
			MaxTxBytes: 32 << 20, Txs: txs})
		if err != nil {
			t.Fatal(err)
		}
		return result
	}
	badWork := publicFixtureBatch(t, base, nil, badWorkWire)
	if len(prepare(badWork).Txs) != 0 {
		t.Fatal("warmed payment authentication authorized changed mining work")
	}
	payment.Body.Amount = "8"
	_, badWire, badCore := publicFixtureBlock(t, base, producers[1], worker, []Envelope{payment})
	badPayment := publicFixtureBatch(t, base, nil, badWire)
	invalid, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: badPayment})
	if err != nil || invalid.Code == 0 || backend.paymentAuthentication.lookup(badCore).anchor != "" {
		t.Fatal("invalid payment acquired authentication", err)
	}
	prepared := prepare(badWork, raw, badPayment)
	if len(prepared.Txs) != 1 || !bytes.Equal(prepared.Txs[0], raw) || !bytes.Equal(canonical(app.state), before) {
		t.Fatal("warm proposal included an invalid block or changed uncommitted state")
	}
	expected, err := selectFinancialProposal(ctx, base, [][]byte{badWork, raw, badPayment}, when.UnixNano(), 32<<20)
	if err != nil || !bytes.Equal(expected, prepared.Txs[0]) {
		t.Fatal("warm proposal differed from strict cold selection", err)
	}
	backend.candidate.clear()
	wrongPredecessor, err := decodeFinancialDagBatch(raw)
	if err != nil {
		t.Fatal(err)
	}
	wrongPredecessor.Previous = strings.Repeat("0", 64)
	for _, invalid := range [][]byte{badWork, badPayment, canonical(wrongPredecessor)} {
		response, err := app.ProcessProposal(ctx, &abci.RequestProcessProposal{
			Height: 1, Time: when, Txs: [][]byte{invalid},
		})
		if err != nil || response.Status != abci.ResponseProcessProposal_REJECT || backend.candidate.entry != nil {
			t.Fatal("validator accepted invalid work, payment, or predecessor after local authentication", err)
		}
	}
	commitFinancialSDK(t, app, prepared.Txs[0])
	rechecked, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: raw, Type: abci.CheckTxType_Recheck})
	if err != nil || rechecked.Code == 0 || app.state.FinancialDAG.Applied != 1 {
		t.Fatal("warmed authentication bypassed current duplicate admission", err)
	}
}

func TestFinancialPaymentAuthenticationCacheRetainsABoundedWindow(t *testing.T) {
	ctx := context.Background()
	var cache financialPaymentAuthenticationCache
	for i := 0; i <= DagMaxBatchBlocks; i++ {
		if err := cache.remember(ctx, []financialPaymentAuthenticationEntry{{core: strconv.Itoa(i),
			value: financialProposalAuthentication{anchor: "test"}}}); err != nil {
			t.Fatal(err)
		}
	}
	if len(cache.values) != DagMaxBatchBlocks || cache.lookup("0").anchor != "" ||
		cache.lookup(strconv.Itoa(DagMaxBatchBlocks)).anchor != "test" {
		t.Fatal("authentication cache retained more than its fixed window")
	}
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if err := cache.remember(cancelled, []financialPaymentAuthenticationEntry{{core: "late",
		value: financialProposalAuthentication{anchor: "test"}}}); !errors.Is(err, context.Canceled) ||
		cache.lookup("late").anchor != "" || cache.lookup("1").anchor != "test" {
		t.Fatal("cancelled publication changed existing payment authentication", err)
	}
}

func TestFinancialProcessAndFinalize5000PaymentsMatchColdExecution(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	cold, _, _, _, _ := publicProtocolSDKFixture(t)
	if !bytes.Equal(canonical(app.state), canonical(cold.state)) {
		t.Fatal("fixtures do not start from the same certified state")
	}
	base := backend.current
	sender := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	recipient := publicFixtureAddress(publicFixtureKey("process payment receiver"))
	worker := publicFixtureKey("process payment worker")
	const count = 5000
	payments := make([]Envelope, count)
	for i := range payments {
		payments[i] = publicFixturePayment(base, sender, recipient, uint64(i), "7")
	}
	_, wire, core := publicFixtureBlock(t, base, producers[0], worker, payments)
	raw := publicFixtureBatch(t, base, nil, wire)
	checked, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: raw})
	if err != nil || checked.Code != 0 || backend.paymentAuthentication.lookup(core).anchor != app.anchor {
		t.Fatal("mempool did not authenticate the submitted originals", err)
	}
	when := time.Unix(0, base.timeNs+1000000)
	request := &abci.RequestProcessProposal{Height: 1, Time: when, Txs: [][]byte{raw}}
	for _, node := range []*Ledger{cold, app} {
		response, err := node.ProcessProposal(ctx, request)
		if err != nil || response.Status != abci.ResponseProcessProposal_ACCEPT || node.state.Height != 0 {
			t.Fatal("proposal validation failed or published uncommitted state", err)
		}
	}
	coldBackend := cold.financial.(*financialNativeApplication)
	t.Logf("5000 signed payments, ProcessProposal execution ns with populated payment cache %d, cold %d",
		backend.lastProcess.Load().ExecutionNS, coldBackend.lastProcess.Load().ExecutionNS)
	// Compare full finalization on both nodes after the exact proposal
	// transitions were evicted. Only the first node has mempool authentication.
	backend.candidate.clear()
	coldBackend.candidate.clear()
	commitFinancialSDK(t, app, raw)
	commitFinancialSDK(t, cold, raw)
	if !bytes.Equal(canonical(app.state), canonical(cold.state)) ||
		app.state.FinancialDAG.Applied != count || app.state.FinancialDAG.Rejected != 0 {
		t.Fatal("the locally authenticated inputs changed the certified result")
	}
}

func TestFinancialDecodedPaymentsRetainSignaturesWireContextAndOwnedValues(t *testing.T) {
	model, keys, _ := publicProtocolFixture(t)
	payer := keys[model.genesis.FinancialAccounts.Allocations[0].Address]
	recipient := publicFixtureAddress(publicFixtureKey("decoded owned recipient"))
	values := []Envelope{publicFixturePayment(model, payer, recipient, 0, "7")}
	inputs, decoded, err := prepareFinancialDecodedPayments(values)
	if err != nil {
		t.Fatal(err)
	}
	original := append([]byte(nil), inputs[0]...)
	*values[0].Body.MaxFee = "0"
	values[0].Signature = strings.Repeat("0", 128)
	values[0].Body.Nonce = 999
	first, err := financialEnvelopesWithDecoded(context.Background(), inputs, model.genesis, model.anchor, decoded)
	if err != nil || len(first) != 1 || *first[0].Body.MaxFee != "100000" || !bytes.Equal(original, inputs[0]) {
		t.Fatal("decoded binding aliases source values or lost exact signature/context", err)
	}
	*first[0].Body.MaxFee = "1"
	if _, err = financialEnvelopesWithDecoded(context.Background(), inputs, model.genesis, model.anchor, decoded); err != nil {
		t.Fatal("returned MaxFee aliases private binding", err)
	}
	for _, raw := range [][]byte{append([]byte(" "), original...), append(append([]byte(nil), original...), '\n'), []byte(`{"body":null}`)} {
		if _, err = financialEnvelopesWithDecoded(context.Background(), [][]byte{raw}, model.genesis, model.anchor, decoded); err == nil {
			t.Fatal("changed/noncanonical raw bytes reused a decoded binding")
		}
	}
	if _, err = financialEnvelopesWithDecoded(context.Background(), nil, model.genesis, model.anchor, decoded); err == nil {
		t.Fatal("decoded count mismatch accepted")
	}
	if _, err = financialEnvelopesWithDecoded(context.Background(), inputs, model.genesis, strings.Repeat("e", 64), decoded); err == nil {
		t.Fatal("decoded binding bypassed current genesis anchor")
	}
	wrong := publicFixturePayment(model, payer, recipient, 0, "7")
	wrong.Signature = strings.Repeat("0", 128)
	bad, badDecoded, err := prepareFinancialDecodedPayments([]Envelope{wrong})
	if err != nil {
		t.Fatal(err)
	}
	if _, err = financialEnvelopesWithDecoded(context.Background(), bad, model.genesis, model.anchor, badDecoded); err == nil {
		t.Fatal("decoded representation was mistaken for a signature result")
	}
	cancelled, cancel := context.WithCancel(context.Background())
	cancel()
	if _, err = financialEnvelopesWithDecoded(cancelled, inputs, model.genesis, model.anchor, decoded); !errors.Is(err, context.Canceled) {
		t.Fatal("decoded verification bypassed cancellation", err)
	}
}

func TestFinancialDecodedAndRawPaymentExecutionHaveExactOutcomesAndNodes(t *testing.T) {
	model, keys, _ := publicProtocolFixture(t)
	payer := keys[model.genesis.FinancialAccounts.Allocations[0].Address]
	values := make([]Envelope, 513)
	for index := range values {
		recipient := publicFixtureAddress(publicFixtureKey("decoded differential recipient " + string(rune(index+1024))))
		values[index] = publicFixturePayment(model, payer, recipient, uint64(index), "7")
	}
	// Authentic nonce conflicts remain receipts, not failed cryptographic input.
	values[257] = publicFixturePayment(model, payer, values[257].Body.Recipient, 0, "7")
	inputs, decoded, err := prepareFinancialDecodedPayments(values)
	if err != nil {
		t.Fatal(err)
	}
	binding := financialTestContext(model.anchor)
	rawResult, err := executeFinancialMoney(context.Background(), model.genesis, model.anchor, model.money, binding, inputs)
	if err != nil {
		t.Fatal(err)
	}
	decodedResult, err := executeFinancialMoneyWithDecoded(context.Background(), model.genesis, model.anchor, model.money, binding, inputs, decoded)
	if err != nil || !bytes.Equal(canonical(rawResult.Summary), canonical(decodedResult.Summary)) ||
		!bytes.Equal(canonical(rawResult.Receipts), canonical(decodedResult.Receipts)) ||
		!bytes.Equal(canonical(rawResult.Money.Protocol.state), canonical(decodedResult.Money.Protocol.state)) {
		t.Fatal("decoded path changed fees/order/nonce/conflicts/receipts/protocol state", err)
	}
	compareWorkspaceTrees(t, *rawResult.Money.Tree, *decodedResult.Money.Tree)
	if decodedResult.Summary.Rejected == 0 || decodedResult.Summary.Applied == 0 {
		t.Fatal("differential fixture missed applied and authentic conflicting transactions")
	}
	values[256].Signature = strings.Repeat("0", 128)
	bad, badDecoded, err := prepareFinancialDecodedPayments(values)
	if err != nil {
		t.Fatal(err)
	}
	before := model.money.AccountRoot
	if _, err = executeFinancialMoneyWithDecoded(context.Background(), model.genesis, model.anchor, model.money, binding, bad, badDecoded); err == nil || model.money.AccountRoot != before {
		t.Fatal("one bad signature did not reject whole input without changing base")
	}
}
