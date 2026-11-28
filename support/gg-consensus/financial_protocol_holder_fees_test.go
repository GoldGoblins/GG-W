package main

import (
	"bytes"
	"context"
	"strconv"
	"testing"
)

func TestHolderFeeReserveUsesNativeSignedPayments(t *testing.T) {
	base, keys, _ := publicProtocolFixture(t)
	payer := keys[base.genesis.FinancialAccounts.Allocations[0].Address]
	transactions := make([][]byte, 5000)
	var wantFees uint64
	for i := range transactions {
		recipient := publicFixtureAddress(publicFixtureKey("fee-share-recipient:" + strconv.Itoa(i)))
		transactions[i] = canonical(publicFixturePayment(base, payer, recipient, uint64(i), "7"))
		cost, err := economicMinimumFee(base.genesis.Protocol.Economics, uint64(len(transactions[i])))
		if err != nil {
			t.Fatal(err)
		}
		wantFees += cost
	}
	contextKey := hashHex(transactions[0])
	binding := financialExecutionContext{BlockHash: contextKey, Checkpoint: base.checkpoint + 1, Epoch: base.epoch,
		Genesis: base.anchor, OrderIndex: 1, Schema: "gg.financial.execution-context.v1", SourceHash: base.source.hash()}
	ctx := context.Background()
	previous := canonical(base.money.Protocol.commitment())
	if bytes.Contains(previous, []byte("holder_fees")) {
		t.Fatal("legacy commitment acquired new fields")
	}
	legacy, err := executeFinancialProtocolMoney(ctx, base.genesis, base.anchor, base.money, binding, transactions)
	if err != nil {
		t.Fatal("legacy execution", err)
	}
	candidate := base.money
	candidate.Protocol = candidate.Protocol.clone()
	if err := candidate.Protocol.openHolderFeePositions(base.anchor); err != nil {
		t.Fatal(err)
	}
	result, err := executeFinancialProtocolMoney(ctx, base.genesis, base.anchor, candidate, binding, transactions)
	if err != nil {
		t.Fatal("fee-sharing execution", err)
	}
	share := result.Money.Protocol.state.HolderFees
	if share == nil || share.Index == "0" || share.Reserve != wantFees/10 || share.FeeCarry != uint8(wantFees%10) {
		t.Fatal("incorrect wallet reserve", share)
	}
	expectedMiner := strconv.FormatUint(wantFees-wantFees/10, 10)
	if result.Money.Protocol.state.FeePot != expectedMiner || legacy.Money.Protocol.state.FeePot != strconv.FormatUint(wantFees, 10) {
		t.Fatal("incorrect miner fees")
	}
	if result.Summary.Applied != 5000 || result.Summary.Rejected != 0 || result.Summary != legacy.Summary ||
		result.Money.Tree.root.link != legacy.Money.Tree.root.link {
		t.Fatal("payment execution or receipt roots changed")
	}
	if candidate.Protocol.state.HolderFees.Index != "0" || !bytes.Equal(previous, canonical(base.money.Protocol.commitment())) {
		t.Fatal("candidate execution edited its starting state")
	}
	if !protocolMoneyConservesSupply(result.Money.Protocol.commitment(), base.genesis, result.Money.Tree.root.link.Total) {
		t.Fatal("nonconserving settlement")
	}
	broken := result.Money.Protocol.commitment()
	fake := *broken.HolderFees
	fake.Reserve++
	broken.HolderFees = &fake
	if protocolMoneyConservesSupply(broken, base.genesis, result.Money.Tree.root.link.Total) {
		t.Fatal("incorrect holder liability passed monetary validation")
	}
}
