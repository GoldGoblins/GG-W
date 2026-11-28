//go:build windows && !js

package main

import (
	"bytes"
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	cmted "github.com/cometbft/cometbft/crypto/ed25519"
	cmtjson "github.com/cometbft/cometbft/libs/json"
	rpcclient "github.com/cometbft/cometbft/rpc/client"
	rpchttp "github.com/cometbft/cometbft/rpc/client/http"
	"golang.org/x/sys/windows"
)

// Verify the order, quorum and app state through each process's actual RPC.
func liveRecoveryTestFloor(ctx context.Context, rpc *rpchttp.HTTP, boot nativePublicBootstrap, height int64) (ownedRecoveryFloor, error) {
	floor, _, err := liveRecoveryTestCertificate(ctx, rpc, boot, height)
	return floor, err
}

func liveRecoveryTestCertificate(ctx context.Context, rpc *rpchttp.HTTP, boot nativePublicBootstrap, height int64) (ownedRecoveryFloor, *dagArchiveCertificate, error) {
	commit, err := rpc.Commit(ctx, &height)
	if err != nil {
		return ownedRecoveryFloor{}, nil, err
	}
	if commit == nil || commit.Header == nil || commit.Commit == nil || commit.Height != height {
		return ownedRecoveryFloor{}, nil, errors.New("missing requested commit")
	}
	result, err := rpc.ABCIQueryWithOptions(ctx, "/gg/state", nil, rpcclient.ABCIQueryOptions{Height: height - 1})
	if err != nil {
		return ownedRecoveryFloor{}, nil, err
	}
	var state State
	if result == nil || result.Response.Code != 0 || result.Response.Height != height-1 ||
		decodeStrict(result.Response.Value, &state) != nil || state.Height != height-1 {
		return ownedRecoveryFloor{}, nil, errors.New("missing committed application state")
	}
	raw, err := cmtjson.Marshal(&commit.SignedHeader)
	if err != nil {
		return ownedRecoveryFloor{}, nil, err
	}
	certificate := &dagArchiveCertificate{Schema: "gg.consensus.proof.v1", Genesis: boot.Genesis, GenesisHash: boot.GenesisHash,
		State: state, SignedHeader: raw}
	if _, err := verifyInput(certificate.packet()); err != nil {
		return ownedRecoveryFloor{}, nil, err
	}
	return ownedRecoveryFloor{height: height, block: hex.EncodeToString(commit.Commit.BlockID.Hash)}, certificate, nil
}

func waitLiveRecoveryTestFloor(t *testing.T, ctx context.Context, rpc *rpchttp.HTTP, boot nativePublicBootstrap, height int64) ownedRecoveryFloor {
	t.Helper()
	for {
		floor, err := liveRecoveryTestFloor(ctx, rpc, boot, height)
		if err == nil {
			return floor
		}
		select {
		case <-ctx.Done():
			t.Fatalf("quorum did not certify height %d: %v", height, err)
		case <-time.After(150 * time.Millisecond):
		}
	}
}

type liveRecoveryTestProgress struct {
	storeRecords      bool
	checkpointHeights int64
	replayedHeights   int64
}

func (progress *liveRecoveryTestProgress) observe(t *testing.T, frame map[string]json.RawMessage) {
	t.Helper()
	raw, ok := frame["step_progress"]
	if !ok {
		return
	}
	var step struct {
		Step  string `json:"step"`
		Done  int64  `json:"done"`
		Total int64  `json:"total"`
	}
	if decodeStrict(raw, &step) != nil || step.Total <= 0 || step.Done < 0 || step.Done > step.Total {
		t.Fatal("invalid measured owned startup progress")
	}
	if step.Step == "STORE_RECORDS" {
		progress.storeRecords = true
	}
	if step.Done == step.Total {
		switch step.Step {
		case "CHECKPOINT_HEIGHTS":
			progress.checkpointHeights = step.Done
		case "HISTORY_REPLAY":
			progress.replayedHeights = step.Done
		}
	}
}

func TestOwnedRecoveryQuorumDefersConsensusUntilAcknowledged(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	model, keys, _ := publicProtocolFixture(t)
	boots := nativeStopValidatorBootstraps(t, t.TempDir(), model.genesis, model.anchor, keys)
	client := &http.Client{Timeout: time.Second, Transport: &http.Transport{}}
	defer client.CloseIdleConnections()
	certified := make(chan ownedRecoveryFloor, len(boots))
	verified := make(chan struct{})
	var running sync.WaitGroup
	for index, boot := range boots {
		running.Add(1)
		go func() {
			defer running.Done()
			t.Run(fmt.Sprint(index), func(t *testing.T) {
				t.Cleanup(func() {
					if t.Failed() {
						cancel()
					}
				})
				rpc, err := rpchttp.NewWithClient(fmt.Sprintf("http://127.0.0.1:%d", boot.RPCPort), "/websocket", client)
				if err != nil {
					t.Fatal(err)
				}
				nativeStopSDKNormalRun(t, ctx, boot, ownedRecoveryFloor{}, strings.Repeat(fmt.Sprint(index+1), 32), func() {
					signerPath := filepath.Join(boot.Root, "data", "priv_validator_state.json")
					before, err := os.ReadFile(signerPath)
					if err != nil {
						t.Fatal(err)
					}
					prepared, stop := context.WithTimeout(ctx, 8*time.Second)
					defer stop()
					var connected time.Time
					ticker := time.NewTicker(100 * time.Millisecond)
					defer ticker.Stop()
					for connected.IsZero() || time.Since(connected) < 2*time.Second {
						status, err := rpc.Status(prepared)
						if err != nil || !status.SyncInfo.CatchingUp {
							t.Fatal("SDK left block sync before signer acknowledgement", err)
						}
						peers, err := rpc.NetInfo(prepared)
						if err == nil && peers.NPeers == len(boots)-1 {
							if connected.IsZero() {
								connected = time.Now()
							}
						} else {
							connected = time.Time{}
						}
						select {
						case <-prepared.Done():
							t.Fatal("quorum peers did not connect during PREPARED", prepared.Err())
						case <-ticker.C:
						}
					}
					after, err := os.ReadFile(signerPath)
					if err != nil || !bytes.Equal(before, after) {
						t.Fatal("signer journal changed before acknowledgement", err)
					}
				}, func() {
					certified <- waitLiveRecoveryTestFloor(t, ctx, rpc, boot, 2)
					select {
					case <-verified:
					case <-ctx.Done():
						t.Fatal(ctx.Err())
					}
				})
			})
		}()
	}
	defer running.Wait()
	defer close(verified)
	var first ownedRecoveryFloor
	for range boots {
		select {
		case floor := <-certified:
			if first.height == 0 {
				first = floor
			} else if floor != first {
				t.Fatal("validators did not certify the same block")
			}
		case <-ctx.Done():
			t.Fatal("quorum did not certify after the acknowledgements", ctx.Err())
		}
	}
}

func TestOwnedRecoveryValidatorReturnsThroughLiveP2P(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 130*time.Second)
	defer cancel()
	model, keys, _ := publicProtocolFixture(t)
	publics := nativeStopValidatorBootstraps(t, t.TempDir(), model.genesis, model.anchor, keys)
	lateIndex := len(publics) - 1
	late := publics[lateIndex]
	client := &http.Client{Timeout: 2 * time.Second, Transport: &http.Transport{}}
	defer client.CloseIdleConnections()
	newRPC := func(port int) *rpchttp.HTTP {
		t.Helper()
		rpc, err := rpchttp.NewWithClient(fmt.Sprintf("http://127.0.0.1:%d", port), "/websocket", client)
		if err != nil {
			t.Fatal("loopback RPC client", err)
		}
		return rpc
	}
	peerRPC, lateRPC := newRPC(publics[0].RPCPort), newRPC(late.RPCPort)
	active := make([]*nativeStopActiveSDK, lateIndex)
	// Stop a validator that has actually participated. Keep the other three
	// running continuously through its absence and ordinary owned restart.
	nativeStopSDKNormalRun(t, ctx, late, ownedRecoveryFloor{}, strings.Repeat("1", 32), nil, func() {
		for index := range active {
			active[index] = nativeStopStartActiveSDK(t, ctx, publics[index], "")
		}
		initial, stop := context.WithTimeout(ctx, 20*time.Second)
		defer stop()
		waitLiveRecoveryTestFloor(t, initial, lateRPC, late, 2)
	})
	cold, err := newFinancialLedger(late.Genesis, late.GenesisHash, late.Root, false)
	if err != nil {
		t.Fatal("cold open after ordinary stop", err)
	}
	offlineHeight := cold.state.Height
	if err = cold.Close(); err != nil || offlineHeight < 2 {
		t.Fatal("missing original committed state before rejoin", err)
	}
	signerPath := filepath.Join(late.Root, "data", "priv_validator_state.json")
	before, err := os.ReadFile(signerPath)
	if err != nil {
		t.Fatal("owned signer journal before rejoin", err)
	}
	identity, err := os.Stat(signerPath)
	if err != nil {
		t.Fatal("owned signer identity before rejoin", err)
	}
	key := cmted.PrivKey(keys[model.genesis.Protocol.Committee.Members[lateIndex].ValidatorKey])
	if _, err = newSafePV(key, signerPath, model.genesis.ChainID); err != nil {
		t.Fatal("authentic signer before rejoin", err)
	}

	floorHeight := offlineHeight + 2
	confirmed, stopConfirm := context.WithTimeout(ctx, 42*time.Second)
	// Block sync applies the floor block using its successor's LastCommit.
	waitLiveRecoveryTestFloor(t, confirmed, peerRPC, publics[0], floorHeight+1)
	floor := waitLiveRecoveryTestFloor(t, confirmed, peerRPC, publics[0], floorHeight)
	stopConfirm()
	t.Logf("three live validators advanced from stopped height=%d through verified successor=%d", offlineHeight, floorHeight+1)

	fresh := false
	late.ExpectedFresh = &fresh
	var certificate *dagArchiveCertificate
	nativeStopSDKNormalRun(t, ctx, late, floor, strings.Repeat("2", 32), func() {
		local, checked, err := liveRecoveryTestCertificate(ctx, lateRPC, late, floor.height)
		if err != nil || local != floor {
			t.Fatal("late validator did not verify the exact peer floor before owner ACK", err)
		}
		certificate = checked
		after, err := os.ReadFile(signerPath)
		info, statErr := os.Stat(signerPath)
		if err != nil || statErr != nil || !os.SameFile(identity, info) || !bytes.Equal(after, before) {
			t.Fatal("block synchronization changed the signing journal before owner ACK", err, statErr)
		}
	}, func() {
		resumed, stopResume := context.WithTimeout(ctx, 25*time.Second)
		defer stopResume()
		for {
			signer, err := newSafePV(key, signerPath, model.genesis.ChainID)
			if err == nil && signer.inner.LastSignState.Height > floor.height && signer.inner.LastSignState.Step >= 2 {
				t.Logf("late validator verified peer floor=%d and resumed authenticated voting at height=%d", floor.height, signer.inner.LastSignState.Height)
				return
			}
			select {
			case <-resumed.Done():
				t.Fatal("late validator did not resume authentic voting above its peer floor", err)
			case <-time.After(150 * time.Millisecond):
			}
		}
	})

	t.Run("automatic_checkpoint_on_ordinary_owned_restart", func(t *testing.T) {
		cacheFile := filepath.Join(filepath.Dir(late.Root), financialCheckpointCacheFile)
		check := func(mode string, expected ownedRecoveryFloor, expectedCertificate *dagArchiveCertificate) {
			t.Helper()
			query, finish := context.WithTimeout(ctx, 3*time.Second)
			defer finish()
			for {
				result, err := lateRPC.ABCIQueryWithOptions(query, "/gg/protocol/local-history-status", nil, rpcclient.ABCIQueryOptions{})
				if err == nil && result != nil && result.Response.Code == 0 {
					var status map[string]any
					if decodeStrict(result.Response.Value, &status) != nil || status["mode"] != mode ||
						status["checkpoint_trusted"] != (mode == "CHECKPOINT_AND_SUFFIX") {
						t.Fatalf("ordinary owned restart mode: got %v, want %s", status["mode"], mode)
					}
					break
				}
				select {
				case <-query.Done():
					t.Fatal("local history status unavailable after READY", err)
				case <-time.After(100 * time.Millisecond):
				}
			}
			local, verified, err := liveRecoveryTestCertificate(ctx, lateRPC, late, expected.height)
			if err != nil || local != expected || !bytes.Equal(canonical(verified.State), canonical(expectedCertificate.State)) {
				t.Fatal("owned restart changed the quorum-certified application state", err)
			}
		}
		if _, err := os.Stat(cacheFile); !os.IsNotExist(err) {
			t.Fatal("unexpected cache before first certificate-bearing restart", err)
		}
		var audit ownedFinancialCheckpointAudit
		var newerFloor ownedRecoveryFloor
		var newerCertificate *dagArchiveCertificate
		var coldProgress liveRecoveryTestProgress
		prime := ownedProtocolStartRequest{Attempt: strings.Repeat("3", 32), FloorHeight: floor.height,
			FloorBlock: floor.block, CheckpointCertificate: ownedRestoreCanonical(certificate), CheckpointAudit: true, StepProgress: true}
		nativeStopSDKNormalRunWithRequest(t, ctx, late, prime, func(frame map[string]json.RawMessage) {
			coldProgress.observe(t, frame)
		}, func(frame map[string]json.RawMessage) {
			if frame["startup_audit_used"] != nil || decodeStrict(frame["checkpoint_audit"], &audit) != nil ||
				!audit.validFor(late.GenesisHash, late.Genesis.FinancialDAG.hash(), floor) ||
				audit.CertificateHeight != floor.height || audit.CertificateBlock != floor.block || audit.StateRoot != certificate.State.StateRoot {
				t.Fatal("first PREPARED did not offer the exact protected audit")
			}
			raw, err := os.ReadFile(cacheFile)
			cache, cacheErr := readFinancialCheckpointCache(late.Root)
			if err != nil || cacheErr != nil || hashHex(raw) != audit.CacheSHA256 ||
				!bytes.Equal(canonical(cache.Checkpoint.Certificate.State), canonical(certificate.State)) {
				t.Fatal("PREPARED offered an audit before its exact cache was durable", err, cacheErr)
			}
		}, func() {
			check("FULL_REPLAY", floor, certificate)
			if !coldProgress.storeRecords {
				t.Fatal("full audit did not inspect the original stored records")
			}
			progress, stop := context.WithTimeout(ctx, 25*time.Second)
			defer stop()
			newerHeight := floor.height + 2
			waitLiveRecoveryTestFloor(t, progress, lateRPC, late, newerHeight)
			var err error
			newerFloor, newerCertificate, err = liveRecoveryTestCertificate(progress, lateRPC, late, newerHeight)
			if err != nil || newerFloor.height != newerHeight || newerCertificate.State.StateRoot == certificate.State.StateRoot {
				t.Fatal("validator did not certify a later suffix before event stop", err)
			}
		})

		warmSigner, err := newSafePV(key, signerPath, model.genesis.ChainID)
		warmBytes, readErr := os.ReadFile(signerPath)
		warmIdentity, statErr := os.Stat(signerPath)
		if err != nil || readErr != nil || statErr != nil {
			t.Fatal("read exact signer after event stop", err, readErr, statErr)
		}
		var warmProgress liveRecoveryTestProgress
		warm := ownedProtocolStartRequest{Attempt: strings.Repeat("4", 32), FloorHeight: newerFloor.height,
			FloorBlock: newerFloor.block, CheckpointAudit: true, StepProgress: true, StartupAudit: &audit}
		nativeStopSDKNormalRunWithRequest(t, ctx, late, warm, func(frame map[string]json.RawMessage) {
			warmProgress.observe(t, frame)
		}, func(frame map[string]json.RawMessage) {
			if string(frame["startup_audit_used"]) != "true" || warmProgress.storeRecords ||
				warmProgress.checkpointHeights != newerFloor.height-audit.CertificateHeight ||
				warmProgress.replayedHeights < newerFloor.height-audit.CertificateHeight {
				t.Fatal("warm restart did not authenticate only the measured suffix", warmProgress)
			}
			after, err := os.ReadFile(signerPath)
			info, statErr := os.Stat(signerPath)
			if err != nil || statErr != nil || !os.SameFile(warmIdentity, info) || !bytes.Equal(after, warmBytes) {
				t.Fatal("warm restart changed the signer before ACK", err, statErr)
			}
		}, func() {
			check("CHECKPOINT_AND_SUFFIX", newerFloor, newerCertificate)
			deadline, stop := context.WithTimeout(ctx, 25*time.Second)
			defer stop()
			for {
				signer, err := newSafePV(key, signerPath, model.genesis.ChainID)
				if err == nil && signer.inner.LastSignState.Height > warmSigner.inner.LastSignState.Height &&
					signer.inner.LastSignState.Step >= 2 {
					t.Logf("owned warm restart verified %d checkpoint extensions, replayed %d local heights and resumed voting",
						warmProgress.checkpointHeights, warmProgress.replayedHeights)
					return
				}
				select {
				case <-deadline.Done():
					t.Fatal("warm validator did not resume authenticated voting", err)
				case <-time.After(150 * time.Millisecond):
				}
			}
		})

		badAudit := audit
		badAudit.CacheSHA256 = hashHex([]byte("different disposable cache"))
		invalid := warm
		invalid.Attempt, invalid.StartupAudit = strings.Repeat("5", 32), &badAudit
		var fallbackProgress liveRecoveryTestProgress
		nativeStopSDKNormalRunWithRequest(t, ctx, late, invalid, func(frame map[string]json.RawMessage) {
			fallbackProgress.observe(t, frame)
		}, func(frame map[string]json.RawMessage) {
			if frame["startup_audit_used"] != nil || !fallbackProgress.storeRecords ||
				fallbackProgress.checkpointHeights != newerFloor.height-1 {
				t.Fatal("wrong cache digest did not require full original checks", fallbackProgress)
			}
		}, func() {
			check("CHECKPOINT_AND_SUFFIX", newerFloor, newerCertificate)
		})
	})

	t.Run("live_checkpoint_offer_then_warm_restart", func(t *testing.T) {
		profileRoot := filepath.Dir(late.Root)
		candidatePath := filepath.Join(profileRoot, financialCheckpointCandidateFile)
		slotA := filepath.Join(profileRoot, "financial-checkpoint-cache-a.json")
		legacyPath := filepath.Join(profileRoot, financialCheckpointCacheFile)
		for _, path := range []string{candidatePath, slotA, filepath.Join(profileRoot, "financial-checkpoint-cache-b.json")} {
			if _, err := os.Stat(path); !os.IsNotExist(err) {
				t.Fatal("legacy requests unexpectedly created a versioned checkpoint", err)
			}
		}
		legacyBefore, err := os.ReadFile(legacyPath)
		if err != nil {
			t.Fatal("legacy checkpoint should still be usable before live negotiation", err)
		}
		baseline := waitLiveRecoveryTestFloor(t, ctx, peerRPC, publics[0], floor.height+2)
		live := ownedProtocolStartRequest{Attempt: strings.Repeat("6", 32), FloorHeight: baseline.height, FloorBlock: baseline.block,
			CheckpointAudit: true, LiveCheckpoint: true}
		var audited ownedFinancialCheckpointAudit
		var later ownedRecoveryFloor
		var laterCertificate *dagArchiveCertificate
		nativeStopSDKNormalRunWithFrames(t, ctx, late, live, nil, nil, func(frame ownedLiveCheckpointFrame) {
			audit := frame.Audit
			verified, block, err := checkedFinancialArchiveCertificate(frame.Certificate,
				financialArchiveCommand{Genesis: late.Genesis, GenesisHash: late.GenesisHash})
			checkpoint := ownedRecoveryFloor{height: verified.State.Height + 1, block: block}
			if err != nil || checkpoint.height <= baseline.height || audit.CertificateHeight != checkpoint.height ||
				!audit.validFor(late.GenesisHash, late.Genesis.FinancialDAG.hash(), checkpoint) || audit.StateRoot != verified.State.StateRoot {
				t.Fatal("live offer did not bind a later quorum-certified application state", err)
			}
			progress, stop := context.WithTimeout(ctx, 25*time.Second)
			defer stop()
			actualFloor, actual, err := liveRecoveryTestCertificate(progress, lateRPC, late, checkpoint.height)
			if err != nil || actualFloor != checkpoint || !bytes.Equal(canonical(actual.State), canonical(verified.State)) {
				t.Fatal("unsolicited certificate differs from the same height on the live validator", err)
			}
			candidate, err := readFinancialCheckpointCacheSlot(late.Root, financialCheckpointCandidateFile, audit.CacheSHA256)
			if err != nil || !audit.matchesCache(candidate) ||
				!bytes.Equal(canonical(candidate.Checkpoint.Certificate.State), canonical(verified.State)) {
				t.Fatal("live offer has no exact staged cache", err)
			}
			if _, err := readOwnedFinancialCheckpointCache(late.Root, audit.CacheSHA256); err == nil {
				t.Fatal("staged live cache was selectable before owner publication")
			}
			// Exercise the same fixed-slot handoff as the external owner. The
			// Python profile tests cover the signed pointer's crash atomicity.
			if err := os.Rename(candidatePath, slotA); err != nil {
				t.Fatal("promote the exact offered candidate into the owner's inactive slot", err)
			}
			if promoted, err := readOwnedFinancialCheckpointCache(late.Root, audit.CacheSHA256); err != nil || !audit.matchesCache(promoted) {
				t.Fatal("owner slot does not supply the offered cache by its exact digest", err)
			}
			audited = *audit
			lateHeight := checkpoint.height + 2
			waitLiveRecoveryTestFloor(t, progress, lateRPC, late, lateHeight)
			later, laterCertificate, err = liveRecoveryTestCertificate(progress, lateRPC, late, lateHeight)
			if err != nil || later.height != lateHeight || laterCertificate.State.StateRoot == verified.State.StateRoot {
				t.Fatal("validator did not keep certifying new state after its live offer", err)
			}
			t.Logf("SDK offered a durable live checkpoint at height=%d and certified through height=%d before normal stop",
				checkpoint.height, later.height)
		})

		var restarted liveRecoveryTestProgress
		resume := ownedProtocolStartRequest{Attempt: strings.Repeat("7", 32), FloorHeight: later.height, FloorBlock: later.block,
			CheckpointAudit: true, StepProgress: true, StartupAudit: &audited}
		nativeStopSDKNormalRunWithRequest(t, ctx, late, resume, func(frame map[string]json.RawMessage) {
			restarted.observe(t, frame)
		}, func(frame map[string]json.RawMessage) {
			suffix := later.height - audited.CertificateHeight
			if string(frame["startup_audit_used"]) != "true" || restarted.storeRecords || restarted.checkpointHeights != suffix ||
				restarted.replayedHeights < suffix {
				t.Fatal("ordinary restart did not use the newly offered owner's cache and measured suffix", restarted)
			}
		}, func() {
			actualFloor, actual, err := liveRecoveryTestCertificate(ctx, lateRPC, late, later.height)
			if err != nil || actualFloor != later || !bytes.Equal(canonical(actual.State), canonical(laterCertificate.State)) {
				t.Fatal("restart changed the later quorum-certified state", err)
			}
			progress, stop := context.WithTimeout(ctx, 25*time.Second)
			defer stop()
			waitLiveRecoveryTestFloor(t, progress, lateRPC, late, later.height+2)
			t.Logf("warm SDK restart used the live owner slot, verified %d checkpoint extensions and replayed %d local heights",
				restarted.checkpointHeights, restarted.replayedHeights)
		})
		legacyAfter, err := os.ReadFile(legacyPath)
		if err != nil || !bytes.Equal(legacyBefore, legacyAfter) {
			t.Fatal("live handoff replaced the legacy recovery cache", err)
		}
	})

	deadline := time.Now().Add(4 * time.Second)
	for _, child := range active {
		if err := windows.SetEvent(child.event); err != nil {
			t.Fatal("stop exact surviving validator", err)
		}
	}
	for _, child := range active {
		nativeStopActiveTerminal(t, child, deadline)
	}
}
