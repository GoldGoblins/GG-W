//go:build !js

package main

// Public deterministic identities and permissive work targets are fixtures,
// never activation parameters for an existing network.
import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/hex"
	"strconv"
	"strings"
	"testing"
	"time"

	abci "github.com/cometbft/cometbft/abci/types"
)

func publicWalletUpgrade(t *testing.T, base *financialDagExecution, keys map[string]ed25519.PrivateKey, payer ed25519.PrivateKey) protocolOperation {
	t.Helper()
	committee := base.money.Protocol.state.Committee
	from, err := publicCommitteeRoot(committee, base.anchor)
	if err != nil {
		t.Fatal(err)
	}
	height := base.money.Protocol.height + 1
	change := &protocolUpgradeOperation{Ballots: []protocolCommitteeBallot{}, Consents: []protocolMemberConsent{},
		Body: protocolUpgradeBody{ActivationHeight: height + 2, ExpiresHeight: height + 64, FromCommitteeRoot: from,
			FromVersion: 7, Genesis: base.anchor, NextVersion: 8, Schema: "gg.financial.protocol-upgrade.v1",
			SourceCommitment: hashHex([]byte("PUBLIC WALLET UPGRADE FIXTURE SOURCE")),
			WalletRegistration: protocolWalletPolicy{MaxRegistrationsPerBlock: 2, MaxWorkHeights: 64,
				Schema: "gg.financial.wallet-policy.v1", WorkTarget: strings.Repeat("f", 64)}}}
	root := protocolUpgradeRoot(change.Body)
	for _, member := range committee.Members[:3] {
		ballot := []byte("GG-FINANCIAL-UPGRADE-BALLOT-v1\x00" + root + "\x00" + member.ValidatorKey)
		ready := []byte("GG-FINANCIAL-UPGRADE-READY-v1\x00" + root + "\x00" + member.ValidatorKey)
		sign := func(address string, message []byte) string { return hex.EncodeToString(ed25519.Sign(keys[address], message)) }
		change.Ballots = append(change.Ballots, protocolCommitteeBallot{ValidatorKey: member.ValidatorKey, Signature: sign(member.AccountKey, ballot)})
		change.Consents = append(change.Consents, protocolMemberConsent{ValidatorKey: member.ValidatorKey,
			AccountSignature: sign(member.AccountKey, ready), NodeSignature: sign(member.NodeKey, ready),
			OwnerSignature: sign(member.OwnerPeerKey, ready), ValidatorSignature: sign(member.ValidatorKey, ready)})
	}
	account, _, _ := base.money.Tree.get(context.Background(), publicFixtureAddress(payer))
	return publicFixtureAuthorize(t, base, protocolOperation{Upgrade: change, Schema: "gg.financial.protocol-operation.v1"}, payer, account.Nonce)
}

func publicWalletRegistration(t *testing.T, base *financialDagExecution, key ed25519.PrivateKey) protocolOperation {
	t.Helper()
	plan := base.money.Protocol.state.Upgrade
	body := protocolWalletBody{Address: publicFixtureAddress(key), AnchorHeight: plan.WalletWorkAnchor.Height,
		AnchorRoot: plan.WalletWorkAnchor.Root, ExpiresHeight: plan.WalletWorkAnchor.Height + plan.Body.WalletRegistration.MaxWorkHeights,
		Genesis: base.anchor, Nonce: hashHex(append([]byte("PUBLIC WALLET NONCE"), key[32:]...)), Schema: "gg.financial.wallet-registration.v1"}
	fee := protocolFeeBody{ChainID: base.genesis.ChainID, Genesis: base.anchor, MaxFee: "0", Operation: protocolWalletRoot(body),
		Schema: "gg.financial.protocol-fee.v1", Sender: body.Address}
	operation := protocolOperation{Wallet: &protocolWalletOperation{Body: body}, Schema: "gg.financial.protocol-operation.v1",
		Fee: protocolFeeAuthorization{Body: fee, Signature: hex.EncodeToString(ed25519.Sign(key, protocolFeeMessage(fee)))}}
	if protocolWalletsActive(base.money.Protocol.state, base.money.Protocol.height) {
		publicWalletWork(t, base, &operation, key)
	}
	return operation
}

func publicWalletWork(t *testing.T, base *financialDagExecution, operation *protocolOperation, key ed25519.PrivateKey) {
	t.Helper()
	job, err := expectedWalletRegistrationWork(base, *operation)
	if err != nil {
		t.Fatal(err)
	}
	solution, _, _, err := mineFinancialWork(context.Background(), job, key, 0, 1)
	if err != nil || solution == nil {
		t.Fatal("finite wallet work", err)
	}
	operation.Wallet.Work = *solution
}

func rejectPublicWalletOperation(t *testing.T, app *Ledger, operation protocolOperation) {
	t.Helper()
	base := app.financial.(*financialNativeApplication).current
	before := canonical(app.state)
	response, err := app.CheckTx(context.Background(), &abci.RequestCheckTx{Tx: publicFixtureBatch(t, base, []protocolOperation{operation})})
	if err != nil || response.Code == 0 || !bytes.Equal(before, canonical(app.state)) {
		t.Fatal("invalid operation accepted or published state", err, response)
	}
}

// Compare the optimized kernel with the immutable transition on the same
// authenticated starting state. The legacy branch deliberately omits v8 rules.
func comparePublicWalletMoney(t *testing.T, base *financialDagExecution, payer ed25519.PrivateKey, recipient string, legacy bool, want string) {
	t.Helper()
	ctx := context.Background()
	account, _, _ := base.money.Tree.get(ctx, publicFixtureAddress(payer))
	payment := publicFixturePayment(base, payer, recipient, account.Nonce, "7")
	raw := canonical(payment)
	fee, err := economicMinimumFee(base.genesis.Protocol.Economics, uint64(len(raw)))
	if err != nil {
		t.Fatal(err)
	}
	var reference financialAccountTree
	var outcome string
	if legacy {
		reference, outcome, err = protocolTransferWithFee(ctx, *base.money.Tree, payment, fee)
	} else {
		reference, outcome, err = protocolTransferWithFee(ctx, *base.money.Tree, payment, fee, base.money.Protocol)
	}
	if err != nil || outcome != want {
		t.Fatal("immutable reference outcome", outcome, err)
	}
	binding := financialExecutionContext{BlockHash: hashHex(raw), Checkpoint: base.checkpoint + 1, Epoch: base.epoch,
		Genesis: base.anchor, OrderIndex: 1, Schema: "gg.financial.execution-context.v1", SourceHash: base.source.hash()}
	actual, err := executeFinancialProtocolMoney(ctx, base.genesis, base.anchor, base.money, binding, [][]byte{raw})
	charged := uint64(0)
	if want == "APPLIED" {
		charged = fee
	}
	if err != nil || len(actual.Receipts) != 1 || actual.Receipts[0].Outcome != want ||
		actual.Receipts[0].Fee != strconv.FormatUint(charged, 10) || actual.Summary.Fees != strconv.FormatUint(charged, 10) ||
		!bytes.Equal(canonical(reference.root.link), canonical(actual.Money.Tree.root.link)) {
		t.Fatal("optimized and immutable state/fee/outcome differ", err)
	}
}

func TestPublicWalletUpgradeGovernanceActivationAndExactlyOnce(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, producers, root := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	absent := publicFixtureAddress(publicFixtureKey("v8 absent recipient"))
	if bytes.Contains(canonical(app.state.Protocol), []byte(`"upgrade"`)) {
		t.Fatal("v7 acquired a serialized upgrade without a decision")
	}
	comparePublicWalletMoney(t, backend.current, payer, absent, true, "APPLIED")
	upgrade := publicWalletUpgrade(t, backend.current, keys, payer)
	bad := upgrade
	short := *upgrade.Upgrade
	short.Ballots, short.Consents = short.Ballots[:2], short.Consents[:2]
	bad.Upgrade = &short
	rejectPublicWalletOperation(t, app, bad)
	bad = upgrade
	wrongReady := *upgrade.Upgrade
	wrongReady.Consents = append([]protocolMemberConsent(nil), wrongReady.Consents...)
	wrongReady.Consents[0].NodeSignature = wrongReady.Consents[0].AccountSignature
	bad.Upgrade = &wrongReady
	rejectPublicWalletOperation(t, app, bad)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{upgrade}))
	if app.state.Protocol.Upgrade == nil || protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		t.Fatal("upgrade did not remain inactive until its agreed height")
	}
	assertPublicCanonicalJSON(t, app.state)
	rejectPublicWalletOperation(t, app, upgrade)
	comparePublicWalletMoney(t, backend.current, payer, absent, true, "APPLIED")
	walletKey := publicFixtureKey("v8 registered phone wallet")
	rejectPublicWalletOperation(t, app, publicWalletRegistration(t, backend.current, walletKey))
	commitFinancialSDK(t, app, nil)
	if protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		t.Fatal("activated one block early")
	}
	commitFinancialSDK(t, app, nil)
	if !protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		t.Fatal("did not activate at the agreed height")
	}
	comparePublicWalletMoney(t, backend.current, payer, absent, false, "REJECTED_UNREGISTERED_RECIPIENT")
	badKey := publicFixtureKey("v8 wrong possession wallet")
	bad = publicWalletRegistration(t, backend.current, badKey)
	bad.Fee.Signature = strings.Repeat("0", 128)
	publicWalletWork(t, backend.current, &bad, badKey)
	rejectPublicWalletOperation(t, app, bad)
	bad = publicWalletRegistration(t, backend.current, badKey)
	bad.Wallet.Work.Signature = strings.Repeat("0", 128)
	rejectPublicWalletOperation(t, app, bad)
	expiring := publicWalletRegistration(t, backend.current, publicFixtureKey("v8 expired offline original"))
	registration := publicWalletRegistration(t, backend.current, walletKey)
	beforeSupply, beforePot := app.state.SupplyAtomic, app.state.Protocol.FeePot
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{registration}))
	account, exists, err := backend.current.money.Tree.get(ctx, publicFixtureAddress(walletKey))
	if err != nil || !exists || account.Nonce != 1 || account.Balance != "0" ||
		app.state.SupplyAtomic != beforeSupply || app.state.Protocol.FeePot != beforePot {
		t.Fatal("registration charged/minted tokens or failed to consume nonce zero", err)
	}
	selector := protocolRegistrySelector{Namespace: "operations", Key: protocolOperationReceiptKey(account.Address, 0)}
	proof, err := backend.Registry(ctx, app.state, selector)
	raw, present, verifyErr := checkFinancialCertifiedRegistry(ctx, proof, app.state, app.genesis, selector)
	var receipt protocolOperationReceipt
	if err != nil || verifyErr != nil || !present || decodeStrict(raw, &receipt) != nil || receipt.Kind != "WALLET_REGISTERED" ||
		receipt.Fee != "0" || receipt.Authorization != protocolFeeAuthorizationID(registration.Fee) {
		t.Fatal("exact free registration receipt missing", err, verifyErr)
	}
	rejectPublicWalletOperation(t, app, registration)
	comparePublicWalletMoney(t, backend.current, payer, account.Address, false, "APPLIED")
	for _, target := range []struct{ address, outcome string }{{account.Address, "APPLIED"}, {absent, "REJECTED_UNREGISTERED_RECIPIENT"}} {
		sender, _, _ := backend.current.money.Tree.get(ctx, publicFixtureAddress(payer))
		payment := publicFixturePayment(backend.current, payer, target.address, sender.Nonce, "7")
		_, block, id := publicFixtureBlock(t, backend.current, producers[0], producers[0], []Envelope{payment})
		commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, block))
		proof, err := backend.Receipt(ctx, app.state, financialReceiptSelector{Block: id, Index: 0})
		if err != nil || checkFinancialCertifiedReceipt(proof, app.state, app.genesis) != nil || proof.Receipt.Leaf.Outcome != target.outcome {
			t.Fatal("SDK payment recipient rule/receipt mismatch", target.outcome, err)
		}
	}
	// Real epoch transitions must not replace a still-valid wallet anchor.
	for epoch := int64(1); epoch <= 3; epoch++ {
		_, err := app.FinalizeBlock(ctx, &abci.RequestFinalizeBlock{Height: app.state.Height + 1, Time: time.Unix(app.genesis.GenesisTime+epoch*10, 0)})
		if err != nil {
			t.Fatal(err)
		}
		if _, err = app.Commit(ctx, &abci.RequestCommit{}); err != nil {
			t.Fatal(err)
		}
		if _, err = expectedWalletRegistrationWork(backend.current, expiring); err != nil {
			t.Fatal("epoch rollover expired original wallet work anchor", err)
		}
	}
	for uint64(app.state.Height) <= expiring.Wallet.Body.ExpiresHeight {
		commitFinancialSDK(t, app, nil)
		if uint64(app.state.Height) <= expiring.Wallet.Body.ExpiresHeight {
			if _, err = expectedWalletRegistrationWork(backend.current, expiring); err != nil {
				t.Fatal("original anchor evicted before inclusive expiry", err)
			}
		}
	}
	rejectPublicWalletOperation(t, app, expiring)
	snapshot := canonical(app.state)
	if err = app.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := newDagEnabledLedger(app.genesis, app.anchor, root, false)
	if err != nil {
		t.Fatal("cold upgraded history replay", err)
	}
	defer reopened.Close()
	if !bytes.Equal(snapshot, canonical(reopened.state)) {
		t.Fatal("cold replay changed upgraded state")
	}
}
