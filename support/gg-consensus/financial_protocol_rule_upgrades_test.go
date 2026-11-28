//go:build !js

package main

// All identities here are the existing public deterministic offline fixtures.
// These tests start no consensus actor, listener, profile or installed binary.
import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/hex"
	"encoding/json"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"testing"
	"time"

	abci "github.com/cometbft/cometbft/abci/types"
	cmted "github.com/cometbft/cometbft/crypto/ed25519"
	cmtjson "github.com/cometbft/cometbft/libs/json"
)

func publicRuleUpgradeVotes(t *testing.T, base *financialDagExecution, operation protocolOperation, keys map[string]ed25519.PrivateKey, payer ed25519.PrivateKey, indexes []int) protocolOperation {
	t.Helper()
	change := *operation.Upgrade
	change.Body = copyProtocolUpgradeBody(change.Body)
	change.Ballots, change.Consents = []protocolCommitteeBallot{}, []protocolMemberConsent{}
	root := protocolUpgradeRoot(change.Body)
	ballotDomain, readyDomain := "GG-FINANCIAL-UPGRADE-BALLOT-v1\x00", "GG-FINANCIAL-UPGRADE-READY-v1\x00"
	if change.Body.Schema == protocolRuleUpgradeBodySchema {
		ballotDomain, readyDomain = protocolRuleUpgradeBallotDomain, protocolRuleUpgradeReadyDomain
	}
	for _, index := range indexes {
		member := base.money.Protocol.state.Committee.Members[index]
		ballot, ready := []byte(ballotDomain+root+"\x00"+member.ValidatorKey), []byte(readyDomain+root+"\x00"+member.ValidatorKey)
		sign := func(address string, message []byte) string {
			return hex.EncodeToString(ed25519.Sign(keys[address], message))
		}
		change.Ballots = append(change.Ballots, protocolCommitteeBallot{ValidatorKey: member.ValidatorKey, Signature: sign(member.AccountKey, ballot)})
		change.Consents = append(change.Consents, protocolMemberConsent{ValidatorKey: member.ValidatorKey,
			AccountSignature: sign(member.AccountKey, ready), NodeSignature: sign(member.NodeKey, ready),
			OwnerSignature: sign(member.OwnerPeerKey, ready), ValidatorSignature: sign(member.ValidatorKey, ready)})
	}
	account, _, err := base.money.Tree.get(context.Background(), publicFixtureAddress(payer))
	if err != nil {
		t.Fatal(err)
	}
	operation.Upgrade = &change
	return publicFixtureAuthorize(t, base, operation, payer, account.Nonce)
}

func TestTestnetSupplyExpansionCertifiedQuorumActivationAndReplay(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, _, root := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	legacy := publicWalletUpgrade(t, backend.current, keys, payer)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{legacy}))
	for !protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		commitFinancialSDK(t, app, nil)
	}
	operation := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 1)
	rule := protocolSupplyExpansionRuleSchema
	expansion := protocolSupplyExpansion{MaxSupply: "100000000000000"}
	for _, member := range app.state.Protocol.Committee.Members {
		expansion.Allocations = append(expansion.Allocations, economicCredit{member.AccountKey, "1000000000000"})
	}
	expansion.Allocations = append(expansion.Allocations, economicCredit{publicFixtureAddress(payer), "1000000000000"})
	sort.Slice(expansion.Allocations, func(i, j int) bool { return expansion.Allocations[i].Address < expansion.Allocations[j].Address })
	body := &operation.Upgrade.Body
	body.RuleSchema, body.SupplyExpansion, body.WalletRegistration = &rule, &expansion, legacy.Upgrade.Body.WalletRegistration
	assertPublicCanonicalJSON(t, *body)
	activationHeight := int64(body.ActivationHeight)
	underQuorum := publicRuleUpgradeVotes(t, backend.current, operation, keys, payer, []int{0, 1})
	rejectPublicWalletOperation(t, app, underQuorum)
	operation = publicRuleUpgradeVotes(t, backend.current, operation, keys, payer, []int{0, 1, 2})
	raw := publicFixtureBatch(t, backend.current, []protocolOperation{operation})
	unchanged := canonical(app.state)
	check, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: raw})
	if err != nil || check.Code != 0 || !bytes.Equal(unchanged, canonical(app.state)) {
		t.Fatal("quorum check failed or changed certified state", err, check)
	}
	commitFinancialSDK(t, app, raw)
	if cursor := app.state.Protocol.RuleUpgrades; cursor == nil || cursor.Pending == nil || cursor.Version != 8 || cursor.MaxSupply != "" {
		t.Fatal("certified decision activated early")
	}
	for app.state.Height+1 < activationHeight {
		commitFinancialSDK(t, app, nil)
	}
	before := backend.current.money
	legacyCap := financialMaximumSupply(app.genesis)
	if app.state.Protocol.RuleUpgrades.MaxSupply != "" || before.Tree.rules.limit() != legacyCap {
		t.Fatal("old cap was not enforced immediately before activation")
	}
	beforeAccounts := make(map[string]Account, len(expansion.Allocations))
	for _, allocation := range expansion.Allocations {
		account, found, err := before.Tree.get(ctx, allocation.Address)
		if err != nil || !found {
			t.Fatal("pre-activation account missing", err)
		}
		beforeAccounts[allocation.Address] = account
	}
	commitFinancialSDK(t, app, nil)
	checkActivated := func(ledger *Ledger) {
		t.Helper()
		service := ledger.financial.(*financialNativeApplication)
		cursor := ledger.state.Protocol.RuleUpgrades
		if cursor == nil || cursor.Pending != nil || cursor.Version != 9 || cursor.MaxSupply != expansion.MaxSupply ||
			cursor.SupplyExpansionReceipt != cursor.ActiveReceiptKey || service.current.money.Tree.rules.limit() != 100000000000000 ||
			ledger.state.GenesisHash != app.anchor || ledger.state.Height != activationHeight {
			t.Fatal("certified supply or activation mismatch")
		}
		oldIssued, _ := economicAmount(before.Protocol.state.Economics.Issued)
		issued, _ := economicAmount(ledger.state.Protocol.Economics.Issued)
		if issued-oldIssued != 5000000000000 {
			t.Fatal("incorrect certified issuance")
		}
		assertPublicCanonicalJSON(t, ledger.state)
		for _, allocation := range expansion.Allocations {
			oldAccount := beforeAccounts[allocation.Address]
			proof, err := service.Account(ctx, ledger.state, allocation.Address)
			if err != nil {
				t.Fatal("certified account proof unavailable", err)
			}
			packet := publicFixturePacket(t, ledger, keys)
			packet.FinancialAccount, packet.ExpectedFinancialAccount = &proof, allocation.Address
			if _, err := verifyInput(packet); err != nil {
				t.Fatal("SDK account verification failed", err)
			}
			newAccount, found, err := service.current.money.Tree.get(ctx, allocation.Address)
			oldBalance, _ := economicAmount(oldAccount.Balance)
			newBalance, _ := economicAmount(newAccount.Balance)
			if err != nil || !found || newAccount.Nonce != oldAccount.Nonce || newBalance-oldBalance != 1000000000000 {
				t.Fatal("allocation or account nonce mismatch", err)
			}
		}
		checkPublicRuleReceipt(t, ledger, keys, operation)
	}
	checkActivated(app)
	snapshot := canonical(app.state)
	if err = app.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := newDagEnabledLedger(app.genesis, app.anchor, root, false)
	if err != nil {
		t.Fatal("supply expansion cold replay", err)
	}
	defer reopened.Close()
	if !bytes.Equal(snapshot, canonical(reopened.state)) {
		t.Fatal("cold replay lost certified supply change")
	}
	checkActivated(reopened)
	if err = reopened.Close(); err != nil {
		t.Fatal(err)
	}
	var signers []cmted.PrivKey
	for _, member := range app.genesis.Protocol.Committee.Members {
		signers = append(signers, cmted.PrivKey(keys[member.ValidatorKey]))
	}
	signed := financialFixtureSDKChain(t, app.genesis, app.anchor, root, app.state, signers)
	header, err := cmtjson.Marshal(signed)
	if err != nil {
		t.Fatal(err)
	}
	certificate := dagArchiveCertificate{Schema: "gg.consensus.proof.v1", Genesis: app.genesis, GenesisHash: app.anchor, SignedHeader: header, State: copyState(app.state)}
	request := financialArchiveCommand{ArchivePath: filepath.Join(t.TempDir(), "supply-expansion.ggfin"), Root: root, Certificate: &certificate, Genesis: app.genesis, GenesisHash: app.anchor}
	var archive bytes.Buffer
	if _, err = exportFinancialArchive(ctx, &archive, request); err != nil {
		t.Fatal("supply expansion archive", err)
	}
	restore, file, info := financialRestoreFixture(t, request, archive.Bytes())
	if result, err := restoreFinancialArchive(ctx, file, info, restore); err != nil || result["application_store_restored"] != true {
		t.Fatal("supply expansion archive restore", err)
	}
	restored, err := newDagEnabledLedger(app.genesis, app.anchor, restore.RestoreRoot, false)
	if err != nil {
		t.Fatal("open restored supply expansion", err)
	}
	defer restored.Close()
	if !bytes.Equal(snapshot, canonical(restored.state)) {
		t.Fatal("archive restore changed certified supply")
	}
	checkActivated(restored)
}

func publicSuccessiveRuleUpgrade(t *testing.T, base *financialDagExecution, keys map[string]ed25519.PrivateKey, payer ed25519.PrivateKey, quota uint64) protocolOperation {
	t.Helper()
	state := base.money.Protocol.state
	version, previousRoot, previousKey := uint64(8), state.Upgrade.ProposalRoot, DagZero
	if cursor := state.RuleUpgrades; cursor != nil {
		version, previousRoot, previousKey = cursor.Version, cursor.ActiveRoot, cursor.ActiveReceiptKey
	}
	committeeRoot, err := publicCommitteeRoot(state.Committee, base.anchor)
	if err != nil {
		t.Fatal(err)
	}
	height, rule := base.money.Protocol.height+1, protocolWalletRuleSchema
	body := protocolUpgradeBody{ActivationHeight: height + 2, ExpiresHeight: height + 64, FromCommitteeRoot: committeeRoot,
		FromVersion: version, Genesis: base.anchor, NextVersion: version + 1, PreviousReceiptKey: &previousKey, PreviousUpgradeRoot: &previousRoot,
		RuleSchema: &rule, Schema: protocolRuleUpgradeBodySchema, SourceCommitment: hashHex([]byte("PUBLIC SUCCESSIVE RULE FIXTURE SOURCE")),
		WalletRegistration: protocolWalletPolicy{MaxRegistrationsPerBlock: quota, MaxWorkHeights: 64, Schema: protocolWalletRuleSchema, WorkTarget: strings.Repeat("f", 64)}}
	operation := protocolOperation{Schema: "gg.financial.protocol-operation.v1", Upgrade: &protocolUpgradeOperation{Body: body}}
	return publicRuleUpgradeVotes(t, base, operation, keys, payer, []int{0, 1, 2})
}

func publicCurrentRuleWallet(t *testing.T, base *financialDagExecution, key ed25519.PrivateKey) protocolOperation {
	t.Helper()
	if base.money.Protocol.state.RuleUpgrades == nil {
		return publicWalletRegistration(t, base, key)
	}
	cursor := base.money.Protocol.state.RuleUpgrades
	body := protocolWalletBody{Address: publicFixtureAddress(key), AnchorHeight: cursor.WalletWorkAnchor.Height, AnchorRoot: cursor.WalletWorkAnchor.Root,
		ExpiresHeight: cursor.WalletWorkAnchor.Height + cursor.WalletRegistration.MaxWorkHeights, Genesis: base.anchor,
		Nonce: hashHex(append([]byte("PUBLIC SUCCESSIVE WALLET NONCE"), key[32:]...)), Schema: "gg.financial.wallet-registration.v1"}
	fee := protocolFeeBody{ChainID: base.genesis.ChainID, Genesis: base.anchor, MaxFee: "0", Operation: protocolWalletRoot(body),
		Schema: "gg.financial.protocol-fee.v1", Sender: body.Address}
	operation := protocolOperation{Schema: "gg.financial.protocol-operation.v1", Wallet: &protocolWalletOperation{Body: body},
		Fee: protocolFeeAuthorization{Body: fee, Signature: hex.EncodeToString(ed25519.Sign(key, protocolFeeMessage(fee)))}}
	publicWalletWork(t, base, &operation, key)
	return operation
}

func checkPublicRuleReceipt(t *testing.T, app *Ledger, keys map[string]ed25519.PrivateKey, operation protocolOperation) {
	t.Helper()
	selector := protocolRegistrySelector{Namespace: "operations", Key: protocolOperationReceiptKey(operation.Fee.Body.Sender, operation.Fee.Body.Nonce)}
	proof, err := app.financial.(*financialNativeApplication).Registry(context.Background(), app.state, selector)
	if err != nil {
		t.Fatal("retained operation proof", err)
	}
	packet := publicFixturePacket(t, app, keys)
	packet.FinancialRegistry, packet.ExpectedFinancialRegistry = &proof, &selector
	verified, err := verifyInput(packet)
	if err != nil || verified["financial_registry_verified"] != true || verified["financial_registry_exists"] != true {
		t.Fatal("SDK-certified retained operation receipt", err)
	}
	var receipt protocolOperationReceipt
	raw, exists, err := checkFinancialCertifiedRegistry(context.Background(), proof, app.state, app.genesis, selector)
	if err != nil || !exists || decodeStrict(raw, &receipt) != nil || receipt.Authorization != protocolFeeAuthorizationID(operation.Fee) {
		t.Fatal("exact retained authorization", err)
	}
	if operation.Upgrade != nil && operation.Upgrade.Body.Schema == protocolRuleUpgradeBodySchema {
		if receipt.Schema != "gg.financial.operation-receipt.v2" || receipt.Kind != "PROTOCOL_RULE_UPGRADE_DECIDED" || receipt.RuleUpgrade == nil ||
			receipt.RuleUpgrade.ProposalRoot != protocolUpgradeRoot(operation.Upgrade.Body) || len(raw) > 4096 {
			t.Fatal("compact v2 decision receipt")
		}
	} else if receipt.Schema != "gg.financial.operation-receipt.v1" || receipt.RuleUpgrade != nil {
		t.Fatal("legacy receipt changed encoding")
	}
}

func TestProtocolRuleUpgradePublicCanonicalVectors(t *testing.T) {
	// Independent stdlib sorted-JSON + SHA256 vectors, embedded for portability.
	const first = `{"activation_height":"40","expires_height":"80","from_committee_root":"2222222222222222222222222222222222222222222222222222222222222222","from_version":"8","genesis_hash":"1111111111111111111111111111111111111111111111111111111111111111","next_version":"9","previous_receipt_key":"0000000000000000000000000000000000000000000000000000000000000000","previous_upgrade_root":"4444444444444444444444444444444444444444444444444444444444444444","rule_schema":"gg.financial.wallet-policy.v1","schema":"gg.financial.protocol-upgrade.v2","source_commitment":"3333333333333333333333333333333333333333333333333333333333333333","wallet_registration":{"max_registrations_per_block":"8","max_work_heights":"64","schema":"gg.financial.wallet-policy.v1","work_target":"ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"}}`
	const second = `{"activation_height":"60","expires_height":"100","from_committee_root":"2222222222222222222222222222222222222222222222222222222222222222","from_version":"9","genesis_hash":"1111111111111111111111111111111111111111111111111111111111111111","next_version":"10","previous_receipt_key":"e1e9d2274373d733ea64e4e819ddc92b786405ac18549a8faced439e56aea7cb","previous_upgrade_root":"2727001e40ea35cdcca111986dd49d493f3e331d2a4ec626bb9b1d47fc0bb187","rule_schema":"gg.financial.wallet-policy.v1","schema":"gg.financial.protocol-upgrade.v2","source_commitment":"3333333333333333333333333333333333333333333333333333333333333333","wallet_registration":{"max_registrations_per_block":"8","max_work_heights":"64","schema":"gg.financial.wallet-policy.v1","work_target":"ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"}}`
	for _, vector := range []struct{ raw, root string }{{first, "2727001e40ea35cdcca111986dd49d493f3e331d2a4ec626bb9b1d47fc0bb187"},
		{second, "fa161ad8ec1e4a5bc4009eceb98803ed0ae6e8fe0e4a8dc4595cf20874506375"}} {
		var body protocolUpgradeBody
		if decodeStrict([]byte(vector.raw), &body) != nil || string(canonical(body)) != vector.raw || protocolUpgradeRoot(body) != vector.root {
			t.Fatal("public cross-language body/root vector differs")
		}
	}
	if hex.EncodeToString([]byte(protocolRuleUpgradeBallotDomain)) != "47472d46494e414e4349414c2d555047524144452d42414c4c4f542d763200" ||
		hex.EncodeToString([]byte(protocolRuleUpgradeReadyDomain)) != "47472d46494e414e4349414c2d555047524144452d52454144592d763200" {
		t.Fatal("public readiness/ballot NUL domains differ")
	}
}

func TestProtocolRuleUpgradeLegacyPresenceAndCanonicalBytes(t *testing.T) {
	base, keys, _ := publicProtocolFixture(t)
	payer := keys[base.genesis.FinancialAccounts.Allocations[0].Address]
	legacy := publicWalletUpgrade(t, base, keys, payer).Upgrade.Body
	raw := canonical(legacy)
	var fields map[string]any
	if json.Unmarshal(raw, &fields) != nil || !bytes.Equal(raw, canonical(fields)) {
		t.Fatal("legacy body canonical encoding changed")
	}
	for _, key := range []string{"previous_receipt_key", "previous_upgrade_root", "rule_schema"} {
		for _, value := range []any{"", nil} {
			changed := map[string]any{}
			for name, item := range fields {
				changed[name] = item
			}
			changed[key] = value
			var body protocolUpgradeBody
			if decodeStrict(canonical(changed), &body) == nil {
				t.Fatal("legacy accepted v2 key", key)
			}
		}
	}
	receipt := protocolOperationReceipt{Authorization: hashHex([]byte("PUBLIC AUTHORIZATION")), Fee: "10", Height: 1, Kind: "NONCE_CANCELLED",
		Operation: hashHex([]byte("PUBLIC CANCEL")), Schema: "gg.financial.operation-receipt.v1", Sender: publicFixtureAddress(payer)}
	raw = canonical(receipt)
	fields = nil
	if json.Unmarshal(raw, &fields) != nil || !bytes.Equal(raw, canonical(fields)) || bytes.Contains(raw, []byte("rule_upgrade")) {
		t.Fatal("legacy receipt encoding changed")
	}
	for _, value := range []any{nil, map[string]any{}} {
		fields["rule_upgrade"] = value
		var changed protocolOperationReceipt
		if decodeStrict(canonical(fields), &changed) == nil {
			t.Fatal("legacy receipt accepted v2 key, including null")
		}
	}
}

func TestProtocolRuleUpgradeSuccessiveActivationReceiptsColdReplayAndRestore(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, _, root := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	legacy := publicWalletUpgrade(t, backend.current, keys, payer)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{legacy}))
	for !protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		commitFinancialSDK(t, app, nil)
	}
	wallet := publicCurrentRuleWallet(t, backend.current, publicFixtureKey("successive legacy registered wallet"))
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{wallet}))
	originals := []protocolOperation{legacy, wallet}
	var frozenLegacy []byte
	for step := uint64(0); step < 2; step++ {
		operation := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 3+step)
		raw := publicFixtureBatch(t, backend.current, []protocolOperation{operation})
		commitFinancialSDK(t, app, raw)
		if step == 0 {
			frozenLegacy = canonical(app.state.Protocol.Upgrade)
		}
		cursor := app.state.Protocol.RuleUpgrades
		if cursor == nil || cursor.Version != 8+step || cursor.Pending == nil {
			t.Fatal("admission activated early or lost pending decision")
		}
		for _, mutate := range []func(*protocolRuleUpgrades){
			func(value *protocolRuleUpgrades) { value.ActiveRoot = DagZero },
			func(value *protocolRuleUpgrades) { value.HeadRoot = DagZero },
			func(value *protocolRuleUpgrades) {
				value.Pending.ReceiptKey = value.ActiveReceiptKey
				value.HeadReceiptKey = value.ActiveReceiptKey
			},
		} {
			changed := copyProtocolRuleUpgrades(cursor)
			mutate(changed)
			if validateProtocolRuleUpgrades(changed, app.state.Protocol.Upgrade, app.genesis, app.anchor, uint64(app.state.Height)) == nil {
				t.Fatal("structural cursor accepted zero root or reused predecessor receipt")
			}
		}
		var entry financialJournalEntry
		stored, err := backend.store.history.get(ctx, financialHeightKey(app.state.Height))
		if err != nil || decodeStrict(stored, &entry) != nil || !bytes.Equal(entry.Transaction, raw) {
			t.Fatal("exact signed original not retained", err)
		}
		oldWork := publicCurrentRuleWallet(t, backend.current, publicFixtureKey("old rule work "+strconv.FormatUint(step, 10)))
		commitFinancialSDK(t, app, nil)
		if app.state.Protocol.RuleUpgrades.Version != 8+step {
			t.Fatal("activated one height early")
		}
		before := copyState(app.state)
		commitFinancialSDK(t, app, nil)
		cursor = app.state.Protocol.RuleUpgrades
		if cursor.Version != 9+step || cursor.Pending != nil || cursor.HeadRoot != cursor.ActiveRoot || cursor.HeadReceiptKey != cursor.ActiveReceiptKey ||
			cursor.WalletRegistration.MaxRegistrationsPerBlock != 3+step || cursor.WalletWorkAnchor.Height != uint64(before.Height) ||
			cursor.WalletWorkAnchor.Root != before.StateRoot || cursor.PreviousWorkAnchor != nil || cursor.Registrations != 0 ||
			!bytes.Equal(canonical(before.AccountTree), canonical(app.state.AccountTree)) {
			t.Fatal("deterministic activation/policy/reanchor changed accounts")
		}
		view, viewErr := walletPolicyView(app.state, app.genesis)
		if viewErr != nil || view.Version != strconv.FormatUint(9+step, 10) || view.RuleUpgrades == nil || view.Policy == nil ||
			view.Policy.MaxRegistrationsPerBlock != 3+step || !bytes.Equal(frozenLegacy, canonical(view.Upgrade)) {
			t.Fatal("wallet policy view did not select current compiled rule", viewErr)
		}
		assertPublicCanonicalJSON(t, view)
		for _, mutate := range []func(*protocolRuleUpgrades){
			func(value *protocolRuleUpgrades) { value.WalletRegistration.MaxRegistrationsPerBlock++ },
			func(value *protocolRuleUpgrades) {
				value.ActiveReceiptKey = hashHex([]byte("PUBLIC UNKNOWN RECEIPT"))
				value.HeadReceiptKey = value.ActiveReceiptKey
			},
		} {
			changed := backend.current.money
			changed.Protocol = changed.Protocol.clone()
			mutate(changed.Protocol.state.RuleUpgrades)
			if validateProtocolRuleUpgradeRegistry(ctx, changed.Protocol, app.genesis, app.anchor) == nil {
				t.Fatal("active cursor not cross-checked with immutable decision receipt")
			}
		}
		if _, err := expectedWalletRegistrationWork(backend.current, oldWork); err == nil {
			t.Fatal("pre-activation original survived declared reanchor boundary")
		}
		rejectPublicWalletOperation(t, app, operation)
		originals = append(originals, operation)
		registration := publicCurrentRuleWallet(t, backend.current, publicFixtureKey("registered rule wallet "+strconv.FormatUint(step, 10)))
		commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{registration}))
		originals = append(originals, registration)
		if !bytes.Equal(frozenLegacy, canonical(app.state.Protocol.Upgrade)) {
			t.Fatal("legacy upgrade mutated after cursor creation")
		}
		for _, original := range originals {
			checkPublicRuleReceipt(t, app, keys, original)
		}
		assertPublicCanonicalJSON(t, app.state)
	}
	snapshot := canonical(app.state)
	if err := app.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := newDagEnabledLedger(app.genesis, app.anchor, root, false)
	if err != nil {
		t.Fatal("successive upgrade cold replay", err)
	}
	defer reopened.Close()
	if !bytes.Equal(snapshot, canonical(reopened.state)) {
		t.Fatal("cold replay changed rules or receipts")
	}
	for _, original := range originals {
		checkPublicRuleReceipt(t, reopened, keys, original)
	}
	if err = reopened.Close(); err != nil {
		t.Fatal(err)
	}
	signers := []cmted.PrivKey{}
	for _, member := range app.genesis.Protocol.Committee.Members {
		signers = append(signers, cmted.PrivKey(keys[member.ValidatorKey]))
	}
	signed := financialFixtureSDKChain(t, app.genesis, app.anchor, root, app.state, signers)
	header, err := cmtjson.Marshal(signed)
	if err != nil {
		t.Fatal(err)
	}
	certificate := dagArchiveCertificate{Schema: "gg.consensus.proof.v1", Genesis: app.genesis, GenesisHash: app.anchor, SignedHeader: header, State: copyState(app.state)}
	request := financialArchiveCommand{ArchivePath: filepath.Join(t.TempDir(), "successive-rules.ggfin"), Root: root, Certificate: &certificate, Genesis: app.genesis, GenesisHash: app.anchor}
	var archive bytes.Buffer
	if _, err = exportFinancialArchive(ctx, &archive, request); err != nil {
		t.Fatal("successive export", err)
	}
	restore, file, info := financialRestoreFixture(t, request, archive.Bytes())
	if result, err := restoreFinancialArchive(ctx, file, info, restore); err != nil || result["application_store_restored"] != true {
		t.Fatal("successive restore", err)
	}
	restored, err := newDagEnabledLedger(app.genesis, app.anchor, restore.RestoreRoot, false)
	if err != nil {
		t.Fatal(err)
	}
	defer restored.Close()
	if !bytes.Equal(snapshot, canonical(restored.state)) {
		t.Fatal("restored rule cursor/history differs")
	}
	for _, original := range originals {
		checkPublicRuleReceipt(t, restored, keys, original)
	}
}

func TestProtocolRuleUpgradeReadinessContextAndPendingRejections(t *testing.T) {
	app, backend, keys, _, _ := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	legacy := publicWalletUpgrade(t, backend.current, keys, payer)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{legacy}))
	for !protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		commitFinancialSDK(t, app, nil)
	}
	good := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 3)
	all := publicRuleUpgradeVotes(t, backend.current, good, keys, payer, []int{0, 1, 2, 3})
	for _, mutation := range []func(*protocolUpgradeOperation){
		func(v *protocolUpgradeOperation) { v.Ballots, v.Consents = v.Ballots[:2], v.Consents[:2] },
		func(v *protocolUpgradeOperation) { v.Consents = v.Consents[:2] },
		func(v *protocolUpgradeOperation) { v.Consents = append(v.Consents, all.Upgrade.Consents[3]) },
		func(v *protocolUpgradeOperation) { v.Consents[0].NodeSignature = v.Consents[0].AccountSignature },
		func(v *protocolUpgradeOperation) { v.Consents[0].OwnerSignature = v.Consents[0].AccountSignature },
		func(v *protocolUpgradeOperation) { v.Consents[0].ValidatorSignature = v.Consents[0].AccountSignature },
		func(v *protocolUpgradeOperation) { v.Consents[0].AccountSignature = strings.Repeat("0", 128) },
		func(v *protocolUpgradeOperation) {
			member := backend.current.money.Protocol.state.Committee.Members[0]
			v.Ballots[0].Signature = hex.EncodeToString(ed25519.Sign(keys[member.AccountKey], []byte("GG-FINANCIAL-UPGRADE-BALLOT-v1\x00"+protocolUpgradeRoot(v.Body)+"\x00"+member.ValidatorKey)))
		},
		func(v *protocolUpgradeOperation) { v.Body.SourceCommitment = strings.Repeat("a", 64) },
		func(v *protocolUpgradeOperation) { v.Body.Genesis = strings.Repeat("a", 64) },
		func(v *protocolUpgradeOperation) { *v.Body.PreviousUpgradeRoot = strings.Repeat("a", 64) },
		func(v *protocolUpgradeOperation) { *v.Body.PreviousReceiptKey = strings.Repeat("a", 64) },
		func(v *protocolUpgradeOperation) { *v.Body.RuleSchema = "gg.financial.unknown-rule.v1" },
		func(v *protocolUpgradeOperation) { v.Body.ActivationHeight = backend.current.money.Protocol.height + 2 },
		func(v *protocolUpgradeOperation) { v.Body.ExpiresHeight = backend.current.money.Protocol.height },
	} {
		bad := good
		change := *good.Upgrade
		change.Body = copyProtocolUpgradeBody(change.Body)
		change.Ballots = append([]protocolCommitteeBallot(nil), change.Ballots...)
		change.Consents = append([]protocolMemberConsent(nil), change.Consents...)
		mutation(&change)
		bad.Upgrade = &change
		rejectPublicWalletOperation(t, app, bad)
	}
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{good}))
	conflicting := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 4)
	rejectPublicWalletOperation(t, app, conflicting)
	if app.state.Protocol.RuleUpgrades.Pending == nil {
		t.Fatal("pending original lost after rejected conflict")
	}
}

func TestProtocolRuleUpgradeWeightedWholePredecessorQuorum(t *testing.T) {
	model, keys, _ := publicProtocolFixture(t)
	for index, power := range []string{"1", "1", "2", "2"} {
		model.genesis.Protocol.Committee.Members[index].Power = power
	}
	genesis := model.genesis
	anchor := hashHex(canonical(genesis))
	app, err := newDagEnabledLedger(genesis, anchor, t.TempDir(), true)
	if err != nil {
		t.Fatal(err)
	}
	defer app.Close()
	backend := app.financial.(*financialNativeApplication)
	payer := keys[genesis.FinancialAccounts.Allocations[0].Address]
	legacy := publicWalletUpgrade(t, backend.current, keys, payer)
	legacy = publicRuleUpgradeVotes(t, backend.current, legacy, keys, payer, []int{0, 1, 2, 3})
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{legacy}))
	for !protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		commitFinancialSDK(t, app, nil)
	}
	exact := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 3) // 1+1+2 of whole power 6.
	rejectPublicWalletOperation(t, app, exact)
	greater := publicRuleUpgradeVotes(t, backend.current, exact, keys, payer, []int{1, 2, 3}) // 1+2+2 > 2/3.
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{greater}))
	if app.state.Protocol.RuleUpgrades == nil || app.state.Protocol.RuleUpgrades.Pending == nil {
		t.Fatal("strict whole-predecessor quorum did not admit")
	}
}

func publicRuleActivationBoundary(t *testing.T) (*Ledger, *financialNativeApplication, map[string]ed25519.PrivateKey, ed25519.PrivateKey) {
	t.Helper()
	app, backend, keys, _, _ := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	legacy := publicWalletUpgrade(t, backend.current, keys, payer)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{legacy}))
	for !protocolWalletsActive(*app.state.Protocol, uint64(app.state.Height)) {
		commitFinancialSDK(t, app, nil)
	}
	operation := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 3)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{operation}))
	for uint64(app.state.Height)+1 < operation.Upgrade.Body.ActivationHeight {
		commitFinancialSDK(t, app, nil)
	}
	if app.state.Protocol.RuleUpgrades.Version != 8 || uint64(app.state.Height)+1 != operation.Upgrade.Body.ActivationHeight {
		t.Fatal("not immediately before the deterministic rule boundary")
	}
	return app, backend, keys, payer
}

func publicRuleBoundaryCancel(t *testing.T, backend *financialNativeApplication, payer ed25519.PrivateKey) []byte {
	t.Helper()
	account, _, err := backend.current.money.Tree.get(context.Background(), publicFixtureAddress(payer))
	if err != nil {
		t.Fatal(err)
	}
	operation := protocolOperation{Schema: "gg.financial.protocol-operation.v1", Cancel: &protocolCancelBody{
		Genesis: backend.current.anchor, Nonce: account.Nonce, Replaces: hashHex([]byte("PUBLIC UNRELATED CANCEL")),
		Schema: "gg.financial.nonce-cancel.v1", Sender: account.Address}}
	operation = publicFixtureAuthorize(t, backend.current, operation, payer, account.Nonce)
	return publicFixtureBatch(t, backend.current, []protocolOperation{operation})
}

func TestProtocolRuleUpgradeCheckTxActivationBoundaryAcceptsUnrelatedOperation(t *testing.T) {
	ctx := context.Background()
	app, backend, _, payer := publicRuleActivationBoundary(t)
	raw := publicRuleBoundaryCancel(t, backend, payer)
	before := canonical(app.state)
	checked, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: raw})
	if err != nil || checked.Code != 0 || !bytes.Equal(before, canonical(app.state)) {
		t.Fatal("valid boundary operation rejected or mempool published activation", err, checked)
	}
	when := time.Unix(0, backend.store.timeNs+1000000)
	prepared, err := app.PrepareProposal(ctx, &abci.RequestPrepareProposal{Height: app.state.Height + 1, Time: when, MaxTxBytes: 1 << 20, Txs: [][]byte{raw}})
	if err != nil || len(prepared.Txs) != 1 || !bytes.Equal(before, canonical(app.state)) {
		t.Fatal("prepare disagreed with boundary CheckTx", err)
	}
	processed, err := app.ProcessProposal(ctx, &abci.RequestProcessProposal{Height: app.state.Height + 1, Time: when, Txs: prepared.Txs})
	if err != nil || processed.Status != abci.ResponseProcessProposal_ACCEPT || !bytes.Equal(before, canonical(app.state)) {
		t.Fatal("process disagreed with boundary CheckTx", err)
	}
	commitFinancialSDK(t, app, prepared.Txs[0])
	if app.state.Protocol.RuleUpgrades.Version != 9 || app.state.Protocol.RuleUpgrades.Pending != nil {
		t.Fatal("accepted boundary operation prevented certified activation")
	}
}

func TestProtocolRuleUpgradeCheckTxBoundaryRejectsOldWalletWorkAndMissingPredecessor(t *testing.T) {
	ctx := context.Background()
	app, backend, _, payer := publicRuleActivationBoundary(t)
	before := canonical(app.state)
	oldWork := publicCurrentRuleWallet(t, backend.current, publicFixtureKey("PUBLIC BOUNDARY OLD WALLET WORK"))
	raw := publicFixtureBatch(t, backend.current, []protocolOperation{oldWork})
	checked, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: raw})
	if err != nil || checked.Code == 0 || !bytes.Equal(before, canonical(app.state)) {
		t.Fatal("old wallet work survived boundary or mempool mutated state", err)
	}
	valid := publicRuleBoundaryCancel(t, backend, payer)
	if _, err = financialTransition(ctx, backend.current, valid, 0); err == nil {
		t.Fatal("activation projected without an authoritative predecessor")
	}
	wrong := copyState(app.state)
	wrong.StateRoot = hashHex([]byte("PUBLIC WRONG PREDECESSOR"))
	if _, err = financialTransition(ctx, backend.current, valid, 0, wrong); err == nil {
		t.Fatal("activation accepted a wrong predecessor root")
	}
	projected, err := financialTransition(ctx, backend.current, valid, 0, app.state)
	if err != nil || !projected.provisional || projected.money.Protocol.state.RuleUpgrades.Version != 9 {
		t.Fatal("private height projection failed", err)
	}
	if _, err = financialNativeState(app.state, projected, app.state.Height+1); err == nil || !bytes.Equal(before, canonical(app.state)) {
		t.Fatal("provisional projection became a certified state")
	}
}

func TestProtocolProducerWorkOverlapQuorumBoundaryWeightAndColdReplay(t *testing.T) {
	ctx := context.Background()
	model, keys, producers := publicProtocolFixture(t)
	genesis := model.genesis
	policy := *genesis.Protocol
	policy.ExpectedBlocksPerEpoch = 1
	genesis.Protocol = &policy
	anchor, root := hashHex(canonical(genesis)), t.TempDir()
	app, err := newDagEnabledLedger(genesis, anchor, root, true)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = app.Close() })
	backend := app.financial.(*financialNativeApplication)
	payer := keys[genesis.FinancialAccounts.Allocations[0].Address]
	worker := publicFixtureKey("producer work overlap worker")
	boundary := time.Unix(genesis.GenesisTime+int64(policy.Economics.EpochSeconds), 0)
	prepare := func(when time.Time, raw []byte) [][]byte {
		t.Helper()
		response, err := app.PrepareProposal(ctx, &abci.RequestPrepareProposal{
			Height: app.state.Height + 1, Time: when, MaxTxBytes: 1 << 20, Txs: [][]byte{raw},
		})
		if err != nil {
			t.Fatal("prepare at", when, err)
		}
		return response.Txs
	}
	advanceTo := func(height uint64) {
		t.Helper()
		for uint64(app.state.Height) < height {
			commitFinancialSDK(t, app, nil)
		}
	}

	legacy := publicWalletUpgrade(t, backend.current, keys, payer)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{legacy}))
	advanceTo(legacy.Upgrade.Body.ActivationHeight)
	overlap := func() protocolOperation {
		t.Helper()
		state := backend.current.money.Protocol.state
		walletPolicy := state.Upgrade.Body.WalletRegistration
		if state.RuleUpgrades != nil {
			walletPolicy = state.RuleUpgrades.WalletRegistration
		}
		operation := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, walletPolicy.MaxRegistrationsPerBlock)
		rule := protocolProducerWorkOverlapRuleSchema
		operation.Upgrade.Body.RuleSchema = &rule
		operation.Upgrade.Body.WalletRegistration = walletPolicy
		return publicRuleUpgradeVotes(t, backend.current, operation, keys, payer, []int{0, 1, 2})
	}
	rejectPublicWalletOperation(t, app, overlap())
	v9 := publicSuccessiveRuleUpgrade(t, backend.current, keys, payer, 3)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{v9}))
	advanceTo(v9.Upgrade.Body.ActivationHeight)
	upgrade := overlap()
	twoVotes := publicRuleUpgradeVotes(t, backend.current, upgrade, keys, payer, []int{0, 1})
	rejectPublicWalletOperation(t, app, twoVotes)
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{upgrade}))
	_, original, _ := publicFixtureBlock(t, backend.current, producers[0], worker, []Envelope{})
	before := canonical(app.state)
	if got := prepare(boundary, publicFixtureBatch(t, backend.current, nil, original)); len(got) != 0 ||
		app.state.Protocol.RuleUpgrades.ProducerWorkReceipt != "" || app.state.Protocol.PreviousProducerWork != nil ||
		!bytes.Equal(before, canonical(app.state)) {
		t.Fatal("a pending decision authorized previous-epoch work or changed committed state")
	}
	walletPolicy, walletAnchor := app.state.Protocol.RuleUpgrades.WalletRegistration, app.state.Protocol.RuleUpgrades.WalletWorkAnchor
	advanceTo(upgrade.Upgrade.Body.ActivationHeight)
	cursor := app.state.Protocol.RuleUpgrades
	operationReceipt := protocolOperationReceiptKey(upgrade.Fee.Body.Sender, upgrade.Fee.Body.Nonce)
	if cursor.Version != 10 || cursor.Pending != nil || cursor.ProducerWorkReceipt != operationReceipt ||
		cursor.WalletRegistration != walletPolicy || cursor.WalletWorkAnchor != walletAnchor || app.state.Protocol.PreviousProducerWork != nil {
		t.Fatal("quorum activation changed wallet policy or opened overlap before an epoch rollover")
	}
	checkPublicRuleReceipt(t, app, keys, upgrade)
	rejectPublicWalletOperation(t, app, overlap())
	registration := publicCurrentRuleWallet(t, backend.current, publicFixtureKey("producer work overlap recipient"))
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, []protocolOperation{registration}))

	// Two selected originals make the next target half the old target.
	for i := 0; i < 2; i++ {
		_, original, _ := publicFixtureBlock(t, backend.current, producers[0], worker, []Envelope{})
		commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, original))
	}
	previous := *app.state.Protocol
	if previous.Economics.NextEpoch != 0 || previous.WorkBlocks != 2 {
		t.Fatal("fixture did not establish a populated previous epoch")
	}
	account, exists, err := backend.current.money.Tree.get(ctx, publicFixtureAddress(payer))
	if err != nil || !exists {
		t.Fatal("fixture payer", err)
	}
	payment := publicFixturePayment(backend.current, payer, registration.Wallet.Body.Address, account.Nonce, "7")
	block, _, id := publicFixtureBlock(t, backend.current, producers[0], worker, []Envelope{payment})
	target := "7" + strings.Repeat("f", 63)
	var oldOnly, dualTarget []byte
	header := miningWorkHeader(block.Work.Job)
	for nonce := uint64(0); nonce < 256 && (oldOnly == nil || dualTarget == nil); nonce++ {
		digest := miningWorkDigest(header, nonce)
		digestHex := hex.EncodeToString(digest[:])
		if digestHex > previous.WorkTarget {
			continue
		}
		block.Work.Nonce = nonce
		block.Work.Signature = hex.EncodeToString(ed25519.Sign(worker, miningSignatureMessage(digest)))
		if digestHex <= target {
			dualTarget = publicFixtureBatch(t, backend.current, nil, canonical(block))
		} else {
			oldOnly = publicFixtureBatch(t, backend.current, nil, canonical(block))
		}
	}
	if oldOnly == nil || dualTarget == nil {
		t.Fatal("fixture did not find both old-work target cases")
	}
	for _, raw := range [][]byte{dualTarget, oldOnly} {
		checked, err := app.CheckTx(ctx, &abci.RequestCheckTx{Tx: raw})
		if err != nil || checked.Code != 0 {
			t.Fatal("an original did not meet the still-current old-epoch admission", err, checked)
		}
	}
	if len(prepare(boundary, oldOnly)) != 0 || len(prepare(boundary.Add(5*time.Second), dualTarget)) != 0 {
		t.Fatal("old-work nonce passed without meeting both targets or at the exclusive deadline")
	}
	if len(prepare(boundary.Add(5*time.Second-time.Nanosecond), dualTarget)) != 1 {
		t.Fatal("dual-target work was refused immediately before the deadline")
	}
	prepared := prepare(boundary, dualTarget)
	if len(prepared) != 1 {
		t.Fatal("dual-target work was refused at the first eligible time")
	}
	submitted, err := decodeFinancialDagBatch(dualTarget)
	if err != nil {
		t.Fatal(err)
	}
	selected, err := decodeFinancialDagBatch(prepared[0])
	if err != nil || len(selected.Blocks) != 1 || selected.Blocks[0] != submitted.Blocks[0] {
		t.Fatal("proposal changed the exact signed old-epoch original", err)
	}
	processed, err := app.ProcessProposal(ctx, &abci.RequestProcessProposal{Height: app.state.Height + 1, Time: boundary, Txs: prepared})
	if err != nil || processed.Status != abci.ResponseProcessProposal_ACCEPT {
		t.Fatal("process refused the prepared original", err)
	}
	if _, err = app.FinalizeBlock(ctx, &abci.RequestFinalizeBlock{Height: app.state.Height + 1, Time: boundary, Txs: prepared}); err != nil {
		t.Fatal("finalize refused the prepared original", err)
	}
	if _, err = app.Commit(ctx, &abci.RequestCommit{}); err != nil {
		t.Fatal(err)
	}
	state := app.state.Protocol
	prior := state.PreviousProducerWork
	if prior == nil || prior.Epoch != previous.Economics.NextEpoch || prior.AnchorHeight != previous.WorkAnchorHeight ||
		prior.AnchorRoot != previous.WorkAnchorRoot || prior.Target != previous.WorkTarget || state.WorkTarget != target ||
		state.Economics.NextEpoch != 1 || state.Settlements != 1 || state.WorkBlocks != 1 {
		t.Fatal("rollover did not close the old epoch and record one current work block")
	}
	reward := genesis.Protocol.InitialProducers[0].Body.RewardAccount
	weight, exists, err := backend.current.money.Protocol.work.get(ctx, reward)
	if err != nil || !exists || !bytes.Equal(weight, canonical(protocolEpochWeight{Epoch: 1, Weight: "2"})) {
		t.Fatal("old work did not earn exactly one weight at the current target", err)
	}
	rewardSelector := protocolRewardSelector{Address: reward, Index: 1}
	proof, err := backend.Reward(ctx, app.state, rewardSelector)
	if err != nil || checkFinancialCertifiedReward(ctx, proof, app.state, genesis, rewardSelector) != nil ||
		proof.Receipt.Epoch != 0 || proof.Receipt.ClosedThrough != 0 {
		t.Fatal("previous epoch did not retain its certified settlement", err)
	}
	if len(prepare(boundary.Add(time.Millisecond), dualTarget)) != 0 {
		t.Fatal("the same signed core could enter a second time")
	}
	checkPayment := func(app *Ledger) {
		t.Helper()
		receipt, err := app.financial.(*financialNativeApplication).Receipt(ctx, app.state, financialReceiptSelector{Block: id, Index: 0})
		if err != nil || receipt.Receipt.Leaf.Outcome != "APPLIED" || checkFinancialCertifiedReceipt(receipt, app.state, genesis) != nil {
			t.Fatal("missing certified payment from the exact original", err)
		}
	}
	checkPayment(app)
	snapshot := canonical(app.state)
	if err = app.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := newDagEnabledLedger(genesis, anchor, root, false)
	if err != nil {
		t.Fatal("overlap cold replay", err)
	}
	defer reopened.Close()
	if !bytes.Equal(snapshot, canonical(reopened.state)) {
		t.Fatal("cold replay changed the activation, payment, or epoch accounting")
	}
	checkPublicRuleReceipt(t, reopened, keys, upgrade)
	checkPayment(reopened)
}
