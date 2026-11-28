package main

import (
	"math/big"
	"strconv"
)

const holderFeeIndexScale = 128

// A nil distribution serializes identically to every pre-upgrade commitment.
// The pending governance authorization is intentionally not in this stage.
type protocolHolderFeeDistribution struct {
	FeeCarry      uint8                `json:"fee_carry"`
	Index         string               `json:"index"`
	Positions     protocolRegistryLink `json:"positions"`
	Reserve       uint64               `json:"reserve_atomic,string"`
	Undistributed uint64               `json:"undistributed_atomic,string"`
}

func (share protocolHolderFeeDistribution) parsedIndex() (*big.Int, bool) {
	if len(share.Index) == 0 || len(share.Index) > 97 || share.FeeCarry > 9 || share.Undistributed > share.Reserve {
		return nil, false
	}
	n, ok := new(big.Int).SetString(share.Index, 10)
	return n, ok && n.Sign() >= 0 && n.BitLen() <= 320 && n.String() == share.Index
}

// The opening account root authenticates the total weighting balance.
// This only allocates fees. Minted epoch rewards use the existing path.
func bookProtocolFees(state financialProtocolCommitment, fee uint64, openingTotal string) (financialProtocolCommitment, error) {
	pot, ok := economicAmount(state.FeePot)
	if !ok {
		return state, errFinancialProtocol
	}
	miner := fee
	if state.HolderFees != nil {
		share := *state.HolderFees
		index, validIndex := share.parsedIndex()
		balance, validBalance := economicAmount(openingTotal)
		if !validIndex || !validBalance {
			return state, errFinancialProtocol
		}
		carry := uint64(share.FeeCarry) + fee%10
		portion := fee/10 + carry/10
		if portion > economicMaxUint-share.Reserve {
			return state, errFinancialProtocol
		}
		miner -= portion
		share.FeeCarry = uint8(carry % 10)
		share.Reserve += portion
		share.Undistributed += portion
		if balance > 0 && share.Undistributed > 0 {
			var increment, divisor big.Int
			increment.Lsh(increment.SetUint64(share.Undistributed), holderFeeIndexScale)
			index.Add(index, increment.Quo(&increment, divisor.SetUint64(balance)))
			if index.BitLen() > 320 {
				return state, errFinancialProtocol
			}
			share.Index = index.String()
			share.Undistributed = 0
		}
		state.HolderFees = &share
	}
	if pot > economicMaxUint-miner {
		return state, errFinancialProtocol
	}
	state.FeePot = strconv.FormatUint(pot+miner, 10)
	return state, nil
}

func protocolMoneyConservesSupply(state financialProtocolCommitment, genesis Genesis, total string) bool {
	issued, issuedOK := economicAmount(state.Economics.Issued)
	pot, potOK := economicAmount(state.FeePot)
	balances, balancesOK := economicAmount(total)
	if !issuedOK || !potOK || !balancesOK || issued < financialInitialSupply(genesis) || issued > protocolMaximumSupply(genesis, state.RuleUpgrades) || pot > issued {
		return false
	}
	reserve := uint64(0)
	if state.HolderFees != nil {
		if _, ok := state.HolderFees.parsedIndex(); !ok {
			return false
		}
		reserve = state.HolderFees.Reserve
	}
	return reserve <= issued-pot && balances == issued-pot-reserve
}
