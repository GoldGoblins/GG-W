//go:build !js

package main

import (
	"context"
	"path/filepath"
)

const financialOwnedCheckpointDirectory = "financial-checkpoint"

type financialCheckpointResume struct {
	execution   *financialDagExecution
	journal     financialCheckpointJournalProof
	receipts    dagClosedSegments
	cacheDigest string
}

// Local and portable checkpoints are derived data. The independently
// recorded floor, SDK history, signer and original store stay authoritative.
func resumeFinancialCheckpoint(ctx context.Context, store *financialStore, saved financialStoreHead, genesis Genesis, anchor, root string) (resume *financialCheckpointResume, failure error) {
	floor, ok := ctx.Value(ownedRecoveryFloorKey{}).(ownedRecoveryFloor)
	if !ok || floor.height <= 1 || floor.height-1 > saved.State.Height || !pubPattern.MatchString(floor.block) ||
		saved.Recovery != nil || !publicFinancialProtocol(genesis) {
		return nil, nil
	}
	request := financialCheckpointCommand{
		Directory: filepath.Join(filepath.Dir(root), financialOwnedCheckpointDirectory),
		Genesis:   genesis, GenesisHash: anchor, MinimumCertificateHeight: floor.height, MinimumCertificateBlock: floor.block,
	}
	if cache, err := readFinancialCheckpointCache(root); err == nil {
		result, err := resumeCachedFinancialCheckpoint(ctx, store, saved, request, cache, nil)
		if err == nil || store.history.failed.Load() || ctx.Err() != nil {
			return result, err
		}
	}
	finish, err := financialHistoryReadDirectory(request.Directory)
	if err != nil {
		return nil, err
	}
	defer func() {
		if err := finish(); err != nil && failure == nil {
			resume, failure = nil, err
		}
	}()
	raw, err := readFinancialCheckpointFile(request.Directory, "manifest.json", dagArchiveHeaderLimit+16*1024)
	var checkpoint financialExecutionCheckpoint
	if err != nil || decodeStrictLimited(raw, &checkpoint, MaxBlockTxs, 64) != nil || !streamCanonicalEqual(raw, checkpoint) ||
		checkpoint.Schema != financialCheckpointWindowSchema {
		return nil, errFinancialCheckpointData
	}
	window, err := readFinancialCheckpointStateWindow(request, checkpoint)
	if err != nil {
		return nil, err
	}
	active := make(map[string]dagHistoryBody)
	return resumeFinancialCheckpointUsing(ctx, store, saved, request, checkpoint, window, nil, func(hash string) (dagHistoryBody, error) {
		if node, ok := active[hash]; ok {
			return node, nil
		}
		var node dagHistoryBody
		raw, err := readFinancialCheckpointFile(request.Directory, "dag-"+hash+".json", dagMetadataNodeMax)
		if err != nil || decodeStrict(raw, &node) != nil || !streamCanonicalEqual(raw, node) || historyDigest(node) != hash {
			return dagHistoryBody{}, errFinancialCheckpointData
		}
		if len(active) < 3*DagMaxRecords {
			active[hash] = node
		}
		return node, nil
	})
}

func resumeCachedFinancialCheckpoint(ctx context.Context, store *financialStore, saved financialStoreHead, request financialCheckpointCommand,
	cache financialCheckpointCache, audit *ownedFinancialCheckpointAudit) (*financialCheckpointResume, error) {
	if audit != nil && !audit.matchesCache(cache) {
		return nil, errFinancialCheckpointData
	}
	window, err := decodeFinancialCheckpointStateWindow(cache.Window, request, cache.Checkpoint)
	if err != nil {
		return nil, err
	}
	active := make(map[string]dagHistoryBody, len(cache.DAG))
	for _, node := range cache.DAG {
		active[historyDigest(node)] = node
	}
	resume, err := resumeFinancialCheckpointUsing(ctx, store, saved, request, cache.Checkpoint, window, audit, func(hash string) (dagHistoryBody, error) {
		body, ok := active[hash]
		if !ok {
			return body, errFinancialCheckpointData
		}
		return body, nil
	})
	if err == nil {
		resume.cacheDigest = cache.fileDigest
	}
	return resume, err
}

func resumeFinancialCheckpointUsing(ctx context.Context, store *financialStore, saved financialStoreHead, request financialCheckpointCommand,
	checkpoint financialExecutionCheckpoint, window []State, audit *ownedFinancialCheckpointAudit, readDAG func(string) (dagHistoryBody, error)) (*financialCheckpointResume, error) {
	height := checkpoint.Certificate.State.Height
	if height <= 0 || height >= request.MinimumCertificateHeight || len(window) == 0 {
		return nil, errFinancialCheckpointData
	}
	proof, err := verifyFinancialCheckpointStartupOriginals(ctx, store.history, saved, checkpoint.Certificate, request.pin(), audit, window...)
	if err != nil {
		return nil, err
	}
	read := func(key string) ([]byte, error) {
		return store.history.get(ctx, key)
	}
	readers := financialCheckpointReaders{
		account: func(hash string) (financialAccountNode, error) {
			raw, err := read(financialAccountPrefix + hash)
			if err != nil {
				return financialAccountNode{}, err
			}
			return decodeFinancialStoredAccount(hash, raw, store.accountRules)
		},
		registry: func(hash string) (protocolRegistryNode, error) {
			raw, err := read(protocolRegistryPrefix + hash)
			if err != nil {
				return protocolRegistryNode{}, err
			}
			return decodeStoredProtocolRegistry(hash, raw, store.protocolRules)
		},
		dag: readDAG,
		lineage: func(hash string) (dagHistoryBody, error) {
			raw, err := read(financialLineagePrefix + hash)
			if err != nil {
				return dagHistoryBody{}, err
			}
			return decodeFinancialLineageNode(hash, raw)
		},
	}
	// Startup already proved the older certificate is an ancestor of the
	// owner's actual floor. Revalidate its certified execution state here.
	pin := financialArchiveCommand{Genesis: request.Genesis, GenesisHash: request.GenesisHash}
	rehydrate := rehydrateFinancialExecutionCheckpoint
	if audit != nil {
		rehydrate = rehydrateOwnedAuditedExecutionCheckpoint
	}
	execution, err := rehydrate(ctx, checkpoint, pin, readers)
	if err != nil {
		return nil, err
	}
	if err := materializeFinancialCheckpointDAG(ctx, &execution.history); err != nil {
		return nil, err
	}
	if err := materializeFinancialCheckpointDAG(ctx, &execution.summaries); err != nil {
		return nil, err
	}
	if audit == nil {
		receipts, err := auditFinancialCheckpointReceipts(ctx, store, checkpoint.Certificate.State, request.Genesis)
		if err != nil || receipts != execution.receipts {
			return nil, errFinancialCheckpointData
		}
		if err := auditFinancialCheckpointQueryState(ctx, proof.history, execution.money.Protocol, read, readers); err != nil {
			return nil, err
		}
	}
	freezeFinancialLineage(execution, store.readLineageNode)
	if err := freezeFinancialAccounts(execution, store.readAccountNode); err != nil {
		return nil, err
	}
	if err := freezeFinancialProtocol(execution, store.readProtocolNode); err != nil {
		return nil, err
	}
	return &financialCheckpointResume{execution: execution, journal: proof, receipts: execution.receipts}, ctx.Err()
}

// Active order and summary nodes remain regular in-memory DAG nodes after
// startup. The optional checkpoint can be moved or removed once they load.
func materializeFinancialCheckpointDAG(ctx context.Context, tree *dagHistory) error {
	var load func(dagHistoryRef, int) (dagHistoryRef, error)
	load = func(ref dagHistoryRef, depth int) (dagHistoryRef, error) {
		if err := ctx.Err(); err != nil {
			return ref, err
		}
		if ref.id() == DagZero {
			return ref, nil
		}
		if depth >= 64 {
			return ref, errFinancialCheckpointData
		}
		node, err := tree.load(ref)
		if err != nil {
			return ref, err
		}
		left, err := load(node.left, depth+1)
		if err != nil {
			return ref, err
		}
		right, err := load(node.right, depth+1)
		if err != nil {
			return ref, err
		}
		ref.node = &dagHistoryNode{body: node.body, left: left, right: right}
		return ref, recoveryWork(ctx, 1, nil)
	}
	root, err := load(tree.root, 0)
	if err != nil {
		return err
	}
	tree.root, tree.read = root, nil
	return nil
}

func auditFinancialCheckpointQueryState(ctx context.Context, window []State, protocol *financialProtocolExecution, read func(string) ([]byte, error), readers financialCheckpointReaders) error {
	genesis := protocol.genesis
	terminal := window[len(window)-1]
	anchor := terminal.GenesisHash
	rules, err := financialAccountRulesFor(genesis, anchor, stateSupplyRules(terminal.Protocol))
	if err != nil {
		return err
	}
	tree, err := newFinancialAccountTree(rules)
	if err != nil {
		return err
	}
	tree.read = readers.account
	accounts := map[financialAccountLink]bool{*terminal.AccountTree: true}
	verified := make(map[financialAccountLink]financialCheckpointAccountBounds)
	for _, state := range window[:len(window)-1] {
		root := *state.AccountTree
		if !accounts[root] {
			// Repeated idle states below share the same authenticated storage
			// root. The map is bounded by the finite state window.
			if err := tree.auditCheckpointAccounts(ctx, root, verified); err != nil {
				return err
			}
			accounts[root] = true
		}
	}
	if err := auditFinancialCheckpointRegistryHistory(ctx, window, genesis, anchor, readers.registry); err != nil {
		return err
	}
	if err := protocol.rewards.walk(ctx, terminal.Protocol.Settlements, func(key string, id []byte) error {
		raw, err := read(protocolRewardPrefix + string(id))
		var receipt protocolRewardReceipt
		if err != nil || len(raw) > protocolRewardMaxWire || decodeStrictLimited(raw, &receipt, economicMaxRecipients, 64) != nil ||
			!streamCanonicalEqual(raw, receipt) ||
			!validProtocolRewardReceiptAtCap(receipt, genesis, anchor, protocolMaximumSupply(genesis, terminal.Protocol.RuleUpgrades)) ||
			key != protocolRewardKey(receipt.Index) || string(id) != protocolRewardReceiptID(receipt) {
			return errFinancialCheckpointData
		}
		return recoveryWork(ctx, uint64(len(raw))+1, nil)
	}); err != nil {
		return err
	}
	through := terminal.Protocol.Committee.Epoch
	if terminal.Protocol.PendingCommittee != nil {
		through = terminal.Protocol.PendingCommittee.Next.Epoch
	}
	var previous int64
	for epoch := uint64(1); epoch <= through; epoch++ {
		raw, err := read(financialCommitteeStateKey(epoch))
		var state State
		if err != nil || len(raw) > dagArchiveHeaderLimit || decodeStrictLimited(raw, &state, 128, 64) != nil ||
			!streamCanonicalEqual(raw, state) || validateState(state, genesis, anchor) != nil ||
			state.Protocol.PendingCommittee == nil || state.Protocol.PendingCommittee.Next.Epoch != epoch ||
			state.Protocol.PendingCommittee.DecidedHeight != uint64(state.Height) || state.Height <= previous || state.Height > terminal.Height {
			return errFinancialCheckpointData
		}
		entryRaw, err := read(financialHeightKey(state.Height))
		var entry financialJournalEntry
		if err != nil || decodeStrictLimited(entryRaw, &entry, DagMaxBatchBlocks, 64) != nil || entry.After != state.StateRoot {
			return errFinancialCheckpointData
		}
		previous = state.Height
		if err := recoveryWork(ctx, uint64(len(raw))+1, nil); err != nil {
			return err
		}
	}
	return ctx.Err()
}

type financialCheckpointRegistryBounds struct {
	first, last string
}

// Historical roots were already independently authenticated in the SDK prefix.
// Verify availability, every durable node hash and tree order. Reuse the
// checked range of unchanged subtrees across adjacent certified roots.
func auditFinancialCheckpointRegistryHistory(ctx context.Context, window []State, genesis Genesis, anchor string, read func(string) (protocolRegistryNode, error)) error {
	for _, namespace := range [...]string{"producers", "roles", "epoch_work", "rewards", "operations", holderFeeNamespace} {
		rules, err := protocolRegistryRulesFor(genesis, anchor, namespace)
		if err != nil {
			return err
		}
		tree, err := newProtocolRegistry(rules)
		if err != nil {
			return err
		}
		tree.read = read
		seen := make(map[protocolRegistryLink]financialCheckpointRegistryBounds)
		var verify func(protocolRegistryRef, int) (financialCheckpointRegistryBounds, error)
		verify = func(ref protocolRegistryRef, depth int) (financialCheckpointRegistryBounds, error) {
			if err := ctx.Err(); err != nil {
				return financialCheckpointRegistryBounds{}, err
			}
			if bounds, ok := seen[ref.link]; ok {
				return bounds, nil
			}
			if depth > protocolRegistryPathMax {
				return financialCheckpointRegistryBounds{}, errProtocolRegistry
			}
			node, left, right, err := tree.load(ctx, ref, "", "")
			if err != nil || node == nil {
				return financialCheckpointRegistryBounds{}, err
			}
			a, err := verify(left, depth+1)
			if err != nil {
				return financialCheckpointRegistryBounds{}, err
			}
			b, err := verify(right, depth+1)
			if err != nil {
				return financialCheckpointRegistryBounds{}, err
			}
			if a.last != "" && a.last >= node.Key || b.first != "" && b.first <= node.Key {
				return financialCheckpointRegistryBounds{}, errProtocolRegistry
			}
			bounds := financialCheckpointRegistryBounds{first: node.Key, last: node.Key}
			if a.first != "" {
				bounds.first = a.first
			}
			if b.last != "" {
				bounds.last = b.last
			}
			if len(seen) < 16384 {
				seen[ref.link] = bounds
			}
			return bounds, recoveryWork(ctx, uint64(len(node.Value))+1, nil)
		}
		for _, state := range window {
			if namespace == holderFeeNamespace && state.Protocol.HolderFees == nil {
				continue
			}
			root, err := protocolRegistryRootFor(state, namespace)
			if err != nil {
				return err
			}
			if _, err := verify(protocolRegistryRef{link: root}, 0); err != nil {
				return err
			}
		}
	}
	return nil
}
