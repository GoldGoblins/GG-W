package main

import (
	"context"
	"sort"
	"strings"
	"testing"
)

func TestTestnetSupplyExpansionPreservesAccountProofRules(t *testing.T) {
	execution, _, _ := publicProtocolFixture(t)
	before := execution.money
	proposal := protocolSupplyExpansion{MaxSupply: "100000000000000"}
	for _, member := range execution.genesis.Protocol.Committee.Members {
		proposal.Allocations = append(proposal.Allocations, economicCredit{member.AccountKey, "1000000000000"})
	}
	payer := publicFixtureAddress(publicFixtureKey("payer"))
	proposal.Allocations = append(proposal.Allocations, economicCredit{payer, "1000000000000"})
	sort.Slice(proposal.Allocations, func(i, j int) bool { return proposal.Allocations[i].Address < proposal.Allocations[j].Address })

	ctx := context.Background()
	after, err := applyProtocolSupplyExpansion(ctx, execution.genesis, before, proposal)
	if err != nil {
		t.Fatal(err)
	}
	if after.Protocol.state.Economics.Issued != "6000000000000" || after.Tree.root.link.Total != "6000000000000" ||
		after.Tree.rules.limit() != 100000000000000 || before.Tree.root.link.Total != "1000000000000" ||
		before.Protocol.state.Economics.Issued != "1000000000000" {
		t.Fatal("unexpected supply or mutation of the preceding state")
	}
	if before.Tree.rulesHash != after.Tree.rules.hash() || !validFinancialAccountLink(before.Tree.root.link, after.Tree.rules, after.Tree.rulesHash) ||
		validFinancialAccountLink(after.Tree.root.link, before.Tree.rules, before.Tree.rulesHash) ||
		!validFinancialAccountLink(after.Tree.root.link, after.Tree.rules, after.Tree.rulesHash) {
		t.Fatal("account links do not enforce the cap at their own certified state")
	}
	for _, credit := range proposal.Allocations {
		old, found, err := before.Tree.get(ctx, credit.Address)
		if err != nil || !found {
			t.Fatal("fixture credit account unavailable", err)
		}
		next, found, err := after.Tree.get(ctx, credit.Address)
		if err != nil || !found || old.Nonce != next.Nonce {
			t.Fatal("credit changed account identity or nonce", err)
		}
		a, _ := economicAmount(old.Balance)
		b, _ := economicAmount(next.Balance)
		if b-a != 1000000000000 {
			t.Fatal("incorrect credit")
		}
	}
	if _, err = applyProtocolSupplyExpansion(ctx, execution.genesis, after, proposal); err == nil {
		t.Fatal("supply expansion replay accepted")
	}
}

func TestTestnetSupplyExpansionRejectsInvalidAndUnfundableChanges(t *testing.T) {
	execution, _, _ := publicProtocolFixture(t)
	before := execution.money
	payer := publicFixtureAddress(publicFixtureKey("payer"))
	other := strings.Repeat("f", 64)
	for _, tc := range []struct {
		name, cap string
		credits   []economicCredit
	}{
		{"unchanged cap", "2000000000000", []economicCredit{{payer, "1"}}},
		{"over cap", "2000000000001", []economicCredit{{payer, "1000000000002"}}},
		{"duplicate", "100000000000000", []economicCredit{{payer, "1"}, {payer, "1"}}},
		{"unregistered", "100000000000000", []economicCredit{{payer, "123"}, {other, "456"}}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			after, err := applyProtocolSupplyExpansion(context.Background(), execution.genesis, before, protocolSupplyExpansion{MaxSupply: tc.cap, Allocations: tc.credits})
			if err == nil || after.AccountRoot != before.AccountRoot || after.Protocol != before.Protocol || after.Tree != before.Tree {
				t.Fatal("invalid expansion modified account or monetary state")
			}
		})
	}
	genesis := execution.genesis
	policy := *genesis.Protocol
	policy.Environment = "MAINNET"
	genesis.Protocol = &policy
	if _, err := applyProtocolSupplyExpansion(context.Background(), genesis, before, protocolSupplyExpansion{
		MaxSupply: "100000000000000", Allocations: []economicCredit{{payer, "1"}},
	}); err == nil {
		t.Fatal("testnet expansion accepted on mainnet")
	}
}
