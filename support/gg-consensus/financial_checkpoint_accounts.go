//go:build !js

package main

import "context"

// loadFinancialCheckpointAccountTree checks all account data reachable from the
// certified root. The caller supplies a stable reader for the imported cut.
func loadFinancialCheckpointAccountTree(ctx context.Context, genesis Genesis, anchor string, root financialAccountLink, read func(string) (financialAccountNode, error), active ...*protocolRuleUpgrades) (financialAccountTree, error) {
	return loadFinancialCheckpointAccountTreeMode(ctx, genesis, anchor, root, read, false, active...)
}

func loadFinancialCheckpointAccountTreeMode(ctx context.Context, genesis Genesis, anchor string, root financialAccountLink, read func(string) (financialAccountNode, error), ownedAudited bool, active ...*protocolRuleUpgrades) (financialAccountTree, error) {
	if err := ctx.Err(); err != nil {
		return financialAccountTree{}, err
	}
	rules, err := financialAccountRulesFor(genesis, anchor, active...)
	if err != nil {
		return financialAccountTree{}, err
	}
	tree, err := newFinancialAccountTree(rules)
	if err != nil {
		return financialAccountTree{}, err
	}
	tree.root = financialAccountRef{link: root}
	tree.read = read
	if ownedAudited {
		if _, _, _, err := tree.load(ctx, tree.root, "", ""); err != nil {
			if cancelled := ctx.Err(); cancelled != nil {
				return financialAccountTree{}, cancelled
			}
			return financialAccountTree{}, err
		}
		return tree, nil
	}
	if err := tree.auditCheckpointAccounts(ctx, root, nil); err != nil {
		return financialAccountTree{}, err
	}
	return tree, nil
}

type financialCheckpointAccountBounds struct {
	first, last string
}

const financialCheckpointAccountMemoLimit = 16384

// The reader and rules are fixed for this open. A memo entry proves only the
// exact subtree link, so a different placement still needs bound and depth checks.
func (tree financialAccountTree) auditCheckpointAccounts(ctx context.Context, root financialAccountLink,
	verified map[financialAccountLink]financialCheckpointAccountBounds) error {
	if !validFinancialAccountLink(root, tree.rules, tree.rulesHash) {
		return errFinancialAccount
	}
	wantTotal, _ := financialAccountAmount(root.Total, tree.rules.limit())
	var count, total uint64
	add := func(nodes, amount uint64) bool {
		if nodes > root.Count-count || amount > wantTotal-total {
			return false
		}
		count += nodes
		total += amount
		return true
	}
	var walk func(financialAccountRef, string, string, int) (financialCheckpointAccountBounds, error)
	walk = func(ref financialAccountRef, lower, upper string, depth int) (financialCheckpointAccountBounds, error) {
		var bounds financialCheckpointAccountBounds
		if err := ctx.Err(); err != nil {
			return bounds, err
		}
		if ref.link.Count != 0 && ref.link.Height > financialAccountPathMax-depth {
			return bounds, errFinancialAccount
		}
		if bounds, found := verified[ref.link]; found {
			amount, ok := financialAccountAmount(ref.link.Total, tree.rules.limit())
			if !ok || lower != "" && bounds.first <= lower || upper != "" && bounds.last >= upper || !add(ref.link.Count, amount) {
				return bounds, errFinancialAccount
			}
			return bounds, nil
		}
		node, left, right, err := tree.load(ctx, ref, lower, upper)
		if err != nil {
			if cancelled := ctx.Err(); cancelled != nil {
				return bounds, cancelled
			}
			return bounds, err
		}
		if node == nil {
			return bounds, nil
		}
		amount, ok := financialAccountAmount(node.Account.Balance, tree.rules.limit())
		if !ok || !add(1, amount) {
			return bounds, errFinancialAccount
		}
		address := node.Account.Address
		first, err := walk(left, lower, address, depth+1)
		if err != nil {
			return bounds, err
		}
		last, err := walk(right, address, upper, depth+1)
		if err != nil {
			return bounds, err
		}
		if verified == nil {
			return bounds, nil
		}
		bounds = financialCheckpointAccountBounds{first: address, last: address}
		if first.first != "" {
			bounds.first = first.first
		}
		if last.last != "" {
			bounds.last = last.last
		}
		if len(verified) < financialCheckpointAccountMemoLimit {
			verified[ref.link] = bounds
		}
		return bounds, nil
	}
	if _, err := walk(financialAccountRef{link: root}, "", "", 0); err != nil {
		return err
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	if count != root.Count || total != wantTotal {
		return errFinancialAccount
	}
	return nil
}
