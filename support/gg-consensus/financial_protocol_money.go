package main

// Account transitions and economic epochs compose in one immutable money view.
// The existing synchronous selected-original store publishes their roots and
// metadata together; proposal checks never write balances or issuance.
import (
	"bytes"
	"context"
	"strconv"
)

func financialMaximumSupply(genesis Genesis) uint64 {
	if publicFinancialProtocol(genesis) {
		value, ok := economicAmount(genesis.Protocol.Economics.MaxSupply)
		if ok {
			return value
		}
		return 0
	}
	return Supply
}

func financialInitialSupply(genesis Genesis) uint64 {
	if publicFinancialProtocol(genesis) {
		value, ok := economicAmount(genesis.Protocol.Economics.InitialSupply)
		if ok {
			return value
		}
		return 0
	}
	return Supply
}

func protocolAccountIsReserved(ctx context.Context, protocol *financialProtocolExecution, address string) (bool, error) {
	if protocol == nil {
		return false, errFinancialProtocol
	}
	raw, exists, err := protocol.roles.get(ctx, address)
	if err != nil || !exists {
		return exists, err
	}
	var role protocolReservedRole
	if decodeStrict(raw, &role) != nil || !bytes.Equal(raw, canonical(role)) || role.Schema != "gg.financial.reserved-role.v1" {
		return false, errFinancialProtocol
	}
	return role.Role != "GOVERNANCE", nil
}

func protocolEnsureRewardAccounts(ctx context.Context, tree financialAccountTree, genesis Genesis) (financialAccountTree, error) {
	addresses := protocolSortedRewardAddresses(genesis)
	for _, member := range genesis.Protocol.Committee.Members {
		addresses = append(addresses, member.AccountKey)
	}
	for _, address := range addresses {
		_, exists, err := tree.get(ctx, address)
		if err != nil {
			return tree, err
		}
		if !exists {
			if tree.root.link.Count >= tree.rules.MaxAccounts {
				return tree, errFinancialAccount
			}
			tree, err = tree.set(ctx, Account{Address: address, Balance: "0"})
			if err != nil {
				return tree, err
			}
		}
	}
	return tree, nil
}

func validateProtocolMoney(money financialMoneyState, genesis Genesis, anchor string) error {
	if !publicFinancialProtocol(genesis) || money.Protocol == nil || money.Tree == nil {
		return errFinancialProtocol
	}
	p := money.Protocol
	state := p.commitment()
	if err := validateProtocolUpgradePlan(state.Upgrade, genesis, anchor, p.height); err != nil {
		return err
	}
	// Commitment validation also runs while the selected store mutex is held.
	// Keep it structural: registry reads belong to the explicit transition and
	// precommit boundaries, where lazy immutable readers can acquire that mutex.
	if err := validateProtocolRuleUpgrades(state.RuleUpgrades, state.Upgrade, genesis, anchor, p.height); err != nil {
		return err
	}
	if state.RuleUpgrades != nil && state.RuleUpgrades.Pending != nil && state.PendingCommittee != nil {
		return errProtocolUpgrade
	}
	rules, err := economicRulesHash(genesis.Protocol.Economics, anchor)
	if err != nil || state.Schema != "gg.financial.protocol-state.v1" || state.Economics.Schema != "gg.financial.economic-state.v1" || state.Economics.RulesHash != rules ||
		!protocolMoneyConservesSupply(state, genesis, money.Tree.root.link.Total) || !validHolderPositionRegistry(state, genesis, anchor) ||
		!state.validPreviousProducerWork(genesis, p.height) ||
		!state.Committee.valid() || len(state.Committee.Members) > 64 || !pubPattern.MatchString(state.LastSettlement) || !pubPattern.MatchString(state.WorkAnchorRoot) ||
		state.WorkAnchorHeight > dagSegmentCounterMax || state.WorkBlocks > dagSegmentCounterMax || !pubPattern.MatchString(state.WorkTarget) ||
		state.WorkTarget < genesis.Protocol.MinWorkTarget || state.WorkTarget > genesis.Protocol.MaxWorkTarget || state.Settlements != p.rewards.root.link.Count ||
		p.producers.root.link.Count < uint64(len(genesis.Protocol.InitialProducers)) || state.WorkBlocks < p.work.root.link.Count {
		return errFinancialProtocol
	}
	for _, row := range []struct {
		tree      protocolRegistryTree
		namespace string
	}{{p.producers, "producers"}, {p.roles, "roles"}, {p.work, "epoch_work"}, {p.rewards, "rewards"}, {p.operations, "operations"}} {
		expected, err := protocolRegistryRulesFor(genesis, anchor, row.namespace)
		if err != nil || row.tree.rules != expected || row.tree.rulesHash != expected.hash() || !validProtocolRegistryLink(row.tree.root.link, expected, expected.hash()) {
			return errFinancialProtocol
		}
	}
	if state.PendingCommittee != nil {
		pending := state.PendingCommittee
		planned, err := planCommitteeChange(state.Committee, pending.Next, anchor, pending.DecidedHeight, genesis.Protocol.MaxCommitteeChangeBPS)
		if err != nil || !bytes.Equal(canonical(planned), canonical(*pending)) {
			return errFinancialProtocol
		}
	}
	return nil
}

func protocolTransferWithFee(ctx context.Context, tree financialAccountTree, envelope Envelope, fee uint64, protocols ...*financialProtocolExecution) (financialAccountTree, string, error) {
	if len(protocols) > 1 {
		return tree, "", errFinancialProtocol
	}
	body := envelope.Body
	from, exists, err := tree.get(ctx, body.Sender)
	if err != nil {
		return tree, "", err
	}
	if !exists {
		return tree, "REJECTED_FUNDS", nil
	}
	if from.Nonce != body.Nonce {
		return tree, "REJECTED_NONCE", nil
	}
	if from.Nonce == economicMaxUint {
		return tree, "REJECTED_NONCE_EXHAUSTED", nil
	}
	if body.MaxFee == nil {
		return tree, "", errFinancialProtocol
	}
	maximum, ok := economicAmount(*body.MaxFee)
	if !ok {
		return tree, "", errFinancialProtocol
	}
	if maximum < fee {
		return tree, "REJECTED_FEE_LIMIT", nil
	}
	amount, ok := economicAmount(body.Amount)
	if !ok || amount == 0 {
		return tree, "", errFinancialProtocol
	}
	available, ok := economicAmount(from.Balance)
	if !ok || amount > available || fee > available-amount {
		return tree, "REJECTED_FUNDS", nil
	}
	if len(protocols) == 1 && protocols[0] != nil && protocolWalletsActive(protocols[0].state, protocols[0].height) {
		if _, exists, err := tree.get(ctx, body.Recipient); err != nil {
			return tree, "", err
		} else if !exists {
			return tree, "REJECTED_UNREGISTERED_RECIPIENT", nil
		}
	}
	updated, outcome, err := tree.transfer(ctx, body.Sender, body.Recipient, amount+fee, body.Nonce)
	if err != nil || outcome != "APPLIED" {
		return tree, outcome, err
	}
	if fee > 0 {
		recipient, exists, err := updated.get(ctx, body.Recipient)
		if err != nil || !exists {
			return tree, "", errFinancialAccount
		}
		balance, valid := economicAmount(recipient.Balance)
		if !valid || balance < fee {
			return tree, "", errFinancialAccount
		}
		recipient.Balance = strconv.FormatUint(balance-fee, 10)
		updated, err = updated.set(ctx, recipient)
		if err != nil {
			return tree, "", err
		}
	}
	before, _ := economicAmount(tree.root.link.Total)
	after, _ := economicAmount(updated.root.link.Total)
	if fee > before || after != before-fee {
		return tree, "", errFinancialAccount
	}
	return updated, "APPLIED", nil
}

func executeFinancialProtocolMoney(ctx context.Context, genesis Genesis, anchor string, money financialMoneyState, binding financialExecutionContext, inputs [][]byte) (financialMoneyResult, error) {
	return executeFinancialProtocolMoneyWithDecoded(ctx, genesis, anchor, money, binding, inputs, nil)
}

func executeFinancialProtocolMoneyWithDecoded(ctx context.Context, genesis Genesis, anchor string, money financialMoneyState, binding financialExecutionContext, inputs [][]byte, decoded *financialDecodedPayments) (financialMoneyResult, error) {
	if !binding.valid(anchor) || validateFinancialMoney(money, genesis, anchor) != nil {
		return financialMoneyResult{}, errFinancialProtocol
	}
	envelopes, err := financialEnvelopesWithDecoded(ctx, inputs, genesis, anchor, decoded)
	if err != nil {
		return financialMoneyResult{}, err
	}
	next := *money.Tree
	protocol := money.Protocol.clone()
	contextHash := financialContextHash(binding)
	batch := newProtocolMoneyBatch(next)
	// These exact envelope addresses passed prime-order validation above.
	// General-account genesis has no alternate legacy address list.
	if generalFinancialAccounts(genesis) && len(genesis.Accounts) == 0 {
		batch.lookup = next.getWithCheckedAddress
	}
	batch.requireRegisteredRecipients = protocolWalletsActive(protocol.state, protocol.height)
	result := financialMoneyResult{Receipts: make([]financialReceipt, 0, len(inputs))}
	result.Summary = financialSummary{AccountRootBefore: money.AccountRoot, ContextHash: contextHash, Fees: "0", InputHash: financialInputHash(contextHash, inputs), Schema: "gg.financial.summary.v3", Transactions: len(inputs)}
	feeTotal := uint64(0)
	feePot, _ := economicAmount(protocol.state.FeePot)
	reserved := map[string]bool{}
	for index, envelope := range envelopes {
		if err := ctx.Err(); err != nil {
			return financialMoneyResult{}, err
		}
		roleConflict := false
		for _, address := range []string{envelope.Body.Sender, envelope.Body.Recipient} {
			blocked, known := reserved[address]
			if !known {
				blocked, err = protocolAccountIsReserved(ctx, protocol, address)
				if err != nil {
					return financialMoneyResult{}, err
				}
				reserved[address] = blocked
			}
			if blocked {
				roleConflict = true
			}
		}
		fee, err := economicMinimumFee(genesis.Protocol.Economics, uint64(len(inputs[index])))
		if err != nil {
			return financialMoneyResult{}, err
		}
		outcome := "REJECTED_OPERATIONAL_KEY"
		if !roleConflict {
			outcome, err = batch.apply(ctx, envelope, fee)
			if err != nil {
				return financialMoneyResult{}, err
			}
		}
		charged := uint64(0)
		if outcome == "APPLIED" {
			if fee > economicMaxUint-feeTotal || fee > economicMaxUint-feePot {
				return financialMoneyResult{}, errFinancialProtocol
			}
			feeTotal += fee
			feePot += fee
			charged = fee
			result.Summary.Applied++
		} else {
			result.Summary.Rejected++
		}
		result.Receipts = append(result.Receipts, financialReceipt{ContextHash: contextHash, Fee: strconv.FormatUint(charged, 10), Index: index, Outcome: outcome, Schema: "gg.financial.receipt.v3", TransactionID: financialIntentID(inputs[index])})
	}
	next, err = batch.finish(ctx)
	if err != nil {
		return financialMoneyResult{}, err
	}
	if batch.fees != feeTotal {
		return financialMoneyResult{}, errFinancialProtocol
	}
	protocol.state, err = bookProtocolFees(protocol.state, feeTotal, money.Tree.root.link.Total)
	if err != nil {
		return financialMoneyResult{}, err
	}
	if err = protocol.accrueBatchHolders(ctx, batch); err != nil {
		return financialMoneyResult{}, err
	}
	result.Money = financialMoneyState{AccountRoot: next.root.link.Hash, GenesisHash: anchor, Protocol: protocol, Tree: &next}
	if validateFinancialMoney(result.Money, genesis, anchor) != nil {
		return financialMoneyResult{}, errFinancialProtocol
	}
	result.Summary.Fees = strconv.FormatUint(feeTotal, 10)
	result.volume = batch.volume
	result.Summary.AccountRootAfter = next.root.link.Hash
	result.Summary.ReceiptsRoot = sealFinancialReceiptRoot(result.Summary, financialReceiptTreeRoot(result.Receipts))
	return result, ctx.Err()
}

func protocolCreditAccounts(ctx context.Context, tree financialAccountTree, credits []economicCredit, protocol *financialProtocolExecution) (financialAccountTree, error) {
	previous := ""
	for _, credit := range credits {
		if err := ctx.Err(); err != nil {
			return tree, err
		}
		amount, valid := economicAmount(credit.Amount)
		if !valid || amount == 0 || !financialAccountAddress(credit.Address) || credit.Address <= previous {
			return tree, errFinancialProtocol
		}
		account, exists, err := tree.get(ctx, credit.Address)
		if err != nil {
			return tree, err
		}
		// Registration/genesis reserve the reward account before it can accrue
		// work. Closing an epoch cannot discover a new account-limit failure.
		if !exists {
			return tree, errFinancialProtocol
		}
		balance, valid := economicAmount(account.Balance)
		if !valid || amount > tree.rules.limit()-balance {
			return tree, errFinancialAccount
		}
		if err = protocol.accrueHolder(ctx, credit.Address, balance); err != nil {
			return tree, err
		}
		account.Balance = strconv.FormatUint(balance+amount, 10)
		tree, err = tree.set(ctx, account)
		if err != nil {
			return tree, err
		}
		previous = credit.Address
	}
	return tree, nil
}

func advanceFinancialProtocol(ctx context.Context, genesis Genesis, anchor string, money financialMoneyState, before State, whenNs int64) (financialMoneyState, error) {
	if !publicFinancialProtocol(genesis) || whenNs == 0 {
		return money, nil
	}
	if whenNs < 0 || before.Height < 0 || before.Height >= int64(dagSegmentCounterMax) || validateFinancialMoney(money, genesis, anchor) != nil {
		return money, errFinancialProtocol
	}
	advanced := money
	advanced.Protocol = money.Protocol.clone()
	advanced.Protocol.state.TimeNs = strconv.FormatInt(whenNs, 10)
	if err := advanceProtocolHeight(ctx, &advanced, before); err != nil {
		return money, err
	}
	protocol, next := advanced.Protocol, *advanced.Tree
	epoch, err := economicEpochAt(genesis.Protocol.Economics, uint64(genesis.GenesisTime), uint64(whenNs/1000000000))
	if err != nil {
		return money, err
	}
	if epoch < protocol.state.Economics.NextEpoch {
		return money, errFinancialProtocol
	}
	if epoch > protocol.state.Economics.NextEpoch {
		old := money.Protocol.state
		protocol.state.PreviousProducerWork = nil
		// Only a rule already active in the predecessor can carry its job
		// into the immediately following epoch.
		if old.RuleUpgrades != nil && old.RuleUpgrades.ProducerWorkReceipt != "" && epoch-1 == old.Economics.NextEpoch {
			protocol.state.PreviousProducerWork = &protocolPreviousProducerWork{
				Epoch: old.Economics.NextEpoch, AnchorHeight: old.WorkAnchorHeight,
				AnchorRoot: old.WorkAnchorRoot, Target: old.WorkTarget,
			}
		}
		weights, err := protocol.weights(ctx, genesis.Protocol.MaxEpochParticipants)
		if err != nil {
			return money, err
		}
		fees, valid := economicAmount(protocol.state.FeePot)
		if !valid {
			return money, errFinancialProtocol
		}
		carriedFees := uint64(0)
		if len(weights) == 0 {
			carriedFees, fees = fees, 0
		}
		maximum := protocolMaximumSupply(genesis, protocol.state.RuleUpgrades)
		settled, err := settleEconomicEpochAtCap(genesis.Protocol.Economics, anchor, protocol.state.Economics, protocol.state.Economics.NextEpoch, epoch, fees, weights, maximum)
		if err != nil {
			return money, err
		}
		next, err = protocolCreditAccounts(ctx, next, settled.Credits, protocol)
		if err != nil {
			return money, err
		}
		if protocol.state.Settlements >= 1<<32 {
			return money, errFinancialProtocol
		}
		receipt := protocolRewardReceipt{BeforeIssued: protocol.state.Economics.Issued, ClosedThrough: epoch - 1, Credits: settled.Credits,
			CreditsCount: len(settled.Credits), CreditsRoot: protocolCreditRoot(settled.Credits),
			Epoch: protocol.state.Economics.NextEpoch, Fees: settled.Fees, Genesis: anchor, Index: protocol.state.Settlements + 1, Minted: settled.Minted,
			NextIssued: settled.Next.Issued, Schema: "gg.financial.reward-receipt.v1", WorkRoot: protocol.work.root.link}
		identifier := protocolRewardReceiptID(receipt)
		protocol.rewards, err = protocol.rewards.set(ctx, protocolRewardKey(receipt.Index), []byte(identifier))
		if err != nil {
			return money, err
		}
		protocol.pendingRewards[identifier] = receipt
		target, err := protocolRetarget(protocol.state.WorkTarget, protocol.state.WorkBlocks, *genesis.Protocol)
		if err != nil {
			return money, err
		}
		protocol.state.Economics = settled.Next
		// Inactive epochs issue nothing. Registration/governance fees await
		// an epoch with selected network work instead of halting settlement.
		protocol.state.Economics.NextEpoch = epoch
		protocol.state.FeePot = strconv.FormatUint(carriedFees, 10)
		protocol.state.LastSettlement = identifier
		protocol.state.Settlements++
		protocol.state.WorkBlocks = 0
		protocol.state.WorkTarget = target
		protocol.state.WorkAnchorHeight, protocol.state.WorkAnchorRoot = uint64(before.Height), before.StateRoot
		protocol.work, err = newProtocolRegistry(protocol.work.rules)
		if err != nil {
			return money, err
		}
	}
	if !protocol.state.validPreviousProducerWork(genesis, protocol.height) {
		protocol.state.PreviousProducerWork = nil
	}
	advanceFinancialClockAnchors(protocol, genesis, before)
	result := money
	result.Tree = &next
	result.AccountRoot = next.root.link.Hash
	result.Protocol = protocol
	if err = validateFinancialMoney(result, genesis, anchor); err != nil {
		return money, err
	}
	if err = validateProtocolRuleUpgradeRegistry(ctx, result.Protocol, genesis, anchor); err != nil {
		return money, err
	}
	return result, nil
}

func (state financialProtocolCommitment) validPreviousProducerWork(genesis Genesis, height uint64) bool {
	prior := state.PreviousProducerWork
	if prior == nil {
		return true
	}
	if state.RuleUpgrades == nil || state.RuleUpgrades.ProducerWorkReceipt == "" ||
		state.Economics.NextEpoch == 0 || prior.Epoch != state.Economics.NextEpoch-1 ||
		prior.AnchorHeight > height || height-prior.AnchorHeight > genesis.Protocol.MaxWorkHeights ||
		!pubPattern.MatchString(prior.AnchorRoot) || !pubPattern.MatchString(prior.Target) ||
		prior.Target < genesis.Protocol.MinWorkTarget || prior.Target > genesis.Protocol.MaxWorkTarget {
		return false
	}
	when, valid := dagDecimalNs(state.TimeNs)
	const nsPerSecond = 1_000_000_000
	start := genesis.GenesisTime * nsPerSecond
	period := genesis.Protocol.Economics.EpochSeconds
	if !valid || when < start || period == 0 {
		return false
	}
	elapsed := uint64(when - start)
	seconds := elapsed / nsPerSecond
	if seconds/period != state.Economics.NextEpoch {
		return false
	}
	grace := uint64(5 * nsPerSecond)
	if period < 10 {
		grace = period * (nsPerSecond / 2)
	}
	offsetSeconds := seconds % period
	return offsetSeconds < 5 && offsetSeconds*nsPerSecond+elapsed%nsPerSecond < grace
}

func advanceFinancialClockAnchors(protocol *financialProtocolExecution, genesis Genesis, before State) {
	if protocol.height > protocol.state.WorkAnchorHeight+genesis.Protocol.MaxWorkHeights/2 {
		protocol.state.WorkAnchorHeight, protocol.state.WorkAnchorRoot = uint64(before.Height), before.StateRoot
	}
	advanceProtocolWalletAnchor(protocol, before)
}

// Deterministic height effects are shared by the certified advance and the
// private CheckTx projection. Clock, epoch rewards and work pacing stay in the
// certified advance; no mempool result becomes a certified state.
func advanceProtocolHeight(ctx context.Context, money *financialMoneyState, before State) error {
	protocol := money.Protocol
	if protocol == nil || before.Height < 0 || before.Height >= int64(dagSegmentCounterMax) || protocol.height != uint64(before.Height) {
		return errFinancialProtocol
	}
	protocol.height++
	if err := activateProtocolRuleUpgrade(ctx, money, before); err != nil {
		return err
	}
	protocol = money.Protocol
	if !protocol.state.validPreviousProducerWork(protocol.genesis, protocol.height) {
		protocol.state.PreviousProducerWork = nil
	}
	if pending := protocol.state.PendingCommittee; pending != nil && protocol.height >= pending.EffectiveHeight {
		if protocol.height != pending.EffectiveHeight {
			return errFinancialProtocol
		}
		protocol.state.Committee = pending.Next
		protocol.state.PendingCommittee = nil
	}
	return nil
}

func advanceFinancialExecution(ctx context.Context, execution *financialDagExecution, before State, whenNs int64) (*financialDagExecution, error) {
	if !execution.source.hasProtocol() {
		return execution, nil
	}
	derived, err := financialNativeState(before, execution, before.Height)
	if err != nil || derived.StateRoot != before.StateRoot {
		return nil, errFinancialProtocol
	}
	return advanceBoundFinancialExecution(ctx, execution, before, whenNs)
}

// The previous replay step already derived and checked this exact state from
// this execution. Only that local replay loop can reuse the binding; inputs
// from live execution, an archive or a peer retain the full check above.
func advanceBoundFinancialExecution(ctx context.Context, execution *financialDagExecution, before State, whenNs int64) (*financialDagExecution, error) {
	if !execution.source.hasProtocol() {
		return execution, nil
	}
	money, err := advanceFinancialProtocol(ctx, execution.genesis, execution.anchor, execution.money, before, whenNs)
	if err != nil {
		return nil, err
	}
	updated := execution.clone()
	updated.money = money
	return updated, nil
}
