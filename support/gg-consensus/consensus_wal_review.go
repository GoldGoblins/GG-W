//go:build !js

package main

// A local physical-storage review, never an execution certificate or permission
// to retire files. No node, signer, writable DB, WAL group or network is opened.
// A later archive operation must retain the exact profile/start leases and
// revalidate this source plan; the hash itself does not convey authority.
import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"

	dbm "github.com/cometbft/cometbft-db"
	cs "github.com/cometbft/cometbft/consensus"
	sm "github.com/cometbft/cometbft/state"
	cmtstore "github.com/cometbft/cometbft/store"
	"github.com/syndtr/goleveldb/leveldb"
	"github.com/syndtr/goleveldb/leveldb/opt"
)

const consensusWALReviewInput = 16 << 10
const consensusWALReviewFiles = 512
const consensusWALReviewBytes int64 = 2 << 30
const consensusWALReviewDomain = "GG-CONSENSUS-WAL-REVIEW-v1\x00"

type consensusWALReviewRequest struct {
	GenesisHash string `json:"genesis_hash"`
	Root        string `json:"root"`
	Schema      string `json:"schema"`
}

type consensusWALReviewIdentity struct {
	Genesis      Genesis `json:"genesis"`
	GenesisHash  string  `json:"genesis_hash"`
	NodeKey      string  `json:"node_key"`
	Role         string  `json:"role"`
	Schema       string  `json:"schema"`
	ValidatorKey string  `json:"validator_key,omitempty"`
}

type consensusWALReviewFile struct {
	name   string
	index  int
	info   os.FileInfo
	digest string
}

type consensusWALReviewReader struct {
	ctx    context.Context
	reader io.Reader
	count  int64
}

func (reader *consensusWALReviewReader) Read(raw []byte) (int, error) {
	if err := reader.ctx.Err(); err != nil {
		return 0, err
	}
	n, err := reader.reader.Read(raw)
	reader.count += int64(n)
	return n, err
}

func walReviewFailure(code string) error { return errors.New("GG_WAL_REVIEW_" + code) }

// The pinned LevelDB read-only storage opens a missing LOCK with OPEN_ALWAYS.
// Require an already present, checked LOCK before opening any read-only DB.
func walReviewDBInventory(ctx context.Context, path string) (failure error) {
	directory, check, err := financialRecoveryOpenDirectory(path)
	if err != nil {
		return walReviewFailure("DATABASE_PATH")
	}
	defer func() {
		checkErr, closeErr := check(), directory.Close()
		if checkErr != nil || closeErr != nil {
			failure = walReviewFailure("DATABASE_CHANGED")
		}
	}()
	count, total, lock, current := 0, int64(0), false, false
	for {
		entries, readErr := directory.ReadDir(64)
		for _, entry := range entries {
			count++
			if ctx.Err() != nil || count > consensusWALReviewFiles || !ownedLevelDBName.MatchString(entry.Name()) || entry.IsDir() {
				return walReviewFailure("DATABASE_LAYOUT")
			}
			file, info, err := financialRecoveryOpenFile(filepath.Join(path, entry.Name()))
			if err != nil {
				return walReviewFailure("DATABASE_FILE")
			}
			closeErr := file.Close()
			if closeErr != nil || info.Size() < 0 || info.Size() > consensusWALReviewBytes-total {
				return walReviewFailure("DATABASE_LIMIT")
			}
			total += info.Size()
			lock = lock || entry.Name() == "LOCK"
			current = current || entry.Name() == "CURRENT" && info.Size() > 0
		}
		if readErr == io.EOF {
			break
		}
		if readErr != nil {
			return walReviewFailure("DATABASE_LAYOUT")
		}
	}
	if !lock || !current {
		return walReviewFailure("DATABASE_MISSING")
	}
	return nil
}

func walReviewPublicFile(ctx context.Context, path string, maximum int64) (raw []byte, failure error) {
	file, info, err := financialRecoveryOpenFile(path)
	if err != nil {
		return nil, walReviewFailure("PUBLIC_FILE")
	}
	defer func() {
		unchanged, closeErr := unchangedFinancialArchive(file, info), file.Close()
		if !unchanged || closeErr != nil {
			raw, failure = nil, walReviewFailure("PUBLIC_FILE_CHANGED")
		}
	}()
	if info.Size() <= 0 || info.Size() > maximum {
		return nil, walReviewFailure("PUBLIC_FILE_LIMIT")
	}
	reader := &consensusWALReviewReader{ctx: ctx, reader: io.LimitReader(file, maximum+1)}
	raw, err = io.ReadAll(reader)
	if err != nil || int64(len(raw)) != info.Size() {
		return nil, walReviewFailure("PUBLIC_FILE_CHANGED")
	}
	return raw, nil
}

func walReviewFiles(ctx context.Context, directory *os.File, path string) ([]consensusWALReviewFile, error) {
	files := []consensusWALReviewFile{}
	var head *consensusWALReviewFile
	total, count := int64(0), 0
	for {
		entries, err := directory.ReadDir(64)
		for _, entry := range entries {
			count++
			if ctx.Err() != nil || count > consensusWALReviewFiles || entry.IsDir() {
				return nil, walReviewFailure("FILE_LIMIT")
			}
			name, index := entry.Name(), -1
			if name != "wal" {
				if !strings.HasPrefix(name, "wal.") {
					return nil, walReviewFailure("FILE_NAME")
				}
				parsed, parseErr := strconv.Atoi(strings.TrimPrefix(name, "wal."))
				if parseErr != nil || parsed < 0 || parsed > 1_000_000_000 || name != fmt.Sprintf("wal.%03d", parsed) {
					return nil, walReviewFailure("FILE_NAME")
				}
				index = parsed
			}
			file, info, openErr := financialRecoveryOpenFile(filepath.Join(path, name))
			if openErr != nil {
				return nil, walReviewFailure("FILE_IDENTITY")
			}
			closeErr := file.Close()
			if closeErr != nil || info.Size() < 0 || info.Size() > consensusWALReviewBytes-total || name != "wal" && info.Size() == 0 {
				return nil, walReviewFailure("BYTE_LIMIT")
			}
			total += info.Size()
			value := consensusWALReviewFile{name: name, index: index, info: info}
			if name == "wal" {
				if head != nil {
					return nil, walReviewFailure("HEAD_NOT_UNIQUE")
				}
				head = &value
			} else {
				files = append(files, value)
			}
		}
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, walReviewFailure("DIRECTORY_READ")
		}
	}
	if head == nil || total == 0 {
		return nil, walReviewFailure("HEAD_OR_FRAMES_MISSING")
	}
	sort.Slice(files, func(a, b int) bool { return files[a].index < files[b].index })
	for index := 1; index < len(files); index++ {
		if files[index].index != files[index-1].index+1 {
			return nil, walReviewFailure("INDEX_GAP")
		}
	}
	head.index = 0
	if len(files) > 0 {
		head.index = files[len(files)-1].index + 1
	}
	return append(files, *head), nil
}

func walReviewOpenSegment(path string, segment consensusWALReviewFile) (*os.File, error) {
	file, info, err := financialRecoveryOpenFile(filepath.Join(path, segment.name))
	if err != nil {
		return nil, walReviewFailure("FILE_IDENTITY")
	}
	if !os.SameFile(info, segment.info) || info.Size() != segment.info.Size() || !info.ModTime().Equal(segment.info.ModTime()) {
		_ = file.Close()
		return nil, walReviewFailure("FILE_CHANGED")
	}
	return file, nil
}

func walReviewSegment(ctx context.Context, path string, segment consensusWALReviewFile, floor int64) (digest string, floorOffset int64, frames int64, failure error) {
	file, err := walReviewOpenSegment(path, segment)
	if err != nil {
		return "", -1, 0, err
	}
	defer func() {
		unchanged, closeErr := unchangedFinancialArchive(file, segment.info), file.Close()
		if !unchanged || closeErr != nil {
			digest, failure = "", walReviewFailure("FILE_CHANGED")
		}
	}()
	hash := sha256.New()
	reader := &consensusWALReviewReader{ctx: ctx, reader: io.TeeReader(file, hash)}
	decoder := cs.NewWALDecoder(reader)
	floorOffset = -1
	for {
		before := reader.count
		message, err := decoder.Decode()
		if err == io.EOF {
			break
		}
		if err != nil || message == nil {
			return "", -1, frames, walReviewFailure("WAL_CORRUPT")
		}
		frames++
		if end, ok := message.Msg.(cs.EndHeightMessage); ok {
			if end.Height < 0 || end.Height > floor {
				return "", -1, frames, walReviewFailure("WAL_HEIGHT")
			}
			if end.Height == floor && floorOffset < 0 {
				floorOffset = before
			}
		}
	}
	if reader.count != segment.info.Size() || ctx.Err() != nil {
		return "", -1, frames, walReviewFailure("FILE_CHANGED")
	}
	return hex.EncodeToString(hash.Sum(nil)), floorOffset, frames, nil
}

func reviewConsensusWAL(ctx context.Context, request consensusWALReviewRequest) (result map[string]any, failure error) {
	if request.Schema != "gg.consensus.wal-review-request.v1" || !pubPattern.MatchString(request.GenesisHash) ||
		!filepath.IsAbs(request.Root) || filepath.Clean(request.Root) != request.Root || len(request.Root) > 4096 ||
		strings.HasPrefix(request.Root, `\\`) || strings.HasPrefix(request.Root, "//") {
		return nil, walReviewFailure("REQUEST")
	}
	root, err := openOwnedRecoveryRoot(request.Root)
	if err != nil {
		return nil, walReviewFailure("ROOT")
	}
	defer func() {
		checkErr, closeErr := root.checkRoot(request.Root), root.close()
		if checkErr != nil || closeErr != nil {
			result, failure = nil, walReviewFailure("ROOT_CHANGED")
		}
	}()
	for _, forbidden := range []string{"gg-public-genesis.json", nativeObserverRootFile} {
		if _, err := os.Lstat(filepath.Join(request.Root, forbidden)); !os.IsNotExist(err) {
			return nil, walReviewFailure("ROOT_ROLE")
		}
	}
	marker, err := walReviewPublicFile(ctx, filepath.Join(request.Root, nativePublicRootFile), 512<<10)
	var identity consensusWALReviewIdentity
	if err != nil || decodeStrictLimited(marker, &identity, 128, 64) != nil || !bytes.Equal(marker, canonical(identity)) ||
		identity.Schema != "gg.native.protocol-root.v1" || identity.Role != "VALIDATOR" || identity.GenesisHash != request.GenesisHash ||
		identity.Genesis.Schema != "gg.native.genesis.v7" || !pubPattern.MatchString(identity.NodeKey) || !pubPattern.MatchString(identity.ValidatorKey) ||
		validateGenesis(identity.Genesis, request.GenesisHash) != nil {
		return nil, walReviewFailure("GENESIS_BINDING")
	}
	data := filepath.Join(request.Root, "data")
	for _, directory := range []string{filepath.Join(data, "state.db"), filepath.Join(data, "blockstore.db"), filepath.Join(request.Root, "gg-financial-dag.leveldb")} {
		if err := walReviewDBInventory(ctx, directory); err != nil {
			return nil, err
		}
	}
	options := &opt.Options{ReadOnly: true, ErrorIfMissing: true, Strict: opt.StrictAll, BlockCacheCapacity: 1 << 20, OpenFilesCacheCapacity: 8}
	stateDB, err := dbm.NewGoLevelDBWithOpts("state", data, options)
	if err != nil {
		return nil, walReviewFailure("SDK_BUSY_OR_INVALID")
	}
	defer func() {
		if stateDB.Close() != nil {
			result, failure = nil, walReviewFailure("DATABASE_CLOSE")
		}
	}()
	blockDB, err := dbm.NewGoLevelDBWithOpts("blockstore", data, options)
	if err != nil {
		return nil, walReviewFailure("SDK_BUSY_OR_INVALID")
	}
	defer func() {
		if blockDB.Close() != nil {
			result, failure = nil, walReviewFailure("DATABASE_CLOSE")
		}
	}()
	appDB, err := leveldb.OpenFile(filepath.Join(request.Root, "gg-financial-dag.leveldb"), options)
	if err != nil {
		return nil, walReviewFailure("APPLICATION_BUSY_OR_INVALID")
	}
	defer func() {
		if appDB.Close() != nil {
			result, failure = nil, walReviewFailure("DATABASE_CLOSE")
		}
	}()
	state, err := sm.NewStore(stateDB, sm.StoreOptions{DiscardABCIResponses: false}).Load()
	if err != nil || state.IsEmpty() || state.ChainID != identity.Genesis.ChainID || state.InitialHeight != 1 {
		return nil, walReviewFailure("SDK_STATE")
	}
	blocks := cmtstore.NewBlockStore(blockDB)
	headRaw, err := appDB.Get([]byte("head"), nil)
	var head financialStoreHead
	if err != nil || len(headRaw) > financialStoreHeadMaxWire || decodeStrictLimited(headRaw, &head, 128, 64) != nil || !bytes.Equal(headRaw, canonical(head)) ||
		head.Schema != "gg.financial-dag.store.v1" || head.Recovery != nil || head.Anchor != request.GenesisHash || head.Source != identity.Genesis.FinancialDAG.hash() ||
		!pubPattern.MatchString(head.Journal) || validateState(head.State, identity.Genesis, request.GenesisHash) != nil {
		return nil, walReviewFailure("APPLICATION_HEAD")
	}
	floor := state.LastBlockHeight
	appHash, err := hex.DecodeString(head.State.StateRoot)
	if err != nil || floor < 0 || floor != blocks.Height() || floor != head.State.Height || !bytes.Equal(state.AppHash, appHash) {
		return nil, walReviewFailure("HEIGHT_OR_APPHASH_OFFSET")
	}
	blockID := ""
	if floor == 0 {
		if blocks.Base() != 0 || !state.LastBlockID.IsZero() {
			return nil, walReviewFailure("SDK_BLOCK_BINDING")
		}
	} else {
		meta, commit := blocks.LoadBlockMeta(floor), blocks.LoadSeenCommit(floor)
		if blocks.Base() != 1 || meta == nil || commit == nil || meta.Header.Height != floor || meta.Header.ChainID != state.ChainID ||
			!meta.BlockID.Equals(state.LastBlockID) || !bytes.Equal(meta.Header.Hash(), meta.BlockID.Hash) ||
			!commit.BlockID.Equals(meta.BlockID) || commit.Height != floor || !meta.Header.Time.Equal(state.LastBlockTime) {
			return nil, walReviewFailure("SDK_BLOCK_BINDING")
		}
		blockID = hex.EncodeToString(meta.BlockID.Hash)
	}
	path := filepath.Join(data, "cs.wal")
	directory, checkDirectory, err := financialRecoveryOpenDirectory(path)
	if err != nil {
		return nil, walReviewFailure("DIRECTORY")
	}
	defer func() {
		checkErr, closeErr := checkDirectory(), directory.Close()
		if checkErr != nil || closeErr != nil {
			result, failure = nil, walReviewFailure("DIRECTORY_CHANGED")
		}
	}()
	segments, err := walReviewFiles(ctx, directory, path)
	if err != nil {
		return nil, err
	}
	floorFile, floorOffset, frameCount := -1, int64(-1), int64(0)
	for index := range segments {
		digest, offset, frames, err := walReviewSegment(ctx, path, segments[index], floor)
		if err != nil {
			return nil, err
		}
		segments[index].digest = digest
		frameCount += frames
		if offset >= 0 && floorFile < 0 {
			floorFile, floorOffset = index, offset
		}
	}
	if floorFile < 0 || frameCount == 0 {
		return nil, walReviewFailure("FLOOR_MISSING")
	}
	keep := floorFile
	if len(segments) > 1 && keep == len(segments)-1 {
		keep--
	}
	ordered := make([]map[string]any, 0, len(segments))
	retainedHash, retainedBytes, eligibleBytes := sha256.New(), int64(0), int64(0)
	buffer := make([]byte, 64<<10)
	for index, segment := range segments {
		eligible := index < keep
		ordered = append(ordered, map[string]any{"name": segment.name, "index": segment.index, "bytes": segment.info.Size(), "sha256": segment.digest, "archive_eligible": eligible})
		if eligible {
			eligibleBytes += segment.info.Size()
		}
		file, err := walReviewOpenSegment(path, segment)
		if err != nil {
			return nil, err
		}
		hash := sha256.New()
		var target io.Writer = hash
		if !eligible {
			target = io.MultiWriter(retainedHash, hash)
		}
		reader := &consensusWALReviewReader{ctx: ctx, reader: file}
		n, copyErr := io.CopyBuffer(target, reader, buffer)
		unchanged := unchangedFinancialArchive(file, segment.info)
		closeErr := file.Close()
		if copyErr != nil || closeErr != nil || !unchanged || n != segment.info.Size() || hex.EncodeToString(hash.Sum(nil)) != segment.digest {
			return nil, walReviewFailure("FILE_CHANGED")
		}
		if !eligible {
			retainedBytes += n
		}
	}
	currentMarker, err := walReviewPublicFile(ctx, filepath.Join(request.Root, nativePublicRootFile), 512<<10)
	if err != nil || !bytes.Equal(currentMarker, marker) {
		return nil, walReviewFailure("GENESIS_CHANGED")
	}
	if ctx.Err() != nil {
		return nil, walReviewFailure("TIMEOUT")
	}
	result = map[string]any{
		"schema": "gg.consensus.wal-review.v1", "readonly": true, "root": request.Root, "genesis_hash": request.GenesisHash,
		"chain_id": state.ChainID, "safe_to_archive": keep > 0, "archive_eligible_bytes": eligibleBytes,
		"replay_floor_height": floor, "sdk_block_id": blockID, "state_root": head.State.StateRoot,
		"root_marker_sha256": hashHex(marker), "application_head_sha256": hashHex(headRaw),
		"orderedsegments": ordered, "retained_raw": map[string]any{
			"first_name": segments[keep].name, "first_index": segments[keep].index,
			"floor_name": segments[floorFile].name, "floor_index": segments[floorFile].index, "floor_offset": floorOffset,
			"bytes": retainedBytes, "sha256": hex.EncodeToString(retainedHash.Sum(nil))},
		"state_certificate": false, "full_original_replay_performed": false, "snapshot_trust_used": false,
		"requires_exclusive_profile_lease": true,
	}
	result["plan_sha256"] = hashHex(append([]byte(consensusWALReviewDomain), canonical(result)...))
	return result, nil
}

func runConsensusWALReview(input io.Reader, output io.Writer) (failure error) {
	// Unexpected SDK panic descriptions never become payloads or user logs.
	defer func() {
		if recover() != nil {
			failure = walReviewFailure("SDK_INVALID")
		}
	}()
	ctx, cancel := context.WithTimeout(context.Background(), 60*time.Second)
	defer cancel()
	raw, err := io.ReadAll(&consensusWALReviewReader{ctx: ctx, reader: io.LimitReader(input, consensusWALReviewInput+1)})
	var request consensusWALReviewRequest
	if err != nil || len(raw) == 0 || len(raw) > consensusWALReviewInput || decodeStrictLimited(raw, &request, 8, 8) != nil {
		return walReviewFailure("REQUEST")
	}
	result, err := reviewConsensusWAL(ctx, request)
	if err != nil {
		return err
	}
	_, err = fmt.Fprintln(output, string(canonical(result)))
	if err != nil {
		return walReviewFailure("OUTPUT")
	}
	return nil
}
