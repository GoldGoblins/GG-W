package main

import (
	"context"
	"errors"
	"testing"
)

func TestLoadFinancialCheckpointAccountTree(t *testing.T) {
	ctx := context.Background()
	model, _, _ := financialGeneralModel(t, 15, 24)
	sender, recipient := financialGeneralTestAddress(0), financialGeneralTestAddress(1)
	committed, outcome, err := model.money.Tree.transfer(ctx, sender, recipient, 1, 0)
	if err != nil || outcome != "APPLIED" {
		t.Fatal("fixture payment", outcome, err)
	}
	cold, disk := financialAccountTestDisk(t, committed)
	root := cold.root.link
	rootNode, err := cold.read(root.Hash)
	if err != nil || rootNode.Left.Count == 0 {
		t.Fatal("fixture must have a descendant", err)
	}
	descendant := rootNode.Left.Hash
	load := func(ctx context.Context, read func(string) (financialAccountNode, error)) (financialAccountTree, error) {
		return loadFinancialCheckpointAccountTree(ctx, model.genesis, model.anchor, root, read)
	}

	t.Run("complete", func(t *testing.T) {
		reads := 0
		tree, err := load(ctx, func(hash string) (financialAccountNode, error) {
			reads++
			return cold.read(hash)
		})
		if err != nil || tree.root.link != root || reads != len(disk) {
			t.Fatal("full verification failed", reads, len(disk), err)
		}
		want, _, err := committed.get(ctx, sender)
		if err != nil {
			t.Fatal(err)
		}
		got, exists, err := tree.get(ctx, sender)
		if err != nil || !exists || got != want || got.Nonce != 1 {
			t.Fatal("checkpoint changes the certified account", got, want, err)
		}
	})

	t.Run("missing descendant", func(t *testing.T) {
		_, err := load(ctx, func(hash string) (financialAccountNode, error) {
			if hash == descendant {
				return financialAccountNode{}, errFinancialAccount
			}
			return cold.read(hash)
		})
		if !errors.Is(err, errFinancialAccount) {
			t.Fatal("missing descendant accepted", err)
		}
	})

	t.Run("changed descendant", func(t *testing.T) {
		_, err := load(ctx, func(hash string) (financialAccountNode, error) {
			node, err := cold.read(hash)
			if hash == descendant {
				node.Account.Nonce++
			}
			return node, err
		})
		if !errors.Is(err, errFinancialAccount) {
			t.Fatal("changed descendant accepted", err)
		}
	})

	t.Run("cancelled read", func(t *testing.T) {
		cancelled, cancel := context.WithCancel(ctx)
		defer cancel()
		_, err := load(cancelled, func(hash string) (financialAccountNode, error) {
			node, err := cold.read(hash)
			if hash == descendant {
				cancel()
			}
			return node, err
		})
		if !errors.Is(err, context.Canceled) {
			t.Fatal("cancelled walk completed", err)
		}
	})
}

func TestCheckpointAccountWindowReusesVerifiedSubtrees(t *testing.T) {
	ctx := context.Background()
	model, _, _ := financialGeneralModel(t, 63, 128)
	tree := *model.money.Tree
	disk := make(map[string][]byte)
	var roots []financialAccountLink
	for i := 0; i < 24; i++ {
		roots = append(roots, tree.root.link)
		if err := tree.stage(ctx, financialAccountStageMaxNodes, func(hash string, raw []byte) error {
			disk[hash] = append([]byte(nil), raw...)
			return nil
		}); err != nil {
			t.Fatal(err)
		}
		next, outcome, err := tree.transfer(ctx, financialGeneralTestAddress(0), financialGeneralTestAddress(1), 1, uint64(i))
		if err != nil || outcome != "APPLIED" {
			t.Fatal(outcome, err)
		}
		tree = next
	}
	reads := 0
	tree.read = func(hash string) (financialAccountNode, error) {
		reads++
		return decodeFinancialStoredAccount(hash, disk[hash], tree.rules)
	}
	for _, root := range roots {
		if err := tree.auditCheckpointAccounts(ctx, root, nil); err != nil {
			t.Fatal(err)
		}
	}
	fullReads := reads
	reads = 0
	verified := make(map[financialAccountLink]financialCheckpointAccountBounds)
	for _, root := range roots {
		if err := tree.auditCheckpointAccounts(ctx, root, verified); err != nil {
			t.Fatal(err)
		}
	}
	if fullReads != len(roots)*63 || reads != len(disk) || reads >= fullReads {
		t.Fatalf("full reads %d, reused reads %d, distinct records %d", fullReads, reads, len(disk))
	}
	t.Logf("%d distinct roots: %d full reads, %d with reuse", len(roots), fullReads, reads)

	// A later root is not cacheable until all of its own reachable nodes pass.
	verified = make(map[financialAccountLink]financialCheckpointAccountBounds)
	if err := tree.auditCheckpointAccounts(ctx, roots[0], verified); err != nil {
		t.Fatal(err)
	}
	delete(disk, roots[1].Hash)
	if err := tree.auditCheckpointAccounts(ctx, roots[1], verified); !errors.Is(err, errFinancialAccount) {
		t.Fatal("missing historical root accepted", err)
	}
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if err := tree.auditCheckpointAccounts(cancelled, roots[0], verified); !errors.Is(err, context.Canceled) {
		t.Fatal("cancelled audit accepted a memo hit", err)
	}
}

func TestCheckpointAccountMemoChecksNewAncestorBounds(t *testing.T) {
	ctx := context.Background()
	rules := financialAccountTestRules()
	tree, err := newFinancialAccountTree(rules)
	if err != nil {
		t.Fatal(err)
	}
	low, high := financialGeneralTestAddress(0), financialGeneralTestAddress(1)
	if low > high {
		low, high = high, low
	}
	empty := tree.root
	leaf, err := tree.make(Account{Address: high, Balance: "1"}, empty, empty)
	if err != nil {
		t.Fatal(err)
	}
	bad, err := tree.make(Account{Address: low, Balance: "2"}, leaf, empty)
	if err != nil {
		t.Fatal(err)
	}
	data := map[string]financialAccountNode{leaf.link.Hash: *leaf.node, bad.link.Hash: *bad.node}
	tree.read = func(hash string) (financialAccountNode, error) { return data[hash], nil }
	verified := make(map[financialAccountLink]financialCheckpointAccountBounds)
	if err := tree.auditCheckpointAccounts(ctx, leaf.link, verified); err != nil {
		t.Fatal(err)
	}
	for _, memo := range []map[financialAccountLink]financialCheckpointAccountBounds{nil, verified} {
		if err := tree.auditCheckpointAccounts(ctx, bad.link, memo); !errors.Is(err, errFinancialAccount) {
			t.Fatal("misordered subtree accepted", err)
		}
	}
}
