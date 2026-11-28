package main

import (
	"context"
	"strconv"
)

const protocolHolderFeeClaimSchema = "gg.financial.holder-fee-claim.v1"
const protocolHolderFeeReceiptSchema = "gg.financial.operation-receipt.v3"
const protocolHolderFeeCredited = "HOLDER_FEE_CREDITED"

type protocolHolderFeeClaim struct {
	Amount string `json:"amount_atomic"`
	Schema string `json:"schema"`
}

func protocolHolderClaimRoot(body protocolHolderFeeClaim) string {
	return hashHex(append([]byte("GG-FINANCIAL-HOLDER-FEE-CLAIM-v1\x00"), canonical(body)...))
}

// Callers execute on a cloned candidate. The entitlement at entry bounds
// the claim even if this operation's fee also earns a fractional reward.
func applyProtocolHolderClaim(ctx context.Context, execution *financialDagExecution, operation protocolOperation) error {
	claim := operation.HolderClaim
	protocol := execution.money.Protocol
	if claim == nil || claim.Schema != protocolHolderFeeClaimSchema || protocol.state.HolderFees == nil ||
		!boundProtocolHolderFees(protocol.state) {
		return errFinancialProtocol
	}
	amount, valid := economicAmount(claim.Amount)
	if !valid || amount == 0 {
		return errFinancialProtocol
	}
	address := operation.Fee.Body.Sender
	wallet, exists, err := execution.money.Tree.get(ctx, address)
	if err != nil || !exists {
		return errFinancialProtocol
	}
	principal, valid := economicAmount(wallet.Balance)
	if !valid {
		return errFinancialProtocol
	}
	old, _, err := protocol.holderWallets.get(ctx, address)
	if err != nil {
		return err
	}
	before, err := holderFeePosition(old, protocol.state.HolderFees, principal)
	if err != nil || amount > before.Accrued {
		return errFinancialProtocol
	}

	// The normal fee authorization binds this amount, sender, genesis, and
	// the exact nonce. The account pays the ordinary network fee separately.
	if err = chargeProtocolOperation(ctx, execution, operation); err != nil {
		return err
	}
	wallet, exists, err = execution.money.Tree.get(ctx, address)
	if err != nil || !exists {
		return errFinancialProtocol
	}
	principal, valid = economicAmount(wallet.Balance)
	if !valid || amount > execution.money.Tree.rules.limit()-principal {
		return errFinancialProtocol
	}
	raw, _, err := protocol.holderWallets.get(ctx, address)
	if err != nil {
		return err
	}
	after, err := holderFeePosition(raw, protocol.state.HolderFees, principal)
	if err != nil || amount > after.Accrued {
		return errFinancialProtocol
	}
	distribution := *protocol.state.HolderFees
	if amount > distribution.Reserve-distribution.Undistributed {
		return errFinancialProtocol
	}
	distribution.Reserve -= amount
	after.Accrued -= amount
	wallet.Balance = strconv.FormatUint(principal+amount, 10)
	next, err := execution.money.Tree.set(ctx, wallet)
	if err != nil {
		return err
	}
	positions, err := protocol.holderWallets.set(ctx, address, canonical(after))
	if err != nil {
		return err
	}
	protocol.holderWallets = positions
	protocol.state.HolderFees = &distribution
	execution.money.Tree = &next
	execution.money.AccountRoot = next.root.link.Hash
	return nil
}

func validHolderCreditReceipt(receipt protocolOperationReceipt, state State, key string) bool {
	_, feeOK := economicAmount(receipt.Fee)
	amount, amountOK := economicAmount(receipt.Credit)
	return feeOK && amountOK && amount > 0 && receipt.RuleUpgrade == nil &&
		receipt.Kind == protocolHolderFeeCredited && state.Protocol != nil && state.Protocol.HolderFees != nil &&
		boundProtocolHolderFees(*state.Protocol) && state.Height >= 0 && receipt.Height > 0 &&
		receipt.Height <= uint64(state.Height) && receipt.Nonce < economicMaxUint &&
		financialAccountAddress(receipt.Sender) && pubPattern.MatchString(receipt.Authorization) &&
		protocolOperationReceiptKey(receipt.Sender, receipt.Nonce) == key &&
		protocolHolderClaimRoot(protocolHolderFeeClaim{Amount: receipt.Credit, Schema: protocolHolderFeeClaimSchema}) == receipt.Operation
}
