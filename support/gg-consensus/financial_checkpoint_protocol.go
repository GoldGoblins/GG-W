//go:build !js

package main

import "context"

// loadFinancialCheckpointProtocol reconstructs the execution view of an already
// authenticated State. Its reader must keep the verified registry nodes available
// for the lifetime of that view.
func loadFinancialCheckpointProtocol(ctx context.Context, genesis Genesis, anchor string, state State, read func(string) (protocolRegistryNode, error)) (*financialProtocolExecution, error) {
	return loadFinancialCheckpointProtocolMode(ctx, genesis, anchor, state, read, false)
}

func loadFinancialCheckpointProtocolMode(ctx context.Context, genesis Genesis, anchor string, state State, read func(string) (protocolRegistryNode, error), ownedAudited bool) (*financialProtocolExecution, error) {
	if ctx == nil || read == nil || !publicFinancialProtocol(genesis) {
		return nil, errFinancialProtocol
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	if err := validateState(state, genesis, anchor); err != nil {
		return nil, err
	}
	protocol := &financialProtocolExecution{
		genesis:        genesis,
		height:         uint64(state.Height),
		state:          copyFinancialProtocolCommitment(*state.Protocol),
		pendingRewards: map[string]protocolRewardReceipt{},
	}
	type registry struct {
		namespace string
		tree      *protocolRegistryTree
	}
	registries := []registry{
		{"producers", &protocol.producers},
		{"roles", &protocol.roles},
		{"epoch_work", &protocol.work},
		{"rewards", &protocol.rewards},
		{"operations", &protocol.operations},
	}
	if state.Protocol.HolderFees != nil {
		registries = append(registries, registry{holderFeeNamespace, &protocol.holderWallets})
	}
	for _, row := range registries {
		root, err := protocolRegistryRootFor(state, row.namespace)
		if err != nil {
			return nil, err
		}
		rules, err := protocolRegistryRulesFor(genesis, anchor, row.namespace)
		if err != nil {
			return nil, err
		}
		tree, err := newProtocolRegistry(rules)
		if err != nil {
			return nil, err
		}
		tree.root = protocolRegistryRef{link: root}
		tree, err = tree.freeze(read)
		if err != nil {
			return nil, err
		}
		validateLeaf := func(key string, raw []byte) error {
			selector := protocolRegistrySelector{Key: key, Namespace: row.namespace}
			if err := validateFinancialRegistryLeaf(state, genesis, selector, raw); err != nil {
				return err
			}
			return recoveryWork(ctx, uint64(len(raw))+1, nil)
		}
		if ownedAudited {
			node, _, _, err := tree.load(ctx, tree.root, "", "")
			if err != nil {
				return nil, err
			}
			if node != nil {
				if err := validateLeaf(node.Key, node.Value); err != nil {
					return nil, err
				}
			}
		} else if err := tree.walk(ctx, rules.MaxEntries, validateLeaf); err != nil {
			return nil, err
		}
		*row.tree = tree
	}
	if err := validateProtocolRuleUpgradeRegistry(ctx, protocol, genesis, anchor); err != nil {
		return nil, err
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	return protocol, nil
}
