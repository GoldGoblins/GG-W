//go:build !js

package main

import (
	"bytes"
	"context"
	"encoding/hex"
	"io"
	"os"
	"path/filepath"
	"testing"
	"time"

	abci "github.com/cometbft/cometbft/abci/types"
	cmted "github.com/cometbft/cometbft/crypto/ed25519"
	cmtjson "github.com/cometbft/cometbft/libs/json"
	cmtproto "github.com/cometbft/cometbft/proto/tendermint/types"
	"github.com/cometbft/cometbft/types"
)

func TestOwnedRecoveryFloorOrdinaryValidatorKeepsSignerClosedDuringCatchup(t *testing.T) {
	app, boot, floor, blocks, originals, observer := recoveryFloorOrdinaryFixture(t)
	_, keys, _ := publicProtocolFixture(t)
	member := boot.Genesis.Protocol.Committee.Members[0]
	validator := keys[member.ValidatorKey]
	boot.ValidatorSeed = hex.EncodeToString(validator.Seed())
	boot.NodeSeed = hex.EncodeToString(keys[member.NodeKey].Seed())
	boot.public.Role = "VALIDATOR"
	boot.public.ValidatorSeed = boot.ValidatorSeed
	boot.public.NodeSeed = boot.NodeSeed
	startup, recovery := nativeRecoveryTestContext(t, io.Discard, "SDK_START")
	ctx, cancel := context.WithTimeout(startup, 5*time.Second)
	defer cancel()
	if err := recovery.sealSDKRecovery(0); err != nil {
		t.Fatal(err)
	}
	data := filepath.Join(boot.Root, "data")
	if err := os.Mkdir(data, 0700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(data, "priv_validator_state.json")
	chain := boot.Genesis.ChainID
	signer, err := initializeSafePV(cmted.PrivKey(validator), path, chain)
	if err != nil {
		t.Fatal(err)
	}
	// Make an actual pre-existing signing record at the next local height.
	first := originals.LoadBlockMeta(1)
	vote := &cmtproto.Vote{Type: cmtproto.PrevoteType, Height: 1, BlockID: first.BlockID.ToProto(), Timestamp: first.Header.Time}
	if err = signer.SignVote(chain, vote); err != nil {
		t.Fatal(err)
	}
	before, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	identity, err := os.Stat(path)
	if err != nil {
		t.Fatal(err)
	}
	if canOwnedRecoveryNodeCatchup(ctx, boot, app, floor, blocks, signer) ||
		canOwnedRecoveryNodeCatchup(ctx, boot, app, floor, blocks, observer) {
		t.Fatal("only the closed validator signer may enter validator catch-up")
	}
	signer.recovery = startup
	if canOwnedRecoveryNodeCatchup(ctx, boot, app, floor, blocks, signer) {
		t.Fatal("signer from another startup context accepted")
	}
	signer.recovery = ctx
	if err = checkOwnedRecoverySigner(signer, boot.Root, chain, blocks.Height()+1, false); err != nil {
		t.Fatal(err)
	}
	foreign := boot
	foreign.ValidatorSeed = hex.EncodeToString(keys[boot.Genesis.Protocol.Committee.Members[1].ValidatorKey].Seed())
	foreignPublic := *boot.public
	foreignPublic.ValidatorSeed = foreign.ValidatorSeed
	foreign.public = &foreignPublic
	if canOwnedRecoveryNodeCatchup(ctx, foreign, app, floor, blocks, signer) {
		t.Fatal("signer crossed its boot identity")
	}
	signer.recoveryReady = true
	if canOwnedRecoveryNodeCatchup(ctx, boot, app, floor, blocks, signer) {
		t.Fatal("enabled signer entered catch-up")
	}
	signer.recoveryReady = false
	if !canOwnedRecoveryNodeCatchup(ctx, boot, app, floor, blocks, signer) {
		t.Fatal("guarded validator could not catch up to its remote floor")
	}
	assertClosed := func() {
		t.Helper()
		if err := signer.SignVote(chain, &cmtproto.Vote{Type: cmtproto.PrevoteType, Height: blocks.Height() + 1}); err == nil || err.Error() != "GG_SIGN_RECOVERY_NOT_READY" {
			t.Fatal("vote did not hit the recovery gate", err)
		}
		if err := signer.SignProposal(chain, &cmtproto.Proposal{Height: blocks.Height() + 1}); err == nil || err.Error() != "GG_SIGN_RECOVERY_NOT_READY" {
			t.Fatal("proposal did not hit the recovery gate", err)
		}
		after, err := os.ReadFile(path)
		info, statErr := os.Stat(path)
		if err != nil || statErr != nil || !os.SameFile(identity, info) || !bytes.Equal(after, before) {
			t.Fatal("catch-up changed the protected signing journal", err, statErr)
		}
	}
	assertClosed()
	done := make(chan error, 1)
	go func() { done <- waitOwnedRecoveryNodeFloor(ctx, app, floor, blocks, 0) }()
	client, err := newOwnedLedgerClientCreator(app, ctx).NewABCIClient()
	if err != nil {
		t.Fatal(err)
	}
	set := validatorSet(boot.Genesis)
	for height := int64(1); height <= floor.height; height++ {
		block := originals.LoadBlock(height)
		commit := originals.LoadSeenCommit(height)
		encoded, err := cmtjson.Marshal(&types.SignedHeader{Header: &block.Header, Commit: commit})
		if err != nil {
			t.Fatal(err)
		}
		if _, err = verifyHeaderWithSets(encoded, boot.Genesis, set, set); err != nil {
			t.Fatal("received block is not quorum signed", err)
		}
		parts, err := block.MakePartSet(types.BlockPartSizeBytes)
		if err != nil {
			t.Fatal(err)
		}
		blocks.SaveBlock(block, parts, commit)
		if height < floor.height {
			txs := make([][]byte, len(block.Txs))
			for index, tx := range block.Txs {
				txs[index] = tx
			}
			if _, err = client.FinalizeBlock(ctx, &abci.RequestFinalizeBlock{Height: height, Time: block.Time, Txs: txs}); err != nil {
				t.Fatal(err)
			}
			if _, err = client.Commit(ctx, &abci.RequestCommit{}); err != nil {
				t.Fatal(err)
			}
			if !bytes.Equal(mustOwnedFloorRoot(app.state.StateRoot), originals.LoadBlock(height+1).AppHash) {
				t.Fatal("executed application state does not match the certified block")
			}
			select {
			case err = <-done:
				t.Fatal("ready before exact floor", err)
			default:
			}
		}
		assertClosed()
	}
	if err = <-done; err != nil {
		t.Fatal("guarded catch-up did not reach the exact floor", err)
	}
	assertClosed() // Reaching the floor alone cannot release signing before PREPARED and its ACK.
}
