package main

// The first explicitly governed capability upgrade. Nothing is enabled by a
// binary restart alone: the predecessor committee authorizes a source-bound
// plan and a future activation height. Absent Upgrade fields retain the exact
// historical v7 commitment encoding.
import (
	"context"
	"encoding/json"
	"errors"
	"strconv"
)

var errProtocolUpgrade = errors.New("GG_PROTOCOL_UPGRADE_INVALID")
var errWalletRegistration = errors.New("GG_WALLET_REGISTRATION_INVALID")

type protocolWalletPolicy struct {
	MaxRegistrationsPerBlock uint64 `json:"max_registrations_per_block,string"`
	MaxWorkHeights           uint64 `json:"max_work_heights,string"`
	Schema                   string `json:"schema"`
	WorkTarget               string `json:"work_target"`
}

type protocolUpgradeBody struct {
	ActivationHeight       uint64                   `json:"activation_height,string"`
	ExpiresHeight          uint64                   `json:"expires_height,string"`
	FromCommitteeRoot      string                   `json:"from_committee_root"`
	FromVersion            uint64                   `json:"from_version,string"`
	Genesis                string                   `json:"genesis_hash"`
	HolderFeesReceipt      *string                  `json:"holder_fees_receipt,omitempty"`
	NextVersion            uint64                   `json:"next_version,string"`
	PreviousReceiptKey     *string                  `json:"previous_receipt_key,omitempty"`
	PreviousUpgradeRoot    *string                  `json:"previous_upgrade_root,omitempty"`
	ProducerWorkReceipt    *string                  `json:"producer_work_receipt,omitempty"`
	RuleSchema             *string                  `json:"rule_schema,omitempty"`
	Schema                 string                   `json:"schema"`
	SourceCommitment       string                   `json:"source_commitment"`
	SupplyExpansion        *protocolSupplyExpansion `json:"supply_expansion,omitempty"`
	SupplyExpansionReceipt *string                  `json:"supply_expansion_receipt,omitempty"`
	WalletRegistration     protocolWalletPolicy     `json:"wallet_registration"`
}

func (body *protocolUpgradeBody) UnmarshalJSON(raw []byte) error {
	type plain protocolUpgradeBody
	var value plain
	if err := decodeStrict(raw, &value); err != nil {
		return err
	}
	if value.Schema == "gg.financial.protocol-upgrade.v1" {
		var fields map[string]json.RawMessage
		if json.Unmarshal(raw, &fields) != nil {
			return errProtocolUpgrade
		}
		for _, key := range []string{"previous_receipt_key", "previous_upgrade_root", "producer_work_receipt", "rule_schema", "holder_fees_receipt",
			"supply_expansion", "supply_expansion_receipt"} {
			if _, present := fields[key]; present {
				return errProtocolUpgrade
			}
		}
	} else if value.Schema == protocolRuleUpgradeBodySchema {
		if _, err := ruleUpgradeJSONFields(raw, []string{"schema", "genesis_hash", "from_committee_root", "from_version", "next_version",
			"source_commitment", "activation_height", "expires_height", "wallet_registration", "previous_upgrade_root", "previous_receipt_key", "rule_schema"},
			[]string{"holder_fees_receipt", "producer_work_receipt", "supply_expansion", "supply_expansion_receipt"}); err != nil {
			return err
		}
	}
	*body = protocolUpgradeBody(value)
	return nil
}

type protocolUpgradeOperation struct {
	Ballots  []protocolCommitteeBallot `json:"ballots"`
	Body     protocolUpgradeBody       `json:"body"`
	Consents []protocolMemberConsent   `json:"consents"`
}

type protocolUpgradePlan struct {
	Body               protocolUpgradeBody   `json:"body"`
	DecidedHeight      uint64                `json:"decided_height,string"`
	PreviousWorkAnchor *protocolWalletAnchor `json:"previous_work_anchor,omitempty"`
	ProposalRoot       string                `json:"proposal_root"`
	RegistrationHeight uint64                `json:"registration_height,string"`
	Registrations      uint64                `json:"registrations,string"`
	Schema             string                `json:"schema"`
	WalletWorkAnchor   protocolWalletAnchor  `json:"wallet_work_anchor"`
}

type protocolWalletAnchor struct {
	Height uint64 `json:"height,string"`
	Root   string `json:"root"`
}

type protocolWalletBody struct {
	Address       string `json:"address"`
	AnchorHeight  uint64 `json:"anchor_height,string"`
	AnchorRoot    string `json:"anchor_root"`
	ExpiresHeight uint64 `json:"expires_height,string"`
	Genesis       string `json:"genesis_hash"`
	Nonce         string `json:"nonce"`
	Schema        string `json:"schema"`
}

type protocolWalletOperation struct {
	Body protocolWalletBody `json:"body"`
	Work miningWorkSolution `json:"work"`
}

func protocolUpgradeRoot(body protocolUpgradeBody) string {
	domain := "GG-FINANCIAL-PROTOCOL-UPGRADE-v1\x00"
	if body.Schema == protocolRuleUpgradeBodySchema {
		domain = "GG-FINANCIAL-PROTOCOL-UPGRADE-v2\x00"
	}
	return hashHex(append([]byte(domain), canonical(body)...))
}

func protocolWalletRoot(body protocolWalletBody) string {
	return hashHex(append([]byte("GG-FINANCIAL-WALLET-REGISTRATION-v1\x00"), canonical(body)...))
}

func (policy protocolWalletPolicy) valid(genesis Genesis) bool {
	if genesis.Protocol == nil {
		return false
	}
	return policy.Schema == "gg.financial.wallet-policy.v1" && pubPattern.MatchString(policy.WorkTarget) &&
		policy.WorkTarget != DagZero && policy.MaxRegistrationsPerBlock > 0 && policy.MaxRegistrationsPerBlock <= protocolMaxOperations &&
		policy.MaxWorkHeights >= genesis.Protocol.MaxWorkHeights/2+2 && policy.MaxWorkHeights <= genesis.Protocol.MaxWorkHeights
}

func (body protocolUpgradeBody) valid(genesis Genesis, anchor string) bool {
	if !(publicFinancialProtocol(genesis) && body.Genesis == anchor && pubPattern.MatchString(body.FromCommitteeRoot) &&
		pubPattern.MatchString(body.SourceCommitment) && body.SourceCommitment != DagZero &&
		body.ActivationHeight <= dagSegmentCounterMax && body.ExpiresHeight <= dagSegmentCounterMax && body.WalletRegistration.valid(genesis)) {
		return false
	}
	if body.Schema == "gg.financial.protocol-upgrade.v1" {
		return body.FromVersion == 7 && body.NextVersion == 8 && body.PreviousReceiptKey == nil && body.PreviousUpgradeRoot == nil &&
			body.RuleSchema == nil && body.HolderFeesReceipt == nil && body.ProducerWorkReceipt == nil &&
			body.SupplyExpansion == nil && body.SupplyExpansionReceipt == nil
	}
	return body.Schema == protocolRuleUpgradeBodySchema && body.FromVersion >= 8 && body.FromVersion < dagSegmentCounterMax &&
		genesis.Protocol.Environment == "TESTNET" &&
		body.ActivationHeight > 0 && body.ExpiresHeight > 0 &&
		body.NextVersion == body.FromVersion+1 && body.PreviousReceiptKey != nil && pubPattern.MatchString(*body.PreviousReceiptKey) &&
		body.PreviousUpgradeRoot != nil && pubPattern.MatchString(*body.PreviousUpgradeRoot) &&
		supportedProtocolRule(body.RuleSchema) && validProtocolSupplyBody(body, genesis) &&
		(body.HolderFeesReceipt == nil ||
			(*body.RuleSchema != protocolHolderFeeRuleSchema && *body.HolderFeesReceipt != DagZero && pubPattern.MatchString(*body.HolderFeesReceipt))) &&
		(*body.RuleSchema != protocolProducerWorkOverlapRuleSchema || body.FromVersion >= 9) &&
		(body.ProducerWorkReceipt == nil ||
			(*body.RuleSchema != protocolProducerWorkOverlapRuleSchema && body.FromVersion >= 10 &&
				*body.ProducerWorkReceipt != DagZero && pubPattern.MatchString(*body.ProducerWorkReceipt))) &&
		(body.FromVersion == 8) == (*body.PreviousReceiptKey == DagZero)
}

func validateProtocolUpgradePlan(plan *protocolUpgradePlan, genesis Genesis, anchor string, height uint64) error {
	if plan == nil {
		return nil
	}
	if plan.Schema != "gg.financial.protocol-upgrade-state.v1" || plan.Body.Schema != "gg.financial.protocol-upgrade.v1" || !plan.Body.valid(genesis, anchor) || plan.DecidedHeight == 0 ||
		plan.DecidedHeight > height || plan.DecidedHeight > dagSegmentCounterMax-65536 ||
		plan.Body.ActivationHeight < plan.DecidedHeight+2 || plan.Body.ActivationHeight > plan.DecidedHeight+65536 ||
		plan.Body.ExpiresHeight < plan.DecidedHeight || plan.Body.ExpiresHeight > plan.DecidedHeight+65536 ||
		plan.ProposalRoot != protocolUpgradeRoot(plan.Body) || plan.RegistrationHeight > height ||
		(plan.RegistrationHeight == 0) != (plan.Registrations == 0) ||
		plan.Registrations > plan.Body.WalletRegistration.MaxRegistrationsPerBlock ||
		plan.Registrations > 0 && plan.RegistrationHeight < plan.Body.ActivationHeight {
		return errProtocolUpgrade
	}
	if plan.WalletWorkAnchor.Height > height || !pubPattern.MatchString(plan.WalletWorkAnchor.Root) {
		return errProtocolUpgrade
	}
	if prior := plan.PreviousWorkAnchor; prior != nil && (prior.Height >= plan.WalletWorkAnchor.Height || !pubPattern.MatchString(prior.Root)) {
		return errProtocolUpgrade
	}
	return nil
}

func protocolWalletsActive(state financialProtocolCommitment, height uint64) bool {
	return state.Upgrade != nil && height >= state.Upgrade.Body.ActivationHeight
}

func copyProtocolUpgradePlan(plan *protocolUpgradePlan) *protocolUpgradePlan {
	if plan == nil {
		return nil
	}
	copy := *plan
	if plan.PreviousWorkAnchor != nil {
		prior := *plan.PreviousWorkAnchor
		copy.PreviousWorkAnchor = &prior
	}
	return &copy
}

func advanceProtocolWalletAnchor(protocol *financialProtocolExecution, before State) {
	if cursor := protocol.state.RuleUpgrades; cursor != nil {
		if before.Height < 0 {
			return
		}
		height := uint64(before.Height)
		interval := cursor.WalletRegistration.MaxWorkHeights/2 + 1
		if height >= cursor.WalletWorkAnchor.Height && height-cursor.WalletWorkAnchor.Height >= interval {
			prior := cursor.WalletWorkAnchor
			cursor.PreviousWorkAnchor = &prior
			cursor.WalletWorkAnchor = protocolWalletAnchor{Height: height, Root: before.StateRoot}
		}
		return
	}
	plan := protocol.state.Upgrade
	if plan == nil || before.Height < 0 {
		return
	}
	// Wallet work is height paced independently of economic epoch changes.
	// The next anchor is a known predecessor root, never the state containing
	// this anchor. Two intervals exceed the inclusive work expiry, so the
	// previous anchor cannot be evicted while a signed body remains valid.
	height := uint64(before.Height)
	interval := plan.Body.WalletRegistration.MaxWorkHeights/2 + 1
	if height >= plan.WalletWorkAnchor.Height && height-plan.WalletWorkAnchor.Height >= interval {
		prior := plan.WalletWorkAnchor
		plan.PreviousWorkAnchor = &prior
		plan.WalletWorkAnchor = protocolWalletAnchor{Height: height, Root: before.StateRoot}
	}
}

func applyProtocolUpgrade(ctx context.Context, execution *financialDagExecution, operation protocolOperation) error {
	protocol := execution.money.Protocol
	change := operation.Upgrade
	if change != nil && change.Body.Schema == protocolRuleUpgradeBodySchema {
		return applyProtocolRuleUpgrade(ctx, execution, operation)
	}
	if change == nil || protocol == nil || protocol.state.Upgrade != nil || protocol.state.PendingCommittee != nil ||
		execution.genesis.Protocol.Environment != "TESTNET" || !change.Body.valid(execution.genesis, execution.anchor) ||
		protocol.height == 0 || protocol.height > dagSegmentCounterMax-65536 ||
		change.Body.ExpiresHeight < protocol.height || change.Body.ExpiresHeight > protocol.height+65536 ||
		change.Body.ActivationHeight < protocol.height+2 || change.Body.ActivationHeight > protocol.height+65536 ||
		change.Ballots == nil || change.Consents == nil || len(change.Ballots) > 64 || len(change.Consents) > 64 {
		return errProtocolUpgrade
	}
	committeeRoot, err := publicCommitteeRoot(protocol.state.Committee, execution.anchor)
	if err != nil || committeeRoot != change.Body.FromCommitteeRoot {
		return errProtocolUpgrade
	}
	proposal := protocolUpgradeRoot(change.Body)
	members := map[string]publicConsensusMember{}
	var total, approved uint64
	for _, member := range protocol.state.Committee.Members {
		power, ok := economicAmount(member.Power)
		if !ok || total > economicMaxUint-power {
			return errProtocolUpgrade
		}
		members[member.ValidatorKey] = member
		total += power
	}
	consents := map[string]protocolMemberConsent{}
	previous := ""
	for _, consent := range change.Consents {
		if consent.ValidatorKey <= previous {
			return errProtocolUpgrade
		}
		consents[consent.ValidatorKey] = consent
		previous = consent.ValidatorKey
	}
	previous = ""
	for _, ballot := range change.Ballots {
		member, exists := members[ballot.ValidatorKey]
		message := []byte("GG-FINANCIAL-UPGRADE-BALLOT-v1\x00" + proposal + "\x00" + ballot.ValidatorKey)
		consent, ready := consents[ballot.ValidatorKey]
		readyMessage := []byte("GG-FINANCIAL-UPGRADE-READY-v1\x00" + proposal + "\x00" + ballot.ValidatorKey)
		if !exists || ballot.ValidatorKey <= previous || !ready ||
			!protocolSignature(member.AccountKey, ballot.Signature, message) ||
			!protocolSignature(member.AccountKey, consent.AccountSignature, readyMessage) ||
			!protocolSignature(member.NodeKey, consent.NodeSignature, readyMessage) ||
			!protocolSignature(member.OwnerPeerKey, consent.OwnerSignature, readyMessage) ||
			!protocolSignature(member.ValidatorKey, consent.ValidatorSignature, readyMessage) {
			return errProtocolUpgrade
		}
		power, _ := economicAmount(member.Power)
		approved += power
		delete(consents, ballot.ValidatorKey)
		previous = ballot.ValidatorKey
	}
	if len(consents) != 0 || approved <= total/3*2+(total%3*2)/3 {
		return errors.New("GG_PROTOCOL_UPGRADE_QUORUM")
	}
	if err := chargeProtocolOperation(ctx, execution, operation); err != nil {
		return err
	}
	protocol.state.Upgrade = &protocolUpgradePlan{Body: change.Body, DecidedHeight: protocol.height,
		ProposalRoot: proposal, Schema: "gg.financial.protocol-upgrade-state.v1",
		WalletWorkAnchor: protocolWalletAnchor{Height: protocol.state.WorkAnchorHeight, Root: protocol.state.WorkAnchorRoot}}
	return nil
}

func expectedWalletRegistrationWork(execution *financialDagExecution, operation protocolOperation) (miningWorkJob, error) {
	protocol := execution.money.Protocol
	if protocol == nil || operation.Wallet == nil || !protocolWalletsActive(protocol.state, protocol.height) {
		return miningWorkJob{}, errors.New("GG_WALLET_REGISTRATION_INACTIVE")
	}
	body := operation.Wallet.Body
	policy := protocol.state.Upgrade.Body.WalletRegistration
	anchor := protocol.state.Upgrade.WalletWorkAnchor
	prior := protocol.state.Upgrade.PreviousWorkAnchor
	if cursor := protocol.state.RuleUpgrades; cursor != nil {
		policy, anchor, prior = cursor.WalletRegistration, cursor.WalletWorkAnchor, cursor.PreviousWorkAnchor
	}
	if body.AnchorHeight > dagSegmentCounterMax-policy.MaxWorkHeights {
		return miningWorkJob{}, errWalletRegistration
	}
	expires := body.AnchorHeight + policy.MaxWorkHeights
	knownAnchor := body.AnchorHeight == anchor.Height && body.AnchorRoot == anchor.Root
	if prior != nil && body.AnchorHeight == prior.Height && body.AnchorRoot == prior.Root {
		knownAnchor = true
	}
	if !knownAnchor || protocol.height > expires {
		return miningWorkJob{}, errors.New("GG_WALLET_REGISTRATION_ANCHOR_EXPIRED")
	}
	if body.Schema != "gg.financial.wallet-registration.v1" || body.Genesis != execution.anchor ||
		!financialAccountAddress(body.Address) || !pubPattern.MatchString(body.Nonce) ||
		!pubPattern.MatchString(body.AnchorRoot) || body.ExpiresHeight != expires {
		return miningWorkJob{}, errWalletRegistration
	}
	payload := struct {
		Body protocolWalletBody       `json:"body"`
		Fee  protocolFeeAuthorization `json:"fee"`
	}{body, operation.Fee}
	root := hashHex(append([]byte("GG-FINANCIAL-WALLET-WORK-v1\x00"), canonical(payload)...))
	job := miningWorkJob{Epoch: protocol.state.Economics.NextEpoch, ExpiresHeight: expires, Genesis: execution.anchor,
		JobNonce: body.Nonce, NetworkTarget: policy.WorkTarget, PayloadRoot: root, RewardAccount: body.Address,
		Schema: "gg.financial.mining-job.v1", ShareTarget: policy.WorkTarget, StateHeight: body.AnchorHeight,
		StateRoot: body.AnchorRoot, WorkerKey: body.Address}
	if !job.valid() {
		return miningWorkJob{}, errWalletRegistration
	}
	return job, nil
}

func applyProtocolWallet(ctx context.Context, execution *financialDagExecution, operation protocolOperation) error {
	protocol := execution.money.Protocol
	if protocol == nil || operation.Wallet == nil || !protocolWalletsActive(protocol.state, protocol.height) {
		return errors.New("GG_WALLET_REGISTRATION_INACTIVE")
	}
	body := operation.Wallet.Body
	// Cheap duplicate/quota/key-role checks precede wallet signatures and work.
	if !financialAccountAddress(body.Address) {
		return errWalletRegistration
	}
	if _, exists, err := execution.money.Tree.get(ctx, body.Address); err != nil {
		return err
	} else if exists {
		return errors.New("GG_WALLET_ALREADY_REGISTERED")
	}
	reserved, err := protocolAccountIsReserved(ctx, protocol, body.Address)
	if err != nil || reserved || execution.money.Tree.root.link.Count >= execution.money.Tree.rules.MaxAccounts {
		return errWalletRegistration
	}
	plan := protocol.state.Upgrade
	policy := plan.Body.WalletRegistration
	registrationHeight, registrations := &plan.RegistrationHeight, &plan.Registrations
	if cursor := protocol.state.RuleUpgrades; cursor != nil {
		policy = cursor.WalletRegistration
		registrationHeight, registrations = &cursor.RegistrationHeight, &cursor.Registrations
	}
	count := uint64(0)
	if *registrationHeight == protocol.height {
		count = *registrations
	}
	if count >= policy.MaxRegistrationsPerBlock {
		return errors.New("GG_WALLET_REGISTRATION_BLOCK_LIMIT")
	}
	fee := operation.Fee.Body
	if fee.Schema != "gg.financial.protocol-fee.v1" || fee.ChainID != execution.genesis.ChainID || fee.Genesis != execution.anchor ||
		fee.Sender != body.Address || fee.Nonce != 0 || fee.MaxFee != "0" || fee.Operation != protocolWalletRoot(body) {
		return errWalletRegistration
	}
	job, err := expectedWalletRegistrationWork(execution, operation)
	if err != nil {
		return err
	}
	share, err := verifyMiningWork(job, operation.Wallet.Work, protocol.height)
	if err != nil || !share.networkWork {
		return errWalletRegistration
	}
	if !protocolSignature(body.Address, operation.Fee.Signature, protocolFeeMessage(fee)) {
		return errWalletRegistration
	}
	// Registration consumes nonce zero but no tokens. Existing accounts are
	// grandfathered by their authenticated presence, without invented records.
	tree, err := execution.money.Tree.set(ctx, Account{Address: body.Address, Balance: "0", Nonce: 1})
	if err != nil {
		return err
	}
	execution.money.Tree = &tree
	*registrationHeight = protocol.height
	*registrations = count + 1
	return nil
}

type protocolWalletPolicyView struct {
	Active           bool                  `json:"active"`
	Epoch            uint64                `json:"epoch,string"`
	Genesis          string                `json:"genesis_hash"`
	Height           int64                 `json:"height"`
	Policy           *protocolWalletPolicy `json:"policy,omitempty"`
	RegisteredNonce  string                `json:"registered_nonce"`
	RuleUpgrades     *protocolRuleUpgrades `json:"rule_upgrades,omitempty"`
	Schema           string                `json:"schema"`
	StateRoot        string                `json:"state_root"`
	TokenFee         string                `json:"token_fee_atomic"`
	Upgrade          *protocolUpgradePlan  `json:"upgrade,omitempty"`
	Version          string                `json:"version"`
	WorkAnchorHeight uint64                `json:"work_anchor_height,string"`
	WorkAnchorRoot   string                `json:"work_anchor_root"`
}

func walletPolicyView(state State, genesis Genesis) (protocolWalletPolicyView, error) {
	if !publicFinancialProtocol(genesis) || state.Protocol == nil || state.Height < 0 {
		return protocolWalletPolicyView{}, errFinancialProtocol
	}
	view := protocolWalletPolicyView{Active: protocolWalletsActive(*state.Protocol, uint64(state.Height)), Epoch: state.Protocol.Economics.NextEpoch,
		Genesis: state.GenesisHash, Height: state.Height, RegisteredNonce: "1", Schema: "gg.financial.wallet-policy-view.v1",
		StateRoot: state.StateRoot, TokenFee: "0", Upgrade: copyProtocolUpgradePlan(state.Protocol.Upgrade), Version: "7",
		RuleUpgrades:     copyProtocolRuleUpgrades(state.Protocol.RuleUpgrades),
		WorkAnchorHeight: state.Protocol.WorkAnchorHeight, WorkAnchorRoot: state.Protocol.WorkAnchorRoot}
	if view.Active {
		view.Version = "8"
		policy := state.Protocol.Upgrade.Body.WalletRegistration
		if cursor := state.Protocol.RuleUpgrades; cursor != nil {
			view.Version = strconv.FormatUint(cursor.Version, 10)
			policy = cursor.WalletRegistration
		}
		view.Policy = &policy
	}
	return view, nil
}
