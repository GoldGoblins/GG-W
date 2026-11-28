//go:build windows && !js

package main

// Actual disposable SDK processes. A normal event-driven exit must become
// kernel-terminal before the exact ledger and SafePV files are cold-opened.
import (
	"bufio"
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"testing"
	"time"

	cmted "github.com/cometbft/cometbft/crypto/ed25519"
	cmtproto "github.com/cometbft/cometbft/proto/tendermint/types"
	"github.com/cometbft/cometbft/types"
	"golang.org/x/sys/windows"
)

func nativeStopSDKEvents(t *testing.T) (windows.Handle, windows.Handle) {
	t.Helper()
	original, err := windows.CreateEvent(nil, 1, 0, nil)
	if err != nil {
		t.Fatal("create disposable event", err)
	}
	defer windows.CloseHandle(original)
	var parent, child windows.Handle
	if err = windows.DuplicateHandle(windows.CurrentProcess(), original, windows.CurrentProcess(), &parent, windows.EVENT_MODIFY_STATE, false, 0); err != nil {
		t.Fatal("signal-only duplicate", err)
	}
	t.Cleanup(func() { _ = windows.CloseHandle(parent) })
	if err = windows.DuplicateHandle(windows.CurrentProcess(), original, windows.CurrentProcess(), &child, windows.SYNCHRONIZE, true, 0); err != nil {
		t.Fatal("wait-only duplicate", err)
	}
	return parent, child
}

func nativeStopSDKNormalRun(t *testing.T, ctx context.Context, public nativePublicBootstrap, floor ownedRecoveryFloor, attempt string, beforeACK func(), afterREADY ...func()) {
	t.Helper()
	request := ownedProtocolStartRequest{Attempt: attempt, FloorHeight: floor.height, FloorBlock: floor.block}
	var observePrepared func(map[string]json.RawMessage)
	if beforeACK != nil {
		observePrepared = func(map[string]json.RawMessage) { beforeACK() }
	}
	nativeStopSDKNormalRunWithRequest(t, ctx, public, request, nil, observePrepared, afterREADY...)
}

func nativeStopSDKNormalRunWithRequest(t *testing.T, ctx context.Context, public nativePublicBootstrap, request ownedProtocolStartRequest,
	observeProgress, beforeACK func(map[string]json.RawMessage), afterREADY ...func()) {
	t.Helper()
	nativeStopSDKNormalRunWithFrames(t, ctx, public, request, observeProgress, beforeACK, nil, afterREADY...)
}

func nativeStopSDKNormalRunWithFrames(t *testing.T, ctx context.Context, public nativePublicBootstrap, request ownedProtocolStartRequest,
	observeProgress, beforeACK func(map[string]json.RawMessage), observeLiveCheckpoint func(ownedLiveCheckpointFrame), afterREADY ...func()) {
	t.Helper()
	if request.LiveCheckpoint != (observeLiveCheckpoint != nil) {
		t.Fatal("missing fixture live checkpoint observation")
	}
	parent, childEvent := nativeStopSDKEvents(t)
	command := exec.CommandContext(ctx, os.Args[0], "-test.run=^TestOwnedRecoveryFloorSDKChild$", "-test.v=false")
	command.SysProcAttr = &syscall.SysProcAttr{CreationFlags: 0x08000000,
		AdditionalInheritedHandles: []syscall.Handle{syscall.Handle(childEvent)}}
	for _, entry := range os.Environ() {
		key, _, _ := strings.Cut(entry, "=")
		if !strings.EqualFold(key, nativeStopEventEnvName) && !strings.EqualFold(key, "GG_PRIVATE_RECOVERY_FLOOR_CHILD") {
			command.Env = append(command.Env, entry)
		}
	}
	command.Env = append(command.Env, "GG_PRIVATE_RECOVERY_FLOOR_CHILD=1",
		nativeStopEventEnvName+"="+strconv.FormatUint(uint64(childEvent), 10))
	input, err := command.StdinPipe()
	if err != nil {
		_ = windows.CloseHandle(childEvent)
		t.Fatal(err)
	}
	output, err := command.StdoutPipe()
	if err != nil {
		_ = input.Close()
		_ = windows.CloseHandle(childEvent)
		t.Fatal(err)
	}
	if err = command.Start(); err != nil {
		_ = input.Close()
		_ = output.Close()
		_ = windows.CloseHandle(childEvent)
		t.Fatal("start exact disposable SDK child", err)
	}
	if err = windows.CloseHandle(childEvent); err != nil {
		_ = command.Process.Kill()
		_ = command.Wait()
		t.Fatal("close parent wait duplicate", err)
	}
	done := make(chan error, 1)
	go func() { done <- command.Wait() }()
	terminal := false
	defer func() {
		_ = input.Close()
		_ = output.Close()
		if !terminal {
			// This fallback is only failed-test cleanup. It can never pass the
			// normal READY/event acceptance below or claim storage-close success.
			_ = command.Process.Kill()
			select {
			case <-done:
			case <-time.After(3 * time.Second):
				t.Error("forced disposable child cleanup remained pending")
			}
		}
	}()
	request.Schema = "gg.native.owned-protocol-start.v1"
	request.Bootstrap = ownedRestoreCanonical(public)
	if err = writeOwnedRestoreFrame(input, request); err != nil {
		t.Fatal("unchanged bootstrap frame", err)
	}
	reader := bufio.NewReaderSize(output, ownedRestoreFrameMax)
	prepared, ready := false, false
	for !ready {
		var frame map[string]json.RawMessage
		if err = readOwnedRestoreFrame(reader, &frame); err != nil {
			t.Fatal("actual event-bound SDK pipe", err)
		}
		var schema string
		if json.Unmarshal(frame["schema"], &schema) != nil {
			t.Fatal("invalid disposable SDK frame", string(frame["error"]))
		}
		switch schema {
		case "gg.native.owned-recovery-progress.v1":
			if prepared {
				t.Fatal("progress after prepared")
			}
			if observeProgress != nil {
				observeProgress(frame)
			}
		case "gg.consensus.protocol-prepared.v1":
			if prepared || string(frame["stop_control"]) != `"WINDOWS_EVENT_V1"` || string(frame["consensus_signing"]) != "false" {
				t.Fatal("prepared control/signer gate")
			}
			prepared = true
			if marker, present := frame["startup_audit_used"]; present &&
				(!request.CheckpointAudit || request.StartupAudit == nil || string(marker) != "true") {
				t.Fatal("unbound startup audit use attestation")
			}
			if _, present := frame["checkpoint_audit"]; present && !request.CheckpointAudit {
				t.Fatal("unrequested checkpoint audit attestation")
			}
			if marker, present := frame["live_checkpoint"]; present != request.LiveCheckpoint || present && string(marker) != "true" {
				t.Fatal("PREPARED did not bind the requested live checkpoint capability")
			}
			if beforeACK != nil {
				beforeACK(frame)
			}
			ack := ownedRecoveryStartAck{Schema: "gg.native.owned-recovery-start-ack.v1", Attempt: request.Attempt,
				PID: command.Process.Pid, Anchor: public.GenesisHash, Root: public.Root, Profile: json.RawMessage("null")}
			if err = writeOwnedRestoreFrame(input, ack); err != nil {
				t.Fatal("unchanged prepared ACK", err)
			}
			if err = input.Close(); err != nil {
				t.Fatal("unchanged input EOF", err)
			}
		case "gg.consensus.protocol-ready.v1":
			if !prepared || string(frame["stop_control"]) != `"WINDOWS_EVENT_V1"` || string(frame["role"]) != strconv.Quote(public.Role) || string(frame["consensus_signing"]) != strconv.FormatBool(public.Role == "VALIDATOR") {
				t.Fatal("ready role/control identity")
			}
			if frame["checkpoint_audit"] != nil || frame["startup_audit_used"] != nil || frame["live_checkpoint"] != nil {
				t.Fatal("legacy READY contains a PREPARED-only attestation")
			}
			ready = true
		default:
			t.Fatal("SDK startup did not reach normal READY", schema)
		}
	}
	client := &http.Client{Timeout: 3 * time.Second}
	response, err := client.Get(fmt.Sprintf("http://127.0.0.1:%d/status", public.RPCPort))
	if err != nil {
		t.Fatal("actual READY listener", err)
	}
	body, readErr := io.ReadAll(io.LimitReader(response.Body, 65537))
	_ = response.Body.Close()
	client.CloseIdleConnections()
	var status struct {
		Result struct {
			NodeInfo      struct{ ID, Network string } `json:"node_info"`
			ValidatorInfo struct {
				Address string `json:"address"`
				PubKey  struct {
					Value string `json:"value"`
				} `json:"pub_key"`
				VotingPower string `json:"voting_power"`
			} `json:"validator_info"`
			SyncInfo struct {
				Height     string `json:"latest_block_height"`
				CatchingUp bool   `json:"catching_up"`
			} `json:"sync_info"`
		} `json:"result"`
	}
	seed, _ := hex.DecodeString(public.NodeSeed)
	nodeID := membershipNodeID(publicFixtureAddress(ed25519.NewKeyFromSeed(seed)))
	if readErr != nil || len(body) > 65536 || json.Unmarshal(body, &status) != nil || status.Result.NodeInfo.Network != public.Genesis.ChainID || status.Result.NodeInfo.ID != nodeID {
		t.Fatal("actual SDK status binding")
	}
	wantPower := "0"
	if public.Role == "VALIDATOR" {
		wantPower = "1"
		validatorSeed, _ := hex.DecodeString(public.ValidatorSeed)
		validatorKey := cmted.PubKey(ed25519.NewKeyFromSeed(validatorSeed)[32:])
		statusKey, keyErr := base64.StdEncoding.DecodeString(status.Result.ValidatorInfo.PubKey.Value)
		if keyErr != nil || !bytes.Equal(statusKey, validatorKey) || !strings.EqualFold(status.Result.ValidatorInfo.Address, hex.EncodeToString(validatorKey.Address())) {
			t.Fatal("actual validator RPC public-key/address binding")
		}
		// This isolated fixture deliberately has no quorum. Upstream Status
		// queries validators at block-store height (zero) during initial sync,
		// so no validator power exists there yet; the exact public key above
		// and the READY/SafePV gates still bind the real validator identity.
		if status.Result.SyncInfo.Height == "0" && status.Result.SyncInfo.CatchingUp {
			wantPower = "0"
		}
	}
	if status.Result.ValidatorInfo.VotingPower != wantPower {
		t.Fatal("actual SDK role voting power")
	}
	for _, observe := range afterREADY {
		observe()
	}
	if observeLiveCheckpoint != nil {
		type liveOffer struct {
			frame ownedLiveCheckpointFrame
			err   error
		}
		offer := make(chan liveOffer, 1)
		go func() {
			var frame ownedLiveCheckpointFrame
			err := readOwnedRestoreFrame(reader, &frame)
			offer <- liveOffer{frame, err}
		}()
		wait, cancel := context.WithTimeout(ctx, 42*time.Second)
		defer cancel()
		select {
		case result := <-offer:
			frame := result.frame
			if result.err != nil || frame.Schema != ownedLiveCheckpointSchema || frame.Attempt != request.Attempt ||
				frame.PID != command.Process.Pid || frame.Audit == nil {
				t.Fatal("missing exact private post-READY checkpoint offer", result.err)
			}
			observeLiveCheckpoint(frame)
		case <-wait.Done():
			t.Fatal("live validator did not offer a checkpoint after READY", wait.Err())
		}
	}
	started := time.Now()
	if windows.SetEvent(parent) != nil || windows.SetEvent(parent) != nil {
		t.Fatal("signal exact manual-reset event")
	}
	select {
	case err = <-done:
		terminal = true
		if err != nil || command.ProcessState == nil || !command.ProcessState.Exited() || !command.ProcessState.Success() {
			t.Fatal("event stop was not a normal terminal SDK exit", err)
		}
	case <-time.After(4 * time.Second):
		t.Fatal("normal READY event stop exceeded original grace; forced fallback is not acceptance")
	}
	t.Logf("actual READY SDK event shutdown: terminal=true forced=false elapsed=%s", time.Since(started))
}

func nativeStopSDKPorts(t *testing.T, public nativePublicBootstrap) nativePublicBootstrap {
	t.Helper()
	public.P2PPort, public.RPCPort = ownedRestoreFreePort(t), ownedRestoreFreePort(t)
	for public.P2PPort == public.RPCPort {
		public.RPCPort = ownedRestoreFreePort(t)
	}
	public.Peers = append([]Peer(nil), public.Peers...)
	public.Peers[0].Port = ownedRestoreFreePort(t)
	return public
}

func TestNativeStopSDKReadyColdReopen(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 160*time.Second)
	defer cancel()
	t.Run("restored_replica", func(t *testing.T) {
		app, boot, floor := recoveryFloorRestoredFixture(t)
		want := canonical(app.state)
		if err := app.Close(); err != nil {
			t.Fatal(err)
		}
		for i := 0; i < 2; i++ {
			public := nativeStopSDKPorts(t, *boot.public)
			nativeStopSDKNormalRun(t, ctx, public, floor, fmt.Sprintf("%032x", i+1), nil)
			cold, err := newFinancialLedger(boot.Genesis, boot.GenesisHash, boot.Root, false)
			if err != nil {
				t.Fatal("cold exact signed-payment ledger", err)
			}
			if !bytes.Equal(canonical(cold.state), want) {
				_ = cold.Close()
				t.Fatal("signed-payment ledger changed")
			}
			if err = cold.Close(); err != nil {
				t.Fatal(err)
			}
			if _, err = os.Stat(filepath.Join(boot.Root, "data", "priv_validator_state.json")); !os.IsNotExist(err) {
				t.Fatal("replica acquired signer state")
			}
		}
	})
	t.Run("validator_signer", func(t *testing.T) {
		model, keys, _ := publicProtocolFixture(t)
		document := genesisDoc(model.genesis)
		validators := []*types.Validator{}
		for _, member := range document.Validators {
			validators = append(validators, types.NewValidator(member.PubKey, member.Power))
		}
		chosen := hex.EncodeToString(types.NewValidatorSet(validators).GetProposer().PubKey.Bytes())
		var own publicConsensusMember
		var peer publicConsensusMember
		for _, member := range model.genesis.Protocol.Committee.Members {
			if member.ValidatorKey == chosen {
				own = member
			} else {
				peer = member
			}
		}
		fresh := true
		public := nativePublicBootstrap{ExpectedFresh: &fresh, Genesis: model.genesis, GenesisHash: model.anchor,
			ListenHost: "127.0.0.1", MaxInbound: 0, MaxOutbound: 1, NodeSeed: hex.EncodeToString(keys[own.NodeKey].Seed()),
			Peers: []Peer{{ID: membershipNodeID(peer.NodeKey), Host: "127.0.0.1"}}, Role: "VALIDATOR", Root: filepath.Join(t.TempDir(), "v"),
			Schema: nativePublicBootstrapSchema, ValidatorSeed: hex.EncodeToString(keys[own.ValidatorKey].Seed())}
		public = nativeStopSDKPorts(t, public)
		nativeStopSDKNormalRun(t, ctx, public, ownedRecoveryFloor{}, strings.Repeat("a", 32), nil)
		path := filepath.Join(public.Root, "data", "priv_validator_state.json")
		key := cmted.PrivKey(keys[own.ValidatorKey])
		signer, err := newSafePV(key, path, public.Genesis.ChainID)
		if err != nil {
			t.Fatal("cold authentic SDK signer", err)
		}
		if signer.inner.LastSignState.Height == 0 {
			// If the immediate stop preceded consensus's first vote, prepare one
			// genuine fixture-only nil vote after terminality, never a payment.
			vote := &cmtproto.Vote{Type: cmtproto.PrevoteType, Height: 1, Round: 0, Timestamp: time.Unix(public.Genesis.GenesisTime+1, 0)}
			if err = signer.SignVote(public.Genesis.ChainID, vote); err != nil {
				t.Fatal("fixture signer history", err)
			}
		}
		retained, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		cold, err := newFinancialLedger(public.Genesis, public.GenesisHash, public.Root, false)
		if err != nil {
			t.Fatal("cold validator ledger", err)
		}
		want := canonical(cold.state)
		if err = cold.Close(); err != nil {
			t.Fatal(err)
		}
		fresh = false
		public = nativeStopSDKPorts(t, public)
		nativeStopSDKNormalRun(t, ctx, public, ownedRecoveryFloor{}, strings.Repeat("b", 32), func() {
			actual, e := os.ReadFile(path)
			if e != nil || !bytes.Equal(actual, retained) {
				t.Fatal("SDK cold load changed signer before prepared ACK")
			}
			if _, e = newSafePV(key, path, public.Genesis.ChainID); e != nil {
				t.Fatal("retained signature invalid", e)
			}
		})
		cold, err = newFinancialLedger(public.Genesis, public.GenesisHash, public.Root, false)
		if err != nil {
			t.Fatal("second cold validator ledger", err)
		}
		if !bytes.Equal(canonical(cold.state), want) {
			_ = cold.Close()
			t.Fatal("validator ledger changed without quorum")
		}
		if err = cold.Close(); err != nil {
			t.Fatal(err)
		}
		if _, err = newSafePV(key, path, public.Genesis.ChainID); err != nil {
			t.Fatal("post-stop signer history invalid", err)
		}
	})
}
