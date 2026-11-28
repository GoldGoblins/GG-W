//go:build !js

package main

// Local storage fixtures only: real SDK serializers, absent commit signatures,
// no node/RPC, mining, payments or runtime signer. The existing public genesis
// fixture creates only its deterministic test registration signatures.
import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	dbm "github.com/cometbft/cometbft-db"
	abci "github.com/cometbft/cometbft/abci/types"
	cs "github.com/cometbft/cometbft/consensus"
	sm "github.com/cometbft/cometbft/state"
	cmtstore "github.com/cometbft/cometbft/store"
	"github.com/cometbft/cometbft/types"
	"github.com/syndtr/goleveldb/leveldb/opt"
)

type walReviewFixture struct {
	request consensusWALReviewRequest
	wal     string
	height  int64
}

func walReviewFixtureBytes(t *testing.T, root string) map[string]string {
	t.Helper()
	image, total := map[string]string{}, int64(0)
	err := filepath.WalkDir(root, func(path string, entry fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if entry.IsDir() {
			return nil
		}
		info, err := entry.Info()
		if err != nil {
			return err
		}
		if !info.Mode().IsRegular() {
			return nil
		}
		total += info.Size()
		if total > 16<<20 {
			t.Fatal("WAL review fixture exceeded its owned 16MiB budget")
		}
		raw, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		digest := sha256.Sum256(raw)
		relative, err := filepath.Rel(root, path)
		if err != nil {
			return err
		}
		image[relative] = hex.EncodeToString(digest[:])
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	return image
}

func walReviewWriteMessages(t *testing.T, path string, heights ...int64) []byte {
	t.Helper()
	var wire bytes.Buffer
	encoder := cs.NewWALEncoder(&wire)
	for _, height := range heights {
		message := &cs.TimedWALMessage{Time: time.Unix(1700000000, height).UTC(), Msg: cs.EndHeightMessage{Height: height}}
		if err := encoder.Encode(message); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(path, wire.Bytes(), 0600); err != nil {
		t.Fatal(err)
	}
	return bytes.Clone(wire.Bytes())
}

func newWALReviewFixture(t *testing.T, floorInHead bool) walReviewFixture {
	t.Helper()
	app, backend, _, _, root := publicProtocolSDKFixture(t)
	t.Cleanup(func() { _ = walReviewFixtureBytes(t, root) })
	data := filepath.Join(root, "data")
	if err := os.Mkdir(data, 0700); err != nil {
		t.Fatal(err)
	}
	stateDB, err := dbm.NewGoLevelDBWithOpts("state", data, &opt.Options{ErrorIfExist: true, Strict: opt.StrictAll})
	if err != nil {
		t.Fatal(err)
	}
	defer stateDB.Close()
	blockDB, err := dbm.NewGoLevelDBWithOpts("blockstore", data, &opt.Options{ErrorIfExist: true, Strict: opt.StrictAll})
	if err != nil {
		t.Fatal(err)
	}
	defer blockDB.Close()
	state, err := sm.MakeGenesisState(genesisDoc(app.genesis))
	if err != nil {
		t.Fatal(err)
	}
	store, blocks := sm.NewStore(stateDB, sm.StoreOptions{DiscardABCIResponses: false}), cmtstore.NewBlockStore(blockDB)
	previous := &types.Commit{}
	for height := int64(1); height <= 3; height++ {
		before, err := hex.DecodeString(app.state.StateRoot)
		if err != nil {
			t.Fatal(err)
		}
		when := time.Unix(0, backend.store.timeNs+1000000).UTC()
		if _, err := app.FinalizeBlock(context.Background(), &abci.RequestFinalizeBlock{Height: height, Time: when}); err != nil {
			t.Fatal(err)
		}
		if _, err := app.Commit(context.Background(), &abci.RequestCommit{}); err != nil {
			t.Fatal(err)
		}
		block := types.MakeBlock(height, nil, previous, nil)
		block.Header.Version, block.Header.ChainID, block.Header.Time = state.Version.Consensus, state.ChainID, when
		block.Header.LastBlockID, block.Header.AppHash = state.LastBlockID, before
		block.Header.ValidatorsHash, block.Header.NextValidatorsHash = state.Validators.Hash(), state.NextValidators.Hash()
		block.Header.ConsensusHash, block.Header.ProposerAddress = state.ConsensusParams.Hash(), state.Validators.Validators[0].Address
		parts, err := block.MakePartSet(types.BlockPartSizeBytes)
		if err != nil {
			t.Fatal(err)
		}
		id := types.BlockID{Hash: block.Hash(), PartSetHeader: parts.Header()}
		signatures := make([]types.CommitSig, len(state.Validators.Validators))
		for index := range signatures {
			signatures[index] = types.NewCommitSigAbsent()
		}
		previous = &types.Commit{Height: height, Round: 0, BlockID: id, Signatures: signatures}
		blocks.SaveBlock(block, parts, previous)
		state.LastBlockHeight, state.LastBlockID, state.LastBlockTime = height, id, when
		state.LastValidators = state.Validators.Copy()
		state.AppHash, err = hex.DecodeString(app.state.StateRoot)
		if err != nil {
			t.Fatal(err)
		}
		if err := store.Save(state); err != nil {
			t.Fatal(err)
		}
	}
	member := app.genesis.Protocol.Committee.Members[0]
	marker := consensusWALReviewIdentity{Genesis: app.genesis, GenesisHash: app.anchor, NodeKey: member.NodeKey,
		Role: "VALIDATOR", Schema: "gg.native.protocol-root.v1", ValidatorKey: member.ValidatorKey}
	if err := os.WriteFile(filepath.Join(root, nativePublicRootFile), canonical(marker), 0600); err != nil {
		t.Fatal(err)
	}
	if err := app.Close(); err != nil {
		t.Fatal(err)
	}
	wal := filepath.Join(data, "cs.wal")
	if err := os.Mkdir(wal, 0700); err != nil {
		t.Fatal(err)
	}
	walReviewWriteMessages(t, filepath.Join(wal, "wal.004"), 0, 1)
	walReviewWriteMessages(t, filepath.Join(wal, "wal.005"), 2)
	if floorInHead {
		walReviewWriteMessages(t, filepath.Join(wal, "wal.006"), 2)
		walReviewWriteMessages(t, filepath.Join(wal, "wal.007"), 2)
		walReviewWriteMessages(t, filepath.Join(wal, "wal"), 3)
	} else {
		walReviewWriteMessages(t, filepath.Join(wal, "wal.006"), 2, 3)
		walReviewWriteMessages(t, filepath.Join(wal, "wal.007"), 0)
		walReviewWriteMessages(t, filepath.Join(wal, "wal"), 0)
	}
	return walReviewFixture{request: consensusWALReviewRequest{Schema: "gg.consensus.wal-review-request.v1", Root: root, GenesisHash: app.anchor}, wal: wal, height: 3}
}

func TestConsensusWALReviewSDKFloorAndReadOnlySource(t *testing.T) {
	for _, floorInHead := range []bool{false, true} {
		name := "closed_floor"
		if floorInHead {
			name = "head_floor_keeps_highest_closed"
		}
		t.Run(name, func(t *testing.T) {
			fixture := newWALReviewFixture(t, floorInHead)
			before := walReviewFixtureBytes(t, fixture.request.Root)
			result, err := reviewConsensusWAL(context.Background(), fixture.request)
			if err != nil {
				t.Fatal("real SDK/application/WAL storage review", err)
			}
			if result["readonly"] != true || result["safe_to_archive"] != true || result["replay_floor_height"] != fixture.height ||
				result["state_certificate"] != false || result["full_original_replay_performed"] != false {
				t.Fatal("false review assurance", result)
			}
			segments := result["orderedsegments"].([]map[string]any)
			if len(segments) != 5 || segments[4]["name"] != "wal" || segments[4]["index"] != 8 {
				t.Fatal("SDK numbering changed", segments)
			}
			wantEligible := 2
			first, floor := "wal.006", "wal.006"
			if floorInHead {
				wantEligible, first, floor = 3, "wal.007", "wal"
			}
			for index, segment := range segments {
				if segment["archive_eligible"] != (index < wantEligible) {
					t.Fatal("replay suffix entered archive prefix", segments)
				}
			}
			retained := result["retained_raw"].(map[string]any)
			if retained["first_name"] != first || retained["floor_name"] != floor {
				t.Fatal("incorrect replay boundary", retained)
			}
			wantFirst, wantFloor, wantOffset := 6, 6, int64(0)
			if floorInHead {
				wantFirst, wantFloor = 7, 8
			} else {
				var prefix bytes.Buffer
				if err := cs.NewWALEncoder(&prefix).Encode(&cs.TimedWALMessage{Time: time.Unix(1700000000, 2).UTC(), Msg: cs.EndHeightMessage{Height: 2}}); err != nil {
					t.Fatal(err)
				}
				wantOffset = int64(prefix.Len())
			}
			if retained["first_index"] != wantFirst || retained["floor_index"] != wantFloor || retained["floor_offset"] != wantOffset {
				t.Fatal("floor frame boundary or absolute group index changed", retained)
			}
			var raw bytes.Buffer
			for _, segment := range segments[wantEligible:] {
				data, err := os.ReadFile(filepath.Join(fixture.wal, segment["name"].(string)))
				if err != nil {
					t.Fatal(err)
				}
				raw.Write(data)
			}
			digest := sha256.Sum256(raw.Bytes())
			if retained["bytes"] != int64(raw.Len()) || retained["sha256"] != hex.EncodeToString(digest[:]) {
				t.Fatal("retained raw bytes not bound", retained)
			}
			if !bytes.Equal(canonical(before), canonical(walReviewFixtureBytes(t, fixture.request.Root))) {
				t.Fatal("read-only review altered source files")
			}
			plan := result["plan_sha256"]
			delete(result, "plan_sha256")
			encoded, err := json.Marshal(result)
			if err != nil {
				t.Fatal(err)
			}
			planDigest := sha256.Sum256(append([]byte("GG-CONSENSUS-WAL-REVIEW-v1\x00"), encoded...))
			if plan != hex.EncodeToString(planDigest[:]) {
				t.Fatal("cross-language plan hash contract changed")
			}
		})
	}
}

func TestConsensusWALReviewRejectsBrokenReplayInputs(t *testing.T) {
	for _, mode := range []string{"missing_floor", "checksum", "height_offset", "hardlink", "symlink", "missing_lock", "head_missing", "index_gap"} {
		t.Run(mode, func(t *testing.T) {
			fixture := newWALReviewFixture(t, false)
			want := ""
			switch mode {
			case "missing_floor":
				walReviewWriteMessages(t, filepath.Join(fixture.wal, "wal.006"), 2)
				want = "GG_WAL_REVIEW_FLOOR_MISSING"
			case "checksum":
				path := filepath.Join(fixture.wal, "wal.004")
				raw, err := os.ReadFile(path)
				if err != nil || len(raw) < 10 {
					t.Fatal("fixture WAL", err)
				}
				raw[9] ^= 0x80
				if err := os.WriteFile(path, raw, 0600); err != nil {
					t.Fatal(err)
				}
				want = "GG_WAL_REVIEW_WAL_CORRUPT"
			case "height_offset":
				db, err := dbm.NewGoLevelDBWithOpts("state", filepath.Join(fixture.request.Root, "data"), &opt.Options{ErrorIfMissing: true})
				if err != nil {
					t.Fatal(err)
				}
				store := sm.NewStore(db, sm.StoreOptions{DiscardABCIResponses: false})
				state, err := store.Load()
				if err != nil {
					_ = db.Close()
					t.Fatal(err)
				}
				state.LastBlockHeight--
				err = store.Save(state)
				closeErr := db.Close()
				if err != nil || closeErr != nil {
					t.Fatal(err, closeErr)
				}
				want = "GG_WAL_REVIEW_HEIGHT_OR_APPHASH_OFFSET"
			case "hardlink":
				if err := os.Link(filepath.Join(fixture.wal, "wal.004"), filepath.Join(fixture.request.Root, "owned-wal-alias")); err != nil {
					t.Skip("hardlinks unavailable in owned temporary filesystem", err)
				}
				want = "GG_WAL_REVIEW_FILE_IDENTITY"
			case "symlink":
				path, saved := filepath.Join(fixture.wal, "wal.004"), filepath.Join(fixture.request.Root, "owned-wal-target")
				if err := os.Rename(path, saved); err != nil {
					t.Fatal(err)
				}
				if err := os.Symlink(saved, path); err != nil {
					t.Skip("symlinks unavailable in owned temporary filesystem", err)
				}
				want = "GG_WAL_REVIEW_FILE_IDENTITY"
			case "missing_lock":
				if err := os.Remove(filepath.Join(fixture.request.Root, "data", "state.db", "LOCK")); err != nil {
					t.Fatal(err)
				}
				want = "GG_WAL_REVIEW_DATABASE_MISSING"
			case "head_missing":
				if err := os.Remove(filepath.Join(fixture.wal, "wal")); err != nil {
					t.Fatal(err)
				}
				want = "GG_WAL_REVIEW_HEAD_OR_FRAMES_MISSING"
			case "index_gap":
				if err := os.Remove(filepath.Join(fixture.wal, "wal.005")); err != nil {
					t.Fatal(err)
				}
				want = "GG_WAL_REVIEW_INDEX_GAP"
			}
			before := walReviewFixtureBytes(t, fixture.request.Root)
			result, err := reviewConsensusWAL(context.Background(), fixture.request)
			if result != nil || err == nil || err.Error() != want {
				t.Fatal("unsafe review input accepted or wrong failure", mode, err, result)
			}
			if !bytes.Equal(canonical(before), canonical(walReviewFixtureBytes(t, fixture.request.Root))) {
				t.Fatal("failed review changed files or created missing LOCK")
			}
		})
	}
}

func TestConsensusWALReviewRejectsSequentialSourceReplacement(t *testing.T) {
	fixture := newWALReviewFixture(t, false)
	directory, _, err := financialRecoveryOpenDirectory(fixture.wal)
	if err != nil {
		t.Fatal(err)
	}
	segments, err := walReviewFiles(context.Background(), directory, fixture.wal)
	closeErr := directory.Close()
	if err != nil || closeErr != nil {
		t.Fatal(err, closeErr)
	}
	path := filepath.Join(fixture.wal, segments[0].name)
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Rename(path, filepath.Join(fixture.request.Root, "owned-original-wal")); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, raw, 0600); err != nil {
		t.Fatal(err)
	}
	if _, _, _, err := walReviewSegment(context.Background(), fixture.wal, segments[0], fixture.height); err == nil || err.Error() != "GG_WAL_REVIEW_FILE_CHANGED" {
		t.Fatal("byte-identical replacement silently adopted", err)
	}
}

func TestConsensusWALReviewRejectsRequestExpansionWithoutOutput(t *testing.T) {
	requests := []string{
		`{"schema":"gg.consensus.wal-review-request.v1","root":"relative","genesis_hash":"` + strings.Repeat("a", 64) + `"}`,
		`{"schema":"gg.consensus.wal-review-request.v1","root":"x","root":"y","genesis_hash":"` + strings.Repeat("a", 64) + `"}`,
		`{"schema":"gg.consensus.wal-review-request.v1","root":"x","genesis_hash":"` + strings.Repeat("a", 64) + `","apply":true}`,
		strings.Repeat(" ", 16<<10+1),
	}
	for _, raw := range requests {
		var output bytes.Buffer
		if err := runConsensusWALReview(strings.NewReader(raw), &output); err == nil || !strings.HasPrefix(err.Error(), "GG_WAL_REVIEW_") || output.Len() != 0 {
			t.Fatal("request expansion produced a review", err)
		}
	}
}
