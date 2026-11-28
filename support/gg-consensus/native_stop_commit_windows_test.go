//go:build windows && !js

package main

// Real four-validator SDK consensus in disposable roots. The only interception
// is an in-process, test-only wrapper around the actual synchronous app-store
// write: no protocol payload, certificate, state or signer rule is substituted.
import (
	"bufio"
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	cmted "github.com/cometbft/cometbft/crypto/ed25519"
	"github.com/syndtr/goleveldb/leveldb"
	"golang.org/x/sys/windows"
)

const nativeStopCommitChildEnv = "GG_PRIVATE_NATIVE_STOP_COMMIT_CHILD"
const nativeStopCommitGateEnv = "GG_PRIVATE_NATIVE_STOP_COMMIT_GATE"

func nativeStopCommitChild() (failure error) {
	ctx, _, _, finish, err := ownedRecoveryLifetime(os.Stdin, os.Getppid())
	if err != nil {
		return err
	}
	defer func() {
		if err := finish(); err != nil && failure == nil {
			failure = err
		}
	}()
	raw, err := io.ReadAll(io.LimitReader(os.Stdin, 65537))
	if err != nil || len(raw) > 65536 {
		return errors.New("GG_NATIVE_STOP_TEST_BOOTSTRAP")
	}
	gate := os.Getenv(nativeStopCommitGateEnv)
	return runNodeWithOwnedLedger(raw, os.Getppid(), nil, ctx, func(app *Ledger) {
		if gate == "" {
			return
		}
		backend := app.financial.(*financialNativeApplication)
		store := backend.store
		original := store.write
		var entered atomic.Bool
		store.write = func(batch *leveldb.Batch) error {
			if !entered.CompareAndSwap(false, true) {
				return original(batch)
			}
			height := []byte(strconv.FormatInt(store.head.State.Height+1, 10))
			if err := os.WriteFile(filepath.Join(gate, "entered"), height, 0600); err != nil {
				return err
			}
			deadline := time.NewTimer(8 * time.Second)
			defer deadline.Stop()
			tick := time.NewTicker(time.Millisecond)
			defer tick.Stop()
			for {
				if _, err := os.Stat(filepath.Join(gate, "release")); err == nil {
					break
				}
				select {
				case <-ctx.Done():
					return errors.New("GG_NATIVE_STOP_TEST_COMMIT_CANCELLED")
				case <-deadline.C:
					return errors.New("GG_NATIVE_STOP_TEST_COMMIT_GATE_TIMEOUT")
				case <-tick.C:
				}
			}
			if ctx.Err() != nil {
				return errors.New("GG_NATIVE_STOP_TEST_COMMIT_CANCELLED")
			}
			if err := original(batch); err != nil {
				return err
			}
			return os.WriteFile(filepath.Join(gate, "committed"), height, 0600)
		}
		go func() {
			select {
			case <-nativeStopControlRequests(ctx):
				_ = os.WriteFile(filepath.Join(gate, "event_seen"), []byte("READY_STOP_REQUEST_CONTEXT_LIVE"), 0600)
			case <-ctx.Done():
			}
		}()
	})
}

func TestNativeStopSDKCommitChild(t *testing.T) {
	if os.Getenv(nativeStopCommitChildEnv) != "1" {
		return
	}
	if nativeStopCommitChild() != nil {
		os.Exit(1)
	}
	os.Exit(0)
}

type nativeStopActiveSDK struct {
	command  *exec.Cmd
	input    io.WriteCloser
	output   io.ReadCloser
	done     chan error
	event    windows.Handle
	terminal bool
}

func nativeStopStartActiveSDK(t *testing.T, ctx context.Context, public nativePublicBootstrap, gate string) *nativeStopActiveSDK {
	t.Helper()
	parent, child := nativeStopSDKEvents(t)
	command := exec.CommandContext(ctx, os.Args[0], "-test.run=^TestNativeStopSDKCommitChild$", "-test.v=false")
	command.SysProcAttr = &syscall.SysProcAttr{CreationFlags: 0x08000000, AdditionalInheritedHandles: []syscall.Handle{syscall.Handle(child)}}
	for _, entry := range os.Environ() {
		key, _, _ := strings.Cut(entry, "=")
		if !strings.EqualFold(key, nativeStopEventEnvName) && !strings.EqualFold(key, nativeStopCommitChildEnv) && !strings.EqualFold(key, nativeStopCommitGateEnv) {
			command.Env = append(command.Env, entry)
		}
	}
	command.Env = append(command.Env, nativeStopCommitChildEnv+"=1", nativeStopCommitGateEnv+"="+gate, nativeStopEventEnvName+"="+strconv.FormatUint(uint64(child), 10))
	input, err := command.StdinPipe()
	if err != nil {
		_ = windows.CloseHandle(child)
		t.Fatal(err)
	}
	output, err := command.StdoutPipe()
	if err != nil {
		_ = input.Close()
		_ = windows.CloseHandle(child)
		t.Fatal(err)
	}
	if err = command.Start(); err != nil {
		_ = input.Close()
		_ = output.Close()
		_ = windows.CloseHandle(child)
		t.Fatal(err)
	}
	if err = windows.CloseHandle(child); err != nil {
		_ = command.Process.Kill()
		_ = command.Wait()
		t.Fatal(err)
	}
	active := &nativeStopActiveSDK{command: command, input: input, output: output, done: make(chan error, 1), event: parent}
	go func() { active.done <- command.Wait() }()
	t.Cleanup(func() {
		_ = input.Close()
		_ = output.Close()
		if !active.terminal {
			_ = command.Process.Kill()
			select {
			case <-active.done:
				active.terminal = true
			case <-time.After(3 * time.Second):
				t.Error("owned SDK test child remained pending")
			}
		}
	})
	if _, err = input.Write(ownedRestoreCanonical(public)); err != nil {
		t.Fatal(err)
	}
	if err = input.Close(); err != nil {
		t.Fatal(err)
	}
	var ready map[string]json.RawMessage
	if err = readOwnedRestoreFrame(bufio.NewReaderSize(output, ownedRestoreFrameMax), &ready); err != nil {
		t.Fatal("actual SDK READY", err)
	}
	if string(ready["schema"]) != `"gg.consensus.protocol-ready.v1"` || string(ready["consensus_signing"]) != "true" || string(ready["stop_control"]) != `"WINDOWS_EVENT_V1"` {
		t.Fatal("actual SDK validator/control READY mismatch")
	}
	return active
}

func nativeStopWaitFile(t *testing.T, ctx context.Context, path string, deadline time.Time) []byte {
	t.Helper()
	for time.Now().Before(deadline) {
		if raw, err := os.ReadFile(path); err == nil {
			return raw
		}
		select {
		case <-ctx.Done():
			t.Fatal("test context ended")
		case <-time.After(2 * time.Millisecond):
		}
	}
	t.Fatal("actual SDK commit/control marker absent", filepath.Base(path))
	return nil
}

func nativeStopActiveTerminal(t *testing.T, active *nativeStopActiveSDK, deadline time.Time) {
	t.Helper()
	timer := time.NewTimer(time.Until(deadline))
	defer timer.Stop()
	select {
	case err := <-active.done:
		active.terminal = true
		if err != nil || active.command.ProcessState == nil || !active.command.ProcessState.Success() {
			t.Fatal("active SDK normal event exit failed", err)
		}
	case <-timer.C:
		t.Fatal("active SDK normal stop exceeded shared grace")
	}
}

func nativeStopValidatorBootstraps(t *testing.T, base string, genesis Genesis, anchor string, keys map[string]ed25519.PrivateKey) []nativePublicBootstrap {
	t.Helper()
	members := genesis.Protocol.Committee.Members
	publics := make([]nativePublicBootstrap, len(members))
	ports := map[int]bool{}
	port := func() int {
		for {
			value := ownedRestoreFreePort(t)
			if !ports[value] {
				ports[value] = true
				return value
			}
		}
	}
	for i, member := range members {
		fresh := true
		publics[i] = nativePublicBootstrap{ExpectedFresh: &fresh, Genesis: genesis, GenesisHash: anchor,
			ListenHost: "127.0.0.1", MaxInbound: len(members) - 1, MaxOutbound: len(members) - 1, NodeSeed: hex.EncodeToString(keys[member.NodeKey].Seed()),
			Role: "VALIDATOR", Root: filepath.Join(base, fmt.Sprintf("node%d", i)), Schema: nativePublicBootstrapSchema,
			ValidatorSeed: hex.EncodeToString(keys[member.ValidatorKey].Seed()), P2PPort: port(), RPCPort: port()}
	}
	for i := range publics {
		for j, member := range members {
			if i != j {
				publics[i].Peers = append(publics[i].Peers, Peer{ID: membershipNodeID(member.NodeKey), Host: "127.0.0.1", Port: publics[j].P2PPort})
			}
		}
	}
	return publics
}

func TestNativeStopSDKActiveCommitCompletesBeforeColdReopen(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 90*time.Second)
	defer cancel()
	model, keys, _ := publicProtocolFixture(t)
	base := t.TempDir()
	gate := filepath.Join(base, "gate")
	if err := os.Mkdir(gate, 0700); err != nil {
		t.Fatal(err)
	}
	publics := nativeStopValidatorBootstraps(t, base, model.genesis, model.anchor, keys)
	active := make([]*nativeStopActiveSDK, len(publics))
	for i := range publics {
		selected := ""
		if i == 0 {
			selected = gate
		}
		active[i] = nativeStopStartActiveSDK(t, ctx, publics[i], selected)
	}
	heightRaw := nativeStopWaitFile(t, ctx, filepath.Join(gate, "entered"), time.Now().Add(25*time.Second))
	height, err := strconv.ParseInt(string(heightRaw), 10, 64)
	if err != nil || height < 1 {
		t.Fatal("commit admission height")
	}
	started := time.Now()
	deadline := started.Add(4 * time.Second)
	if err = windows.SetEvent(active[0].event); err != nil {
		t.Fatal(err)
	}
	seen := nativeStopWaitFile(t, ctx, filepath.Join(gate, "event_seen"), started.Add(time.Second))
	if string(seen) != "READY_STOP_REQUEST_CONTEXT_LIVE" {
		t.Fatal("ordinary event not observed")
	}
	select {
	case <-active[0].done:
		active[0].terminal = true
		t.Fatal("SDK exited before admitted commit was released")
	default:
	}
	if _, err = os.Stat(filepath.Join(gate, "committed")); !os.IsNotExist(err) {
		t.Fatal("gate did not hold actual synchronous commit")
	}
	if err = os.WriteFile(filepath.Join(gate, "release"), nil, 0600); err != nil {
		t.Fatal(err)
	}
	nativeStopActiveTerminal(t, active[0], deadline)
	if raw := nativeStopWaitFile(t, ctx, filepath.Join(gate, "committed"), deadline); !bytes.Equal(raw, heightRaw) {
		t.Fatal("different commit selected")
	}
	// Stop all remaining exact children before any cold-open, with one grace.
	deadline = time.Now().Add(4 * time.Second)
	for _, child := range active[1:] {
		if windows.SetEvent(child.event) != nil {
			t.Fatal("remaining owned event")
		}
	}
	for _, child := range active[1:] {
		nativeStopActiveTerminal(t, child, deadline)
	}
	cold, err := newFinancialLedger(model.genesis, model.anchor, publics[0].Root, false)
	if err != nil {
		t.Fatal("cold full replay after active commit", err)
	}
	want := canonical(cold.state)
	if cold.state.Height < height {
		_ = cold.Close()
		t.Fatal("admitted SDK commit missing after normal stop")
	}
	if err = cold.Close(); err != nil {
		t.Fatal(err)
	}
	member := model.genesis.Protocol.Committee.Members[0]
	if _, err = newSafePV(cmted.PrivKey(keys[member.ValidatorKey]), filepath.Join(publics[0].Root, "data", "priv_validator_state.json"), model.genesis.ChainID); err != nil {
		t.Fatal("cold authentic signer after commit", err)
	}
	fresh := false
	publics[0].ExpectedFresh = &fresh
	publics[0].P2PPort, publics[0].RPCPort = ownedRestoreFreePort(t), ownedRestoreFreePort(t)
	// Other original fixture SDKs are now terminal. This owned restart performs
	// real SDK/app/signer cross-checks and the unchanged prepared ACK/EOF gates.
	nativeStopSDKNormalRun(t, ctx, publics[0], ownedRecoveryFloor{}, strings.Repeat("c", 32), nil)
	cold, err = newFinancialLedger(model.genesis, model.anchor, publics[0].Root, false)
	if err != nil {
		t.Fatal("second exact cold ledger", err)
	}
	defer cold.Close()
	if !bytes.Equal(canonical(cold.state), want) {
		t.Fatal("cold SDK restart changed committed ledger without quorum")
	}
	t.Logf("actual4-validator admitted commit height=%d completed after ordinary event; normal exit, authentic cold SDK/signer replay", height)
}
