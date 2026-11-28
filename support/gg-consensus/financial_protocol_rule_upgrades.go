package main

// Successive upgrades select compiled known rules. Decisions reuse the
// immutable operations registry; neither signatures nor a growing history
// array enter the current state. Legacy v1 wallet activation stays intact.
import (
	"bytes"
	"context"
	"encoding/json"
)

const protocolRuleUpgradeBodySchema = "gg.financial.protocol-upgrade.v2"
const protocolRuleUpgradeDecisionSchema = "gg.financial.rule-upgrade-decision.v1"
const protocolRuleUpgradesSchema = "gg.financial.protocol-rule-upgrades.v1"
const protocolWalletRuleSchema = "gg.financial.wallet-policy.v1"
const protocolHolderFeeRuleSchema = "gg.financial.wallet-fee-sharing.v1"
const protocolProducerWorkOverlapRuleSchema = "gg.financial.producer-work-overlap.v1"

func supportedProtocolRule(kind *string) bool {
	return kind != nil && (*kind == protocolWalletRuleSchema || *kind == protocolHolderFeeRuleSchema ||
		*kind == protocolProducerWorkOverlapRuleSchema || *kind == protocolSupplyExpansionRuleSchema)
}

func exactRuleReceipt(value *string, expected string) bool {
	if value == nil {
		return expected == ""
	}
	return *value == expected && expected != ""
}

func validProducerWorkRuleTransition(cursor *protocolRuleUpgrades, body protocolUpgradeBody) bool {
	return exactRuleReceipt(body.ProducerWorkReceipt, cursor.ProducerWorkReceipt) &&
		(*body.RuleSchema != protocolProducerWorkOverlapRuleSchema ||
			cursor.ProducerWorkReceipt == "" && body.WalletRegistration == cursor.WalletRegistration)
}

func boundProtocolHolderFees(state financialProtocolCommitment) bool {
	authorized := state.RuleUpgrades != nil && state.RuleUpgrades.HolderFeesReceipt != ""
	return authorized == (state.HolderFees != nil)
}

const protocolRuleUpgradeBallotDomain = "GG-FINANCIAL-UPGRADE-BALLOT-v2\x00"
const protocolRuleUpgradeReadyDomain = "GG-FINANCIAL-UPGRADE-READY-v2\x00"

type protocolRuleUpgradeDecision struct {
	Body          protocolUpgradeBody `json:"body"`
	DecidedHeight uint64              `json:"decided_height,string"`
	ProposalRoot  string              `json:"proposal_root"`
	Schema        string              `json:"schema"`
}

type protocolRuleUpgradePending struct {
	Decision   protocolRuleUpgradeDecision `json:"decision"`
	ReceiptKey string                      `json:"receipt_key"`
}

type protocolRuleUpgrades struct {
	ActiveReceiptKey       string                      `json:"active_receipt_key"`
	ActiveRoot             string                      `json:"active_root"`
	HeadReceiptKey         string                      `json:"head_receipt_key"`
	HeadRoot               string                      `json:"head_root"`
	HolderFeesReceipt      string                      `json:"holder_fees_receipt,omitempty"`
	MaxSupply              string                      `json:"max_supply_atomic,omitempty"`
	Pending                *protocolRuleUpgradePending `json:"pending,omitempty"`
	PreviousWorkAnchor     *protocolWalletAnchor       `json:"previous_work_anchor,omitempty"`
	ProducerWorkReceipt    string                      `json:"producer_work_receipt,omitempty"`
	RegistrationHeight     uint64                      `json:"registration_height,string"`
	Registrations          uint64                      `json:"registrations,string"`
	Schema                 string                      `json:"schema"`
	SupplyExpansionReceipt string                      `json:"supply_expansion_receipt,omitempty"`
	Version                uint64                      `json:"version,string"`
	WalletRegistration     protocolWalletPolicy        `json:"wallet_registration"`
	WalletWorkAnchor       protocolWalletAnchor        `json:"wallet_work_anchor"`
}

func ruleUpgradeJSONFields(raw []byte, required, optional []string) (map[string]json.RawMessage, error) {
	var fields map[string]json.RawMessage
	if json.Unmarshal(raw, &fields) != nil || fields == nil {
		return nil, errProtocolUpgrade
	}
	allowed := map[string]bool{}
	for _, key := range required {
		value, present := fields[key]
		if !present || bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
			return nil, errProtocolUpgrade
		}
		allowed[key] = true
	}
	for _, key := range optional {
		allowed[key] = true
	}
	for key, value := range fields {
		if !allowed[key] || bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
			return nil, errProtocolUpgrade
		}
	}
	return fields, nil
}

func (decision *protocolRuleUpgradeDecision) UnmarshalJSON(raw []byte) error {
	if _, err := ruleUpgradeJSONFields(raw, []string{"schema", "body", "decided_height", "proposal_root"}, nil); err != nil {
		return err
	}
	type plain protocolRuleUpgradeDecision
	var value plain
	if err := decodeStrict(raw, &value); err != nil {
		return err
	}
	*decision = protocolRuleUpgradeDecision(value)
	return nil
}

func (cursor *protocolRuleUpgrades) UnmarshalJSON(raw []byte) error {
	fields, err := ruleUpgradeJSONFields(raw, []string{"schema", "version", "active_root", "active_receipt_key", "head_root", "head_receipt_key",
		"wallet_registration", "wallet_work_anchor", "registration_height", "registrations"},
		[]string{"pending", "previous_work_anchor", "holder_fees_receipt", "producer_work_receipt", "max_supply_atomic", "supply_expansion_receipt"})
	if err != nil {
		return err
	}
	for _, name := range []string{"wallet_work_anchor", "previous_work_anchor"} {
		if anchor, present := fields[name]; present {
			if _, err = ruleUpgradeJSONFields(anchor, []string{"height", "root"}, nil); err != nil {
				return err
			}
		}
	}
	if pending, present := fields["pending"]; present {
		if _, err = ruleUpgradeJSONFields(pending, []string{"decision", "receipt_key"}, nil); err != nil {
			return err
		}
	}
	type plain protocolRuleUpgrades
	var value plain
	if err = decodeStrict(raw, &value); err != nil {
		return err
	}
	if _, present := fields["producer_work_receipt"]; present && value.ProducerWorkReceipt == "" {
		return errProtocolUpgrade
	}
	if _, present := fields["max_supply_atomic"]; present && value.MaxSupply == "" {
		return errProtocolUpgrade
	}
	if _, present := fields["supply_expansion_receipt"]; present && value.SupplyExpansionReceipt == "" {
		return errProtocolUpgrade
	}
	*cursor = protocolRuleUpgrades(value)
	return nil
}

func (state *financialProtocolCommitment) UnmarshalJSON(raw []byte) error {
	type plain financialProtocolCommitment
	var value plain
	if err := decodeStrict(raw, &value); err != nil {
		return err
	}
	var fields map[string]json.RawMessage
	if json.Unmarshal(raw, &fields) != nil {
		return errProtocolUpgrade
	}
	if cursor, present := fields["rule_upgrades"]; present && bytes.Equal(bytes.TrimSpace(cursor), []byte("null")) {
		return errProtocolUpgrade
	}
	if share, present := fields["holder_fees"]; present {
		if _, err := ruleUpgradeJSONFields(share, []string{"index", "reserve_atomic", "undistributed_atomic", "fee_carry", "positions"}, nil); err != nil {
			return err
		}
	}
	if prior, present := fields["previous_producer_work"]; present {
		if _, err := ruleUpgradeJSONFields(prior, []string{"epoch", "anchor_height", "anchor_root", "target"}, nil); err != nil {
			return err
		}
	}
	*state = financialProtocolCommitment(value)
	return nil
}

func copyProtocolUpgradeBody(body protocolUpgradeBody) protocolUpgradeBody {
	if body.HolderFeesReceipt != nil {
		value := *body.HolderFeesReceipt
		body.HolderFeesReceipt = &value
	}
	if body.PreviousReceiptKey != nil {
		value := *body.PreviousReceiptKey
		body.PreviousReceiptKey = &value
	}
	if body.PreviousUpgradeRoot != nil {
		value := *body.PreviousUpgradeRoot
		body.PreviousUpgradeRoot = &value
	}
	if body.ProducerWorkReceipt != nil {
		value := *body.ProducerWorkReceipt
		body.ProducerWorkReceipt = &value
	}
	if body.RuleSchema != nil {
		value := *body.RuleSchema
		body.RuleSchema = &value
	}
	if body.SupplyExpansion != nil {
		expansion := *body.SupplyExpansion
		expansion.Allocations = append([]economicCredit(nil), expansion.Allocations...)
		body.SupplyExpansion = &expansion
	}
	if body.SupplyExpansionReceipt != nil {
		receipt := *body.SupplyExpansionReceipt
		body.SupplyExpansionReceipt = &receipt
	}
	return body
}

func copyProtocolRuleUpgrades(cursor *protocolRuleUpgrades) *protocolRuleUpgrades {
	if cursor == nil {
		return nil
	}
	copy := *cursor
	if cursor.Pending != nil {
		pending := *cursor.Pending
		pending.Decision.Body = copyProtocolUpgradeBody(pending.Decision.Body)
		copy.Pending = &pending
	}
	if cursor.PreviousWorkAnchor != nil {
		prior := *cursor.PreviousWorkAnchor
		copy.PreviousWorkAnchor = &prior
	}
	return &copy
}

func validProtocolRuleUpgradeDecision(decision protocolRuleUpgradeDecision, genesis Genesis, anchor string, height uint64) bool {
	body := decision.Body
	return decision.Schema == protocolRuleUpgradeDecisionSchema && body.Schema == protocolRuleUpgradeBodySchema &&
		body.valid(genesis, anchor) && genesis.Protocol.Environment == "TESTNET" &&
		decision.DecidedHeight > 0 && decision.DecidedHeight <= height && decision.DecidedHeight <= dagSegmentCounterMax-65536 &&
		body.ActivationHeight >= decision.DecidedHeight+2 && body.ActivationHeight <= decision.DecidedHeight+65536 &&
		body.ExpiresHeight >= decision.DecidedHeight && body.ExpiresHeight <= decision.DecidedHeight+65536 &&
		decision.ProposalRoot == protocolUpgradeRoot(body)
}

func validateProtocolRuleUpgrades(cursor *protocolRuleUpgrades, legacy *protocolUpgradePlan, genesis Genesis, anchor string, height uint64) error {
	if cursor == nil {
		return nil
	}
	if legacy == nil || validateProtocolUpgradePlan(legacy, genesis, anchor, height) != nil ||
		height < legacy.Body.ActivationHeight || cursor.Schema != protocolRuleUpgradesSchema || cursor.Version < 8 || cursor.Version > dagSegmentCounterMax ||
		!cursor.WalletRegistration.valid(genesis) || !pubPattern.MatchString(cursor.ActiveRoot) || !pubPattern.MatchString(cursor.ActiveReceiptKey) ||
		!pubPattern.MatchString(cursor.HeadRoot) || !pubPattern.MatchString(cursor.HeadReceiptKey) ||
		cursor.ActiveRoot == DagZero || cursor.HeadRoot == DagZero ||
		cursor.WalletWorkAnchor.Height > height || !pubPattern.MatchString(cursor.WalletWorkAnchor.Root) ||
		cursor.RegistrationHeight > height || (cursor.RegistrationHeight == 0) != (cursor.Registrations == 0) ||
		cursor.Registrations > cursor.WalletRegistration.MaxRegistrationsPerBlock ||
		cursor.Registrations > 0 && cursor.RegistrationHeight < legacy.Body.ActivationHeight {
		return errProtocolUpgrade
	}
	if prior := cursor.PreviousWorkAnchor; prior != nil && (prior.Height >= cursor.WalletWorkAnchor.Height || !pubPattern.MatchString(prior.Root)) {
		return errProtocolUpgrade
	}
	if cursor.HolderFeesReceipt != "" && (cursor.Version < 9 || cursor.HolderFeesReceipt == DagZero || !pubPattern.MatchString(cursor.HolderFeesReceipt)) {
		return errProtocolUpgrade
	}
	if cursor.ProducerWorkReceipt != "" && (cursor.Version < 10 || cursor.ProducerWorkReceipt == DagZero || !pubPattern.MatchString(cursor.ProducerWorkReceipt)) {
		return errProtocolUpgrade
	}
	if (cursor.SupplyExpansionReceipt == "") != (cursor.MaxSupply == "") || cursor.SupplyExpansionReceipt != "" &&
		(cursor.Version < 9 || cursor.SupplyExpansionReceipt == DagZero || !pubPattern.MatchString(cursor.SupplyExpansionReceipt) ||
			protocolMaximumSupply(genesis, cursor) <= financialMaximumSupply(genesis)) {
		return errProtocolUpgrade
	}
	if cursor.Version == 8 {
		if cursor.ActiveRoot != legacy.ProposalRoot || cursor.ActiveReceiptKey != DagZero || cursor.WalletRegistration != legacy.Body.WalletRegistration {
			return errProtocolUpgrade
		}
	} else if cursor.ActiveReceiptKey == DagZero {
		return errProtocolUpgrade
	}
	if pending := cursor.Pending; pending != nil {
		decision := pending.Decision
		body := decision.Body
		if !validProtocolRuleUpgradeDecision(decision, genesis, anchor, height) || body.FromVersion != cursor.Version || !exactRuleReceipt(body.HolderFeesReceipt, cursor.HolderFeesReceipt) ||
			!validProducerWorkRuleTransition(cursor, body) || !validProtocolSupplyTransition(cursor, body) ||
			*body.PreviousUpgradeRoot != cursor.ActiveRoot || *body.PreviousReceiptKey != cursor.ActiveReceiptKey ||
			height >= body.ActivationHeight || !pubPattern.MatchString(pending.ReceiptKey) || pending.ReceiptKey == DagZero || pending.ReceiptKey == cursor.ActiveReceiptKey ||
			cursor.HeadRoot != decision.ProposalRoot || cursor.HeadReceiptKey != pending.ReceiptKey {
			return errProtocolUpgrade
		}
	} else if cursor.Version == 8 || cursor.HeadRoot != cursor.ActiveRoot || cursor.HeadReceiptKey != cursor.ActiveReceiptKey {
		// A version-8 cursor exists only after an admitted first v2 decision.
		return errProtocolUpgrade
	}
	return nil
}

func (protocol *financialProtocolExecution) ruleUpgradeReceipt(ctx context.Context, key string, genesis Genesis, anchor string) (protocolOperationReceipt, error) {
	raw, exists, err := protocol.operations.get(ctx, key)
	var receipt protocolOperationReceipt
	state := State{GenesisHash: anchor, Height: int64(protocol.height), Protocol: &protocol.state}
	if err != nil || !exists || len(raw) > 4096 || decodeStrict(raw, &receipt) != nil || !bytes.Equal(raw, canonical(receipt)) ||
		receipt.Schema != "gg.financial.operation-receipt.v2" || !validProtocolOperationReceipt(receipt, state, key, genesis) {
		return receipt, errProtocolUpgrade
	}
	return receipt, nil
}

func (protocol *financialProtocolExecution) validateRulePredecessor(ctx context.Context, decision protocolRuleUpgradeDecision, genesis Genesis, anchor string) error {
	body := decision.Body
	if body.FromVersion == 8 {
		legacy := protocol.state.Upgrade
		if legacy == nil || *body.PreviousUpgradeRoot != legacy.ProposalRoot || *body.PreviousReceiptKey != DagZero ||
			legacy.Body.ActivationHeight > decision.DecidedHeight {
			return errProtocolUpgrade
		}
		return nil
	}
	previous, err := protocol.ruleUpgradeReceipt(ctx, *body.PreviousReceiptKey, genesis, anchor)
	if err != nil || previous.RuleUpgrade == nil || previous.RuleUpgrade.ProposalRoot != *body.PreviousUpgradeRoot ||
		previous.RuleUpgrade.Body.NextVersion != body.FromVersion || previous.RuleUpgrade.Body.ActivationHeight > decision.DecidedHeight ||
		previous.Height >= decision.DecidedHeight {
		return errProtocolUpgrade
	}
	prior := previous.RuleUpgrade.Body
	var producerWorkReceipt string
	if *prior.RuleSchema == protocolProducerWorkOverlapRuleSchema {
		producerWorkReceipt = *body.PreviousReceiptKey
	} else if prior.ProducerWorkReceipt != nil {
		producerWorkReceipt = *prior.ProducerWorkReceipt
	}
	if !exactRuleReceipt(body.ProducerWorkReceipt, producerWorkReceipt) ||
		*body.RuleSchema == protocolProducerWorkOverlapRuleSchema && body.WalletRegistration != prior.WalletRegistration {
		return errProtocolUpgrade
	}
	supplyReceipt := prior.SupplyExpansionReceipt
	if *prior.RuleSchema == protocolSupplyExpansionRuleSchema {
		supplyReceipt = body.PreviousReceiptKey
	}
	supply := ""
	if supplyReceipt != nil {
		supply = *supplyReceipt
	}
	if !exactRuleReceipt(body.SupplyExpansionReceipt, supply) ||
		*body.RuleSchema == protocolSupplyExpansionRuleSchema && body.WalletRegistration != prior.WalletRegistration {
		return errProtocolUpgrade
	}
	return nil
}

// Only the current/pending decision and its immediate predecessor are read.
// Earlier receipts remain authenticated leaves, while full original replay
// independently reconstructs every transition and exact stored registry node.
func validateProtocolRuleUpgradeRegistry(ctx context.Context, protocol *financialProtocolExecution, genesis Genesis, anchor string) error {
	if protocol == nil {
		return errFinancialProtocol
	}
	cursor := protocol.state.RuleUpgrades
	if cursor != nil && cursor.Pending != nil && protocol.state.PendingCommittee != nil {
		return errProtocolUpgrade
	}
	if !boundProtocolHolderFees(protocol.state) {
		return errProtocolUpgrade
	}
	if err := validateProtocolRuleUpgrades(cursor, protocol.state.Upgrade, genesis, anchor, protocol.height); err != nil || cursor == nil {
		return err
	}
	if cursor.HolderFeesReceipt != "" {
		receipt, err := protocol.ruleUpgradeReceipt(ctx, cursor.HolderFeesReceipt, genesis, anchor)
		if err != nil || receipt.RuleUpgrade == nil {
			return errProtocolUpgrade
		}
		body := receipt.RuleUpgrade.Body
		if body.RuleSchema == nil || *body.RuleSchema != protocolHolderFeeRuleSchema ||
			body.NextVersion > cursor.Version || body.ActivationHeight > protocol.height ||
			protocol.validateRulePredecessor(ctx, *receipt.RuleUpgrade, genesis, anchor) != nil {
			return errProtocolUpgrade
		}
	}
	if cursor.ProducerWorkReceipt != "" {
		receipt, err := protocol.ruleUpgradeReceipt(ctx, cursor.ProducerWorkReceipt, genesis, anchor)
		if err != nil || receipt.RuleUpgrade == nil {
			return errProtocolUpgrade
		}
		decision := receipt.RuleUpgrade
		if *decision.Body.RuleSchema != protocolProducerWorkOverlapRuleSchema ||
			decision.Body.NextVersion > cursor.Version || decision.Body.ActivationHeight > protocol.height ||
			protocol.validateRulePredecessor(ctx, *decision, genesis, anchor) != nil {
			return errProtocolUpgrade
		}
	}
	if cursor.SupplyExpansionReceipt != "" {
		receipt, err := protocol.ruleUpgradeReceipt(ctx, cursor.SupplyExpansionReceipt, genesis, anchor)
		if err != nil || receipt.RuleUpgrade == nil {
			return errProtocolUpgrade
		}
		decision := receipt.RuleUpgrade
		if *decision.Body.RuleSchema != protocolSupplyExpansionRuleSchema || decision.Body.SupplyExpansion == nil ||
			decision.Body.SupplyExpansion.MaxSupply != cursor.MaxSupply || decision.Body.NextVersion > cursor.Version ||
			decision.Body.ActivationHeight > protocol.height ||
			protocol.validateRulePredecessor(ctx, *decision, genesis, anchor) != nil {
			return errProtocolUpgrade
		}
	}
	activeHeight := protocol.state.Upgrade.Body.ActivationHeight
	if cursor.Version > 8 {
		receipt, err := protocol.ruleUpgradeReceipt(ctx, cursor.ActiveReceiptKey, genesis, anchor)
		if err != nil || receipt.RuleUpgrade == nil {
			return errProtocolUpgrade
		}
		decision := receipt.RuleUpgrade
		if decision.ProposalRoot != cursor.ActiveRoot || decision.Body.NextVersion != cursor.Version || decision.Body.ActivationHeight > protocol.height ||
			decision.Body.WalletRegistration != cursor.WalletRegistration || protocol.validateRulePredecessor(ctx, *decision, genesis, anchor) != nil {
			return errProtocolUpgrade
		}
		activeHeight = decision.Body.ActivationHeight
		rule := *decision.Body.RuleSchema
		if rule == protocolHolderFeeRuleSchema && cursor.HolderFeesReceipt != cursor.ActiveReceiptKey ||
			rule != protocolHolderFeeRuleSchema && !exactRuleReceipt(decision.Body.HolderFeesReceipt, cursor.HolderFeesReceipt) ||
			rule == protocolProducerWorkOverlapRuleSchema && cursor.ProducerWorkReceipt != cursor.ActiveReceiptKey ||
			rule != protocolProducerWorkOverlapRuleSchema && !exactRuleReceipt(decision.Body.ProducerWorkReceipt, cursor.ProducerWorkReceipt) ||
			rule == protocolSupplyExpansionRuleSchema && cursor.SupplyExpansionReceipt != cursor.ActiveReceiptKey ||
			rule != protocolSupplyExpansionRuleSchema && !exactRuleReceipt(decision.Body.SupplyExpansionReceipt, cursor.SupplyExpansionReceipt) {
			return errProtocolUpgrade
		}
		if rule == protocolWalletRuleSchema &&
			(cursor.WalletWorkAnchor.Height < activeHeight-1 || cursor.Registrations > 0 && cursor.RegistrationHeight < activeHeight) {
			return errProtocolUpgrade
		}
	}
	if pending := cursor.Pending; pending != nil {
		receipt, err := protocol.ruleUpgradeReceipt(ctx, pending.ReceiptKey, genesis, anchor)
		if err != nil || receipt.RuleUpgrade == nil || !bytes.Equal(canonical(receipt.RuleUpgrade), canonical(pending.Decision)) ||
			pending.Decision.DecidedHeight < activeHeight || protocol.validateRulePredecessor(ctx, pending.Decision, genesis, anchor) != nil {
			return errProtocolUpgrade
		}
	}
	return nil
}

func initialProtocolRuleUpgrades(legacy *protocolUpgradePlan) *protocolRuleUpgrades {
	cursor := &protocolRuleUpgrades{ActiveReceiptKey: DagZero, ActiveRoot: legacy.ProposalRoot, HeadReceiptKey: DagZero,
		HeadRoot: legacy.ProposalRoot, RegistrationHeight: legacy.RegistrationHeight, Registrations: legacy.Registrations,
		Schema: protocolRuleUpgradesSchema, Version: 8, WalletRegistration: legacy.Body.WalletRegistration, WalletWorkAnchor: legacy.WalletWorkAnchor}
	if legacy.PreviousWorkAnchor != nil {
		prior := *legacy.PreviousWorkAnchor
		cursor.PreviousWorkAnchor = &prior
	}
	return cursor
}

func applyProtocolRuleUpgrade(ctx context.Context, execution *financialDagExecution, operation protocolOperation) error {
	protocol := execution.money.Protocol
	change := operation.Upgrade
	if protocol == nil || change == nil || change.Body.Schema != protocolRuleUpgradeBodySchema ||
		protocol.state.PendingCommittee != nil || protocol.state.Upgrade == nil || !protocolWalletsActive(protocol.state, protocol.height) ||
		execution.genesis.Protocol.Environment != "TESTNET" || !change.Body.valid(execution.genesis, execution.anchor) ||
		protocol.height == 0 || protocol.height > dagSegmentCounterMax-65536 ||
		change.Body.ExpiresHeight < protocol.height || change.Body.ExpiresHeight > protocol.height+65536 ||
		change.Body.ActivationHeight < protocol.height+2 || change.Body.ActivationHeight > protocol.height+65536 ||
		change.Ballots == nil || change.Consents == nil || len(change.Ballots) > 64 || len(change.Consents) > 64 {
		return errProtocolUpgrade
	}
	cursor := copyProtocolRuleUpgrades(protocol.state.RuleUpgrades)
	if cursor == nil {
		cursor = initialProtocolRuleUpgrades(protocol.state.Upgrade)
	}
	if cursor.Pending != nil || change.Body.FromVersion != cursor.Version || *change.Body.PreviousUpgradeRoot != cursor.ActiveRoot ||
		*change.Body.PreviousReceiptKey != cursor.ActiveReceiptKey {
		return errProtocolUpgrade
	}
	if !exactRuleReceipt(change.Body.HolderFeesReceipt, cursor.HolderFeesReceipt) || !validProducerWorkRuleTransition(cursor, change.Body) ||
		!validProtocolSupplyTransition(cursor, change.Body) ||
		*change.Body.RuleSchema == protocolHolderFeeRuleSchema &&
			(cursor.HolderFeesReceipt != "" || protocol.state.HolderFees != nil ||
				cursor.WalletRegistration != change.Body.WalletRegistration || execution.genesis.Protocol.Economics.TreasuryBPS != 0) {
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
		consent, ready := consents[ballot.ValidatorKey]
		message := []byte(protocolRuleUpgradeBallotDomain + proposal + "\x00" + ballot.ValidatorKey)
		readyMessage := []byte(protocolRuleUpgradeReadyDomain + proposal + "\x00" + ballot.ValidatorKey)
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
		return errProtocolUpgrade
	}
	if expansion := change.Body.SupplyExpansion; expansion != nil {
		for _, credit := range expansion.Allocations {
			if _, exists, err := execution.money.Tree.get(ctx, credit.Address); err != nil || !exists {
				return errProtocolUpgrade
			}
		}
	}
	if err := chargeProtocolOperation(ctx, execution, operation); err != nil {
		return err
	}
	decision := protocolRuleUpgradeDecision{Body: copyProtocolUpgradeBody(change.Body), DecidedHeight: protocol.height,
		ProposalRoot: proposal, Schema: protocolRuleUpgradeDecisionSchema}
	key := protocolOperationReceiptKey(operation.Fee.Body.Sender, operation.Fee.Body.Nonce)
	cursor.Pending = &protocolRuleUpgradePending{Decision: decision, ReceiptKey: key}
	cursor.HeadRoot, cursor.HeadReceiptKey = proposal, key
	protocol.state.RuleUpgrades = cursor
	return nil
}

func activateProtocolRuleUpgrade(ctx context.Context, money *financialMoneyState, before State) error {
	protocol := money.Protocol
	cursor := protocol.state.RuleUpgrades
	if cursor == nil || cursor.Pending == nil {
		return nil
	}
	pending := cursor.Pending
	if protocol.height < pending.Decision.Body.ActivationHeight {
		return nil
	}
	body := pending.Decision.Body
	if protocol.height != body.ActivationHeight || !supportedProtocolRule(body.RuleSchema) ||
		!validProducerWorkRuleTransition(cursor, body) || !validProtocolSupplyTransition(cursor, body) ||
		before.Height < 0 || !pubPattern.MatchString(before.StateRoot) {
		return errProtocolUpgrade
	}
	if body.SupplyExpansion != nil {
		expanded, err := applyProtocolSupplyExpansion(ctx, protocol.genesis, *money, *body.SupplyExpansion)
		if err != nil {
			return err
		}
		*money = expanded
		protocol = money.Protocol
		cursor = protocol.state.RuleUpgrades
		cursor.MaxSupply = body.SupplyExpansion.MaxSupply
		cursor.SupplyExpansionReceipt = pending.ReceiptKey
	}
	cursor.Version = body.NextVersion
	cursor.ActiveRoot, cursor.ActiveReceiptKey = pending.Decision.ProposalRoot, pending.ReceiptKey
	switch *body.RuleSchema {
	case protocolHolderFeeRuleSchema:
		if cursor.HolderFeesReceipt != "" || protocol.state.HolderFees != nil ||
			cursor.WalletRegistration != body.WalletRegistration {
			return errProtocolUpgrade
		}
		cursor.HolderFeesReceipt = pending.ReceiptKey
		if err := protocol.openHolderFeePositions(before.GenesisHash); err != nil {
			return err
		}
	case protocolProducerWorkOverlapRuleSchema:
		cursor.ProducerWorkReceipt = pending.ReceiptKey
	case protocolWalletRuleSchema:
		cursor.WalletRegistration = body.WalletRegistration
		cursor.WalletWorkAnchor = protocolWalletAnchor{Height: uint64(before.Height), Root: before.StateRoot}
		cursor.PreviousWorkAnchor = nil
		cursor.RegistrationHeight, cursor.Registrations = 0, 0
	}
	cursor.Pending = nil
	return nil
}
