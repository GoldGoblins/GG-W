package main

import (
	"context"
	"strconv"
)

const protocolSupplyExpansionRuleSchema = "gg.financial.testnet-supply-expansion.v1"

// A complete decision, including allocations, must fit the rule receipt's 4 KiB limit.
const protocolSupplyExpansionMaxAllocations = 16

// The proposed limit and the issuances are one signed monetary change.
type protocolSupplyExpansion struct {
	Allocations []economicCredit `json:"allocations"`
	MaxSupply   string           `json:"max_supply_atomic"`
}

func validProtocolSupplyBody(body protocolUpgradeBody, genesis Genesis) bool {
	if *body.RuleSchema == protocolSupplyExpansionRuleSchema {
		if body.SupplyExpansion == nil || body.SupplyExpansionReceipt != nil {
			return false
		}
		// Reserve room for the entire allocation even if the legacy cap is
		// reached through ordinary rewards before the activation height.
		_, _, err := body.SupplyExpansion.issuance(genesis, financialMaximumSupply(genesis))
		return err == nil
	}
	return body.SupplyExpansion == nil && (body.SupplyExpansionReceipt == nil ||
		body.FromVersion >= 9 && *body.SupplyExpansionReceipt != DagZero && pubPattern.MatchString(*body.SupplyExpansionReceipt))
}

func validProtocolSupplyTransition(cursor *protocolRuleUpgrades, body protocolUpgradeBody) bool {
	return exactRuleReceipt(body.SupplyExpansionReceipt, cursor.SupplyExpansionReceipt) &&
		(*body.RuleSchema != protocolSupplyExpansionRuleSchema ||
			cursor.SupplyExpansionReceipt == "" && body.WalletRegistration == cursor.WalletRegistration)
}

func protocolMaximumSupply(genesis Genesis, rules *protocolRuleUpgrades) uint64 {
	if rules != nil && rules.SupplyExpansionReceipt != "" && genesis.Protocol != nil && genesis.Protocol.Environment == "TESTNET" {
		maximum, valid := economicAmount(rules.MaxSupply)
		if valid && maximum > financialMaximumSupply(genesis) {
			return maximum
		}
	}
	return financialMaximumSupply(genesis)
}

func (proposal protocolSupplyExpansion) issuance(genesis Genesis, issued uint64) (uint64, uint64, error) {
	maxSupply, valid := economicAmount(proposal.MaxSupply)
	if !publicFinancialProtocol(genesis) || genesis.Protocol.Environment != "TESTNET" ||
		!valid || maxSupply <= financialMaximumSupply(genesis) || issued > maxSupply ||
		len(proposal.Allocations) == 0 || len(proposal.Allocations) > protocolSupplyExpansionMaxAllocations {
		return 0, 0, errProtocolUpgrade
	}
	remaining := maxSupply - issued
	previous := ""
	for _, credit := range proposal.Allocations {
		amount, valid := economicAmount(credit.Amount)
		if !valid || amount == 0 || amount > remaining || !financialAccountAddress(credit.Address) ||
			credit.Address <= previous || financialReservedAccountKey(genesis, credit.Address) {
			return 0, 0, errProtocolUpgrade
		}
		remaining -= amount
		previous = credit.Address
	}
	return maxSupply, maxSupply - remaining, nil
}

// The caller supplies an already agreed monetary change. Work on a private
// copy so a failed credit leaves the certified account tree and supply intact.
func applyProtocolSupplyExpansion(ctx context.Context, genesis Genesis, before financialMoneyState, proposal protocolSupplyExpansion) (financialMoneyState, error) {
	if before.Protocol == nil || before.Tree == nil || before.Tree.rules.certifiedMaxTotal != 0 {
		return before, errProtocolUpgrade
	}
	issued, valid := economicAmount(before.Protocol.state.Economics.Issued)
	if !valid || issued < financialInitialSupply(genesis) || issued > before.Tree.rules.limit() {
		return before, errProtocolUpgrade
	}
	maximum, nextIssued, err := proposal.issuance(genesis, issued)
	if err != nil {
		return before, err
	}
	protocol := before.Protocol.clone()
	tree := *before.Tree
	tree.rules.certifiedMaxTotal = maximum
	tree.checked, err = checkFinancialAccountRules(tree.rules)
	if err != nil || tree.checked.hash != tree.rulesHash {
		return before, errProtocolUpgrade
	}
	tree, err = protocolCreditAccounts(ctx, tree, proposal.Allocations, protocol)
	if err != nil {
		return before, err
	}
	protocol.state.Economics.Issued = strconv.FormatUint(nextIssued, 10)
	after := before
	after.Tree, after.Protocol, after.AccountRoot = &tree, protocol, tree.root.link.Hash
	return after, nil
}
