//go:build !js

package main

import (
	"bytes"
	"context"
	"errors"
	"testing"
)

func TestLoadFinancialCheckpointProtocol(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	receiver := publicFixtureAddress(publicFixtureKey("checkpoint-receiver"))
	worker := publicFixtureKey("checkpoint-worker")
	payment := publicFixturePayment(backend.current, payer, receiver, 0, "7")
	_, block, _ := publicFixtureBlock(t, backend.current, producers[0], worker, []Envelope{payment})
	commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, block))
	state := app.state
	read := backend.store.readProtocolNode

	restored, err := loadFinancialCheckpointProtocol(ctx, app.genesis, app.anchor, state, read)
	if err != nil {
		t.Fatal(err)
	}
	if restored.height != uint64(state.Height) || !bytes.Equal(canonical(restored.commitment()), canonical(*state.Protocol)) {
		t.Fatal("registry roots or protocol state changed")
	}
	if restored.pendingRewards == nil || len(restored.pendingRewards) != 0 {
		t.Fatal("restored execution has transient rewards")
	}
	producer, err := restored.producer(ctx, publicFixtureAddress(producers[0]), app.genesis)
	if err != nil || producer.Sequence != 1 {
		t.Fatal("cannot read the certified producer", err)
	}

	t.Run("missing reachable role node", func(t *testing.T) {
		missing := errors.New("missing registry node")
		root, err := read(state.Protocol.RoleRoot.Hash)
		if err != nil || root.Left.Count == 0 {
			t.Fatal("fixture has no left child", err)
		}
		readMissing := func(hash string) (protocolRegistryNode, error) {
			if hash == root.Left.Hash {
				return protocolRegistryNode{}, missing
			}
			return read(hash)
		}
		value, err := loadFinancialCheckpointProtocol(ctx, app.genesis, app.anchor, state, readMissing)
		if value != nil || !errors.Is(err, missing) {
			t.Fatal("accepted an incomplete registry", err)
		}
	})

	t.Run("invalid role under an authenticated root", func(t *testing.T) {
		key := state.Protocol.Committee.Members[0].NodeKey
		roles, err := restored.roles.set(ctx, key, []byte(`{"schema":"invalid-role"}`))
		if err != nil {
			t.Fatal(err)
		}
		changed := copyState(state)
		changed.Protocol.RoleRoot = roles.root.link
		sealState(&changed)
		if err := validateState(changed, app.genesis, app.anchor); err != nil {
			t.Fatal("fixture commitment is not structurally valid", err)
		}
		index, err := protocolRulesIndex(app.genesis, app.anchor)
		if err != nil {
			t.Fatal(err)
		}
		staged := make(map[string]protocolRegistryNode)
		if err := roles.stage(ctx, func(hash string, raw []byte) error {
			node, err := decodeStoredProtocolRegistry(hash, raw, index)
			if err == nil {
				staged[hash] = node
			}
			return err
		}); err != nil {
			t.Fatal(err)
		}
		readChanged := func(hash string) (protocolRegistryNode, error) {
			if node, exists := staged[hash]; exists {
				return node, nil
			}
			return read(hash)
		}
		value, err := loadFinancialCheckpointProtocol(ctx, app.genesis, app.anchor, changed, readChanged)
		if value != nil || !errors.Is(err, errFinancialProtocol) {
			t.Fatal("accepted an invalid typed role", err)
		}
	})
}
