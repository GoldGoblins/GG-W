package main

import (
	"bytes"
	"context"
	"math/big"
	"sort"
)

const holderFeeNamespace = "holder_fees"
const holderFeePositionSchema = "gg.financial.holder-fee-position.v1"

type protocolHolderFeePosition struct {
	Accrued  uint64 `json:"accrued_atomic,string"`
	Fraction string `json:"fraction"`
	Index    string `json:"index"`
	Schema   string `json:"schema"`
}

func holderFeeInteger(value string, maxDigits, maxBits int) (*big.Int, bool) {
	if len(value) == 0 || len(value) > maxDigits {
		return nil, false
	}
	item, ok := new(big.Int).SetString(value, 10)
	if !ok || item.Sign() < 0 || item.BitLen() > maxBits || item.String() != value {
		return nil, false
	}
	return item, true
}

func holderFeePosition(raw []byte, share *protocolHolderFeeDistribution, principal uint64) (protocolHolderFeePosition, error) {
	position := protocolHolderFeePosition{Index: "0", Fraction: "0", Schema: holderFeePositionSchema}
	if share == nil {
		return position, errFinancialProtocol
	}
	if raw != nil && (decodeStrict(raw, &position) != nil || !bytes.Equal(canonical(position), raw)) {
		return position, errFinancialProtocol
	}
	index, ok := share.parsedIndex()
	cursor, cursorOK := holderFeeInteger(position.Index, 97, 320)
	fraction, fractionOK := holderFeeInteger(position.Fraction, 39, holderFeeIndexScale)
	if !ok || !cursorOK || !fractionOK || position.Schema != holderFeePositionSchema || cursor.Cmp(index) > 0 ||
		position.Accrued > share.Reserve-share.Undistributed {
		return position, errFinancialProtocol
	}
	var balance, unit, amount, tail big.Int
	cursor.Sub(index, cursor)
	cursor.Mul(cursor, balance.SetUint64(principal))
	cursor.Add(cursor, fraction)
	unit.Lsh(unit.SetUint64(1), holderFeeIndexScale)
	amount.QuoRem(cursor, &unit, &tail)
	if !amount.IsUint64() || amount.Uint64() > share.Reserve-share.Undistributed-position.Accrued {
		return position, errFinancialProtocol
	}
	position.Index = share.Index
	position.Fraction = tail.String()
	position.Accrued += amount.Uint64()
	return position, nil
}

func (p *financialProtocolExecution) openHolderFeePositions(anchor string) error {
	rules, err := protocolRegistryRulesFor(p.genesis, anchor, holderFeeNamespace)
	if err != nil {
		return err
	}
	tree, err := newProtocolRegistry(rules)
	if err != nil {
		return err
	}
	p.holderWallets = tree
	p.state.HolderFees = &protocolHolderFeeDistribution{Index: "0", Positions: tree.root.link}
	return nil
}

func (p *financialProtocolExecution) accrueHolder(ctx context.Context, address string, principal uint64) error {
	if p.state.HolderFees == nil {
		return nil
	}
	raw, _, err := p.holderWallets.get(ctx, address)
	if err != nil {
		return err
	}
	position, err := holderFeePosition(raw, p.state.HolderFees, principal)
	if err != nil {
		return err
	}
	next := canonical(position)
	if bytes.Equal(next, raw) {
		return nil
	}
	p.holderWallets, err = p.holderWallets.set(ctx, address, next)
	return err
}

func (p *financialProtocolExecution) accrueBatchHolders(ctx context.Context, batch *protocolMoneyBatch) error {
	if p.state.HolderFees == nil {
		return nil
	}
	touched := make([]string, 0, len(batch.rows))
	for address, row := range batch.rows {
		if row.dirty {
			touched = append(touched, address)
		}
	}
	sort.Strings(touched)
	for _, address := range touched {
		if err := p.accrueHolder(ctx, address, batch.rows[address].originalBalance); err != nil {
			return err
		}
	}
	return nil
}

func validHolderPositionRegistry(state financialProtocolCommitment, genesis Genesis, anchor string) bool {
	if state.HolderFees == nil {
		return true
	}
	rules, err := protocolRegistryRulesFor(genesis, anchor, holderFeeNamespace)
	return err == nil && validProtocolRegistryLink(state.HolderFees.Positions, rules, rules.hash())
}
