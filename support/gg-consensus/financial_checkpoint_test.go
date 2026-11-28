//go:build !js

package main

import (
	"bytes"
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestFinancialExecutionCheckpoint(t *testing.T) {
	ctx := context.Background()
	app, backend, keys, producers, _ := publicProtocolSDKFixture(t)
	payer := keys[app.genesis.FinancialAccounts.Allocations[0].Address]
	worker := publicFixtureKey("checkpoint-work")
	receiver := publicFixtureAddress(publicFixtureKey("checkpoint-payment-receiver"))
	commitPayment := func(nonce uint64, producer int) {
		payment := publicFixturePayment(backend.current, payer, receiver, nonce, "19")
		_, block, _ := publicFixtureBlock(t, backend.current, producers[producer], worker, []Envelope{payment})
		commitFinancialSDK(t, app, publicFixtureBatch(t, backend.current, nil, block))
	}
	commitPayment(0, 0)
	cut, err := backend.current.prepareCut()
	if err != nil {
		t.Fatal(err)
	}
	commitFinancialSDK(t, app, cut)
	commitPayment(1, 1)
	commitPayment(2, 0)
	commitFinancialSDK(t, app, nil)
	original := backend.current
	packet := publicFixturePacket(t, app, keys)
	checkpoint := financialExecutionCheckpoint{
		Certificate: dagArchiveCertificate{Genesis: packet.Genesis, GenesisHash: packet.GenesisHash,
			Schema: packet.Schema, SignedHeader: packet.SignedHeader, State: packet.State},
		Frontiers: financialCheckpointFrontiers{Closed: original.closed.peaks, Receipts: original.receipts.peaks},
		Schema:    financialCheckpointSchema,
	}
	pin := financialArchiveCommand{Genesis: packet.Genesis, GenesisHash: packet.GenesisHash, MinimumCertificateHeight: packet.State.Height + 1}
	_, pin.MinimumCertificateBlock, err = checkedFinancialArchiveCertificate(checkpoint.Certificate, pin)
	if err != nil {
		t.Fatal(err)
	}
	directory := t.TempDir()
	write := func(name string, value any) error {
		return os.WriteFile(filepath.Join(directory, name), canonical(value), 0600)
	}
	if err := write("manifest.json", checkpoint); err != nil {
		t.Fatal(err)
	}
	nodes := map[string]dagHistoryBody{}
	remember := func(body dagHistoryBody) error {
		hash := historyDigest(body)
		nodes[hash] = body
		return write("dag-"+hash+".json", body)
	}
	for _, row := range []struct {
		tree  dagHistory
		count uint64
	}{{original.history, 2 * uint64(original.activeBlocks)}, {original.lineage, original.blocks}, {original.summaries, uint64(original.activeBlocks)}} {
		if err := walkFinancialCheckpointHistory(ctx, row.tree, row.count, remember); err != nil {
			t.Fatal(err)
		}
	}
	readers := financialCheckpointReaders{
		account: func(hash string) (financialAccountNode, error) {
			value, err := backend.store.readAccountNode(hash)
			if err == nil {
				err = write("account-"+hash+".json", value)
			}
			return value, err
		},
		registry: func(hash string) (protocolRegistryNode, error) {
			value, err := backend.store.readProtocolNode(hash)
			if err == nil {
				err = write("registry-"+hash+".json", value)
			}
			return value, err
		},
		dag: func(hash string) (dagHistoryBody, error) {
			value, exists := nodes[hash]
			if !exists {
				return value, errDagHistoryUnavailable
			}
			return value, nil
		},
	}
	restored, err := rehydrateFinancialExecutionCheckpoint(ctx, checkpoint, pin, readers)
	if err != nil {
		t.Fatal(err)
	}
	warmReaders := readers
	warmReaders.lineage = readers.dag
	var accountReads []string
	warmReaders.account = func(hash string) (financialAccountNode, error) {
		accountReads = append(accountReads, hash)
		return readers.account(hash)
	}
	warmed, err := rehydrateOwnedAuditedExecutionCheckpoint(ctx, checkpoint, pin, warmReaders)
	if err != nil {
		t.Fatal(err)
	}
	if len(accountReads) != 1 || accountReads[0] != packet.State.AccountTree.Hash {
		t.Fatalf("owned checkpoint read %d account nodes at startup", len(accountReads))
	}
	payment := publicFixturePayment(original, payer, receiver, 3, "127")
	_, block, _ := publicFixtureBlock(t, original, producers[0], worker, []Envelope{payment})
	batch := publicFixtureBatch(t, original, nil, block)
	when := backend.store.timeNs + 1000000
	nextState := func(execution *financialDagExecution) State {
		t.Helper()
		advanced, err := advanceFinancialExecution(ctx, execution, packet.State, when)
		if err != nil {
			t.Fatal(err)
		}
		next, err := financialTransition(ctx, advanced, batch, when)
		if err != nil {
			t.Fatal(err)
		}
		actual, err := financialNativeState(packet.State, next, packet.State.Height+1)
		if err != nil {
			t.Fatal(err)
		}
		return actual
	}
	actual, warmState := nextState(restored), nextState(warmed)
	commitFinancialSDK(t, app, batch)
	if !bytes.Equal(canonical(actual), canonical(app.state)) || actual.FinancialDAG.Applied != 4 {
		t.Fatalf("next application state differs or payment missing (equal=%t, applied=%d)",
			bytes.Equal(canonical(actual), canonical(app.state)), actual.FinancialDAG.Applied)
	}
	if !bytes.Equal(canonical(warmState), canonical(actual)) {
		t.Fatal("owned audited checkpoint changed the next transition")
	}
	request := financialCheckpointCommand{Directory: directory, Genesis: pin.Genesis, GenesisHash: pin.GenesisHash,
		MinimumCertificateHeight: pin.MinimumCertificateHeight, MinimumCertificateBlock: pin.MinimumCertificateBlock}
	result, err := runFinancialCheckpointCommand(canonical(request))
	if err != nil || result["verified"] != true || result["state_root"] != packet.State.StateRoot || result["validator_signing_state_restored"] != false {
		t.Fatal("checkpoint command did not verify", err)
	}
	t.Run("pin rejects other block or later minimum", func(t *testing.T) {
		wrong := request
		wrong.MinimumCertificateBlock = hashHex([]byte("unrelated signed history"))
		if _, err := runFinancialCheckpointCommand(canonical(wrong)); err == nil {
			t.Fatal("conflicting block at pinned height accepted")
		}
		wrong = request
		wrong.MinimumCertificateHeight++
		if _, err := runFinancialCheckpointCommand(canonical(wrong)); err == nil {
			t.Fatal("checkpoint below independent floor accepted")
		}
	})
	t.Run("altered frontier", func(t *testing.T) {
		modified := checkpoint
		modified.Frontiers.Closed[0] = hashHex([]byte("altered frontier"))
		if _, err := rehydrateFinancialExecutionCheckpoint(ctx, modified, pin, readers); !errors.Is(err, errFinancialCheckpointData) {
			t.Fatal("altered frontier accepted", err)
		}
		if _, err := rehydrateOwnedAuditedExecutionCheckpoint(ctx, modified, pin, warmReaders); !errors.Is(err, errFinancialCheckpointData) {
			t.Fatal("owned checkpoint accepted an altered closed frontier", err)
		}
		modified = checkpoint
		modified.Frontiers.Receipts[0] = hashHex([]byte("altered receipts frontier"))
		if _, err := rehydrateOwnedAuditedExecutionCheckpoint(ctx, modified, pin, warmReaders); !errors.Is(err, errFinancialCheckpointData) {
			t.Fatal("owned checkpoint accepted an altered receipts frontier", err)
		}
	})
	t.Run("owned account descendants remain authenticated on use", func(t *testing.T) {
		rootHash := packet.State.AccountTree.Hash
		root, err := backend.store.readAccountNode(rootHash)
		if err != nil {
			t.Fatal(err)
		}
		child := root.Left
		if child.Count == 0 {
			child = root.Right
		}
		if child.Count == 0 {
			t.Fatal("fixture account tree has no child")
		}
		leaf, err := backend.store.readAccountNode(child.Hash)
		if err != nil {
			t.Fatal(err)
		}
		missing := warmReaders
		missing.account = func(hash string) (financialAccountNode, error) {
			if hash == child.Hash {
				return financialAccountNode{}, errFinancialAccount
			}
			return readers.account(hash)
		}
		bounded, err := rehydrateOwnedAuditedExecutionCheckpoint(ctx, checkpoint, pin, missing)
		if err != nil {
			t.Fatal("owned checkpoint walked an audited descendant at startup", err)
		}
		if _, _, err := bounded.money.Tree.get(ctx, leaf.Account.Address); !errors.Is(err, errFinancialAccount) {
			t.Fatal("missing account did not fail closed on use", err)
		}
		if _, err := rehydrateFinancialExecutionCheckpoint(ctx, checkpoint, pin, missing); !errors.Is(err, errFinancialAccount) {
			t.Fatal("public checkpoint skipped missing descendant audit", err)
		}
		missing.account = func(hash string) (financialAccountNode, error) {
			if hash == child.Hash {
				return root, nil // An otherwise valid node cannot replace the committed child.
			}
			return readers.account(hash)
		}
		bounded, err = rehydrateOwnedAuditedExecutionCheckpoint(ctx, checkpoint, pin, missing)
		if err != nil {
			t.Fatal("owned checkpoint loaded an unrelated descendant at startup", err)
		}
		if _, _, err := bounded.money.Tree.get(ctx, leaf.Account.Address); !errors.Is(err, errFinancialAccount) {
			t.Fatal("replacement account did not fail its authenticated link on use", err)
		}
		missing.account = func(hash string) (financialAccountNode, error) {
			if hash == rootHash {
				return financialAccountNode{}, errFinancialAccount
			}
			return readers.account(hash)
		}
		if _, err := rehydrateOwnedAuditedExecutionCheckpoint(ctx, checkpoint, pin, missing); !errors.Is(err, errFinancialAccount) {
			t.Fatal("owned checkpoint accepted an unavailable root", err)
		}
	})
	t.Run("missing required descendants", func(t *testing.T) {
		root := nodes[packet.State.FinancialDAG.LineageRoot]
		if root.Left == DagZero || root.Left == "" {
			t.Fatal("fixture has no child")
		}
		if err := os.Remove(filepath.Join(directory, "dag-"+root.Left+".json")); err != nil {
			t.Fatal(err)
		}
		if _, err := runFinancialCheckpointCommand(canonical(request)); err == nil {
			t.Fatal("incomplete checkpoint accepted")
		}
	})
}
