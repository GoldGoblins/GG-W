package main

import (
	"bytes"
	"context"
	"os"
	"strconv"
	"testing"

	abci "github.com/cometbft/cometbft/abci/types"
)

func TestHolderFeeRuleSignedActivationAndColdReplay(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, producers, root := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	legacy := publicWalletUpgrade(t, backend.current, keys, payer)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{legacy}))
	for !protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		commitFinancialSDK(t, app, nil)
	}
	first := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 3)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{first}))
	for app.state.Protocol.RuleUpgrades.Pending != nil {
		commitFinancialSDK(t, app, nil)
	}
	idle := publicFixtureKey("passive fee holder no further activity")
	idleRegistration := publicCurrentRuleWallet(t, backend.current, idle)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{idleRegistration}))
	initialPayer, _, err := backend.current.money.Tree.get(ctx, publicFixtureAddress(payer))
	if err != nil {
		t.Fatal(err)
	}
	funding := publicFixturePayment(backend.current, payer, publicFixtureAddress(idle), initialPayer.Nonce, "250000000000")
	_, fundingRaw, _ := publicFixtureBlock(t, backend.current, producers[0], publicFixtureKey("fee holder deposit worker"), []Envelope{funding})
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, fundingRaw))
	initialGenesis := canonical(app.genesis)
	build := func(voters []int, changeWallet bool) protocolOperation {
		cursor := app.state.Protocol.RuleUpgrades
		candidate := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, cursor.WalletRegistration.MaxRegistrationsPerBlock)
		rule := protocolHolderFeeRuleSchema
		candidate.Upgrade.Body.RuleSchema = &rule
		candidate.Upgrade.Body.WalletRegistration = cursor.WalletRegistration
		if changeWallet {
			candidate.Upgrade.Body.WalletRegistration.MaxRegistrationsPerBlock++
		}
		return publicRuleUpgradeVotes(t, backend.current, candidate, keys, payer, voters)
	}
	reject := func(op protocolOperation) {
		t.Helper()
		original := canonical(app.state)
		res, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: publicFixtureBatch(t, backend.current, []protocolOperation{op})})
		if err != nil || res.Code == 0 || !bytes.Equal(original, canonical(app.state)) {
			t.Fatal("forbidden fee-rule proposal passed or changed state", err, res)
		}
	}
	reject(build([]int{0, 1}, false))
	reject(build([]int{0, 1, 2}, true))
	proposal := build([]int{0, 1, 2}, false)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{proposal}))
	activate := proposal.Upgrade.Body.ActivationHeight
	for uint64(app.state.Height) < activate {
		if app.state.Protocol.HolderFees != nil || app.state.Protocol.RuleUpgrades.HolderFeesReceipt != "" {
			t.Fatal("wallet fee reserve enabled before the approved height")
		}
		commitFinancialSDK(t, app, nil)
	}
	cursor := app.state.Protocol.RuleUpgrades
	if uint64(app.state.Height) != activate || cursor.Version != 10 || cursor.Pending != nil ||
		cursor.HolderFeesReceipt != cursor.ActiveReceiptKey || app.state.Protocol.HolderFees == nil ||
		app.state.Protocol.HolderFees.Reserve != 0 || app.state.Protocol.HolderFees.Index != "0" {
		t.Fatal("wallet reserve was not born exactly at the signed activation height")
	}
	authorizedReceipt := cursor.HolderFeesReceipt
	checkPublicRuleReceipt(t, app, keys, proposal)
	reject(build([]int{0, 1, 2}, false))

	receiver := publicFixtureKey("holder-fee proof recipient")
	registration := publicCurrentRuleWallet(t, backend.current, receiver)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{registration}))
	from, _, err := backend.current.money.Tree.get(ctx, publicFixtureAddress(payer))
	if err != nil {
		t.Fatal(err)
	}
	payment := publicFixturePayment(backend.current, payer, publicFixtureAddress(receiver), from.Nonce, "19")
	exactFee, err := economicMinimumFee(app.genesis.Protocol.Economics, uint64(len(canonical(payment))))
	if err != nil {
		t.Fatal(err)
	}
	_, raw, id := publicFixtureBlock(t, backend.current, producers[0], publicFixtureKey("holder-fee proof worker"), []Envelope{payment})
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, raw))
	if app.state.Protocol.HolderFees.Reserve != exactFee/10 ||
		app.state.Protocol.HolderFees.FeeCarry != uint8(exactFee%10) ||
		app.state.FinancialDAG.Applied != 2 {
		t.Fatal("certified fee split does not match charged bytes")
	}
	receipt, err := backend.Receipt(ctx, app.state, financialReceiptSelector{Block: id, Index: 0})
	if err != nil || checkFinancialCertifiedReceipt(receipt, app.state, app.genesis) != nil {
		t.Fatal("underlying payment receipt did not verify", err)
	}
	walletAccrual := func(ledger *Ledger, key string) string {
		t.Helper()
		service := ledger.financial.(*financialNativeApplication)
		packet := publicFixturePacket(t, ledger, keys)
		selector := protocolRegistrySelector{Key: key, Namespace: holderFeeNamespace}
		cursorProof, e := service.Registry(ctx, ledger.state, selector)
		if e != nil {
			t.Fatal(e)
		}
		balanceProof, e := service.Account(ctx, ledger.state, key)
		if e != nil {
			t.Fatal(e)
		}
		packet.FinancialRegistry, packet.ExpectedFinancialRegistry = &cursorProof, &selector
		packet.FinancialAccount, packet.ExpectedFinancialAccount = &balanceProof, key
		if key == publicFixtureAddress(idle) {
			if file := os.Getenv("GG_HOLDER_ACCRUAL_PACKET"); file != "" {
				if e := os.WriteFile(file, canonical(packet), 0600); e != nil {
					t.Fatal(e)
				}
			}
		}
		checked, e := verifyInput(packet)
		amount, found := checked["financial_holder_fee_accrued_atomic"].(string)
		if e != nil || !found {
			t.Fatal("same-head wallet accrual not authenticated", e)
		}
		other := publicFixtureAddress(payer)
		if key != other {
			mismatch, e := service.Account(ctx, ledger.state, other)
			if e != nil {
				t.Fatal(e)
			}
			packet.FinancialAccount, packet.ExpectedFinancialAccount = &mismatch, other
			if _, e = verifyInput(packet); e == nil {
				t.Fatal("different wallet's valid balance was accepted")
			}
		}
		return amount
	}
	if passive := walletAccrual(app, publicFixtureAddress(idle)); passive == "0" {
		t.Fatal("inactive funded wallet has no accrued share")
	}
	if newlyFunded := walletAccrual(app, publicFixtureAddress(receiver)); newlyFunded != "0" {
		t.Fatal("new principal earned from before the deposit", newlyFunded)
	}
	// Build sufficient actual mining/transfer fees to exercise an increasing
	// balance after the claimant pays the ordinary authorization fee.
	funds, _, err := backend.current.money.Tree.get(ctx, publicFixtureAddress(payer))
	if err != nil {
		t.Fatal(err)
	}
	more := make([]Envelope, 256)
	for i := range more {
		more[i] = publicFixturePayment(backend.current, payer, publicFixtureAddress(receiver), funds.Nonce+uint64(i), "7")
	}
	_, moreRaw, _ := publicFixtureBlock(t, backend.current, producers[0], publicFixtureKey("claim fee load worker"), more)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, moreRaw))
	creditKey := publicFixtureAddress(idle)
	walletBefore, _, err := backend.current.money.Tree.get(ctx, creditKey)
	if err != nil {
		t.Fatal(err)
	}
	originalReserve := app.state.Protocol.HolderFees.Reserve
	originalFeeCarry := app.state.Protocol.HolderFees.FeeCarry
	claimAt := func(amount string) protocolOperation {
		body := protocolOperation{Schema: "gg.financial.protocol-operation.v1", HolderClaim: &protocolHolderFeeClaim{Amount: amount, Schema: protocolHolderFeeClaimSchema}}
		return publicFixtureAuthorize(t, backend.current, body, idle, walletBefore.Nonce)
	}
	reject(claimAt("1000000000"))
	claim := claimAt("2000")
	moved := *claim.HolderClaim
	moved.Amount = "1999"
	mismatched := claim
	mismatched.HolderClaim = &moved
	reject(mismatched)
	fee, err := economicMinimumFee(app.genesis.Protocol.Economics, uint64(len(canonical(claim))))
	if err != nil || fee >= 2000 {
		t.Fatal("fixture fee would consume credit", fee, err)
	}
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{claim}))
	walletAfter, exists, err := backend.current.money.Tree.get(ctx, creditKey)
	previousBalance, _ := economicAmount(walletBefore.Balance)
	if err != nil || !exists || walletAfter.Nonce != walletBefore.Nonce+1 ||
		walletAfter.Balance != strconv.FormatUint(previousBalance+2000-fee, 10) ||
		app.state.Protocol.HolderFees.Reserve != originalReserve+(uint64(originalFeeCarry)+fee)/10-2000 {
		t.Fatal("holder credit was not settled atomically", err)
	}
	reject(claim)
	checkCredit := func(ledger *Ledger) {
		t.Helper()
		service := ledger.financial.(*financialNativeApplication)
		selector := protocolRegistrySelector{Key: protocolOperationReceiptKey(creditKey, walletBefore.Nonce), Namespace: "operations"}
		proof, e := service.Registry(ctx, ledger.state, selector)
		if e != nil {
			t.Fatal(e)
		}
		account, e := service.Account(ctx, ledger.state, creditKey)
		if e != nil {
			t.Fatal(e)
		}
		packet := publicFixturePacket(t, ledger, keys)
		packet.FinancialRegistry, packet.ExpectedFinancialRegistry = &proof, &selector
		packet.FinancialAccount, packet.ExpectedFinancialAccount = &account, creditKey
		if file := os.Getenv("GG_HOLDER_CREDIT_PACKET"); file != "" {
			bundle := map[string]any{"packet": packet, "original": map[string]any{
				"schema": "gg.financial.protocol-authorization.v1", "genesis_hash": ledger.anchor,
				"intent": map[string]any{"holder_claim": claim.HolderClaim}, "fee": claim.Fee}}
			if e := os.WriteFile(file, canonical(bundle), 0600); e != nil {
				t.Fatal(e)
			}
		}
		selected, e := verifyInput(packet)
		assertPublicCanonicalJSON(t, ledger.state)
		assertPublicCanonicalJSON(t, selected)
		credit, ok := selected["financial_holder_fee_credit"].(*protocolOperationReceipt)
		if e != nil || !ok || credit.Credit != "2000" || credit.Kind != protocolHolderFeeCredited || credit.Nonce != walletBefore.Nonce ||
			credit.Fee != strconv.FormatUint(fee, 10) || credit.Sender != creditKey || credit.Authorization != protocolFeeAuthorizationID(claim.Fee) {
			t.Fatal("certified holder credit did not bind exact wallet authorization", e)
		}
		wrong := publicFixtureAddress(receiver)
		mismatch, e := service.Account(ctx, ledger.state, wrong)
		if e != nil {
			t.Fatal(e)
		}
		packet.FinancialAccount, packet.ExpectedFinancialAccount = &mismatch, wrong
		if _, e = verifyInput(packet); e == nil {
			t.Fatal("holder credit accepted with another wallet account proof")
		}
	}
	checkCredit(app)
	t.Log("claim credited 2000 atoms, paid", fee, "atoms")
	pinned := copyState(app.state)
	pinned.Protocol.RuleUpgrades.HolderFeesReceipt = ""
	if validateFinancialProtocolCommitment(pinned, app.genesis, app.anchor) == nil {
		t.Fatal("orphan share reserve accepted")
	}
	next := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 4)
	reject(next)
	next.Upgrade.Body.HolderFeesReceipt = &authorizedReceipt
	next = publicRuleUpgradeVotes(t, backend.current, next, keys, payer, []int{0, 1, 2})
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{next}))
	for app.state.Protocol.RuleUpgrades.Pending != nil {
		commitFinancialSDK(t, app, nil)
	}
	if app.state.Protocol.RuleUpgrades.HolderFeesReceipt != authorizedReceipt ||
		app.state.Protocol.RuleUpgrades.ActiveReceiptKey == authorizedReceipt ||
		app.state.Protocol.HolderFees.Reserve < exactFee/10 || !bytes.Equal(initialGenesis, canonical(app.genesis)) {
		t.Fatal("later wallet rules dropped the fee activation or reserved balance")
	}
	checkPublicRuleReceipt(t, app, keys, proposal)
	beforeReplayAccrual := walletAccrual(app, publicFixtureAddress(idle))
	held := canonical(app.state)
	if err = app.Close(); err != nil {
		t.Fatal(err)
	}
	reopen, err := newDagEnabledLedger(app.genesis, app.anchor, root, false)
	if err != nil {
		t.Fatal(err)
	}
	defer reopen.Close()
	if !bytes.Equal(held, canonical(reopen.state)) {
		t.Fatal("fee activation or reserve changed during cold replay")
	}
	checkPublicRuleReceipt(t, reopen, keys, proposal)
	checkCredit(reopen)
	if walletAccrual(reopen, publicFixtureAddress(idle)) != beforeReplayAccrual {
		t.Fatal("cold wallet accrual changed")
	}
	t.Log("certified fee atoms", strconv.FormatUint(exactFee, 10))
}
