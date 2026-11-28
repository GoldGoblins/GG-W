//go:build !js

package main

// Owned temporary files/LevelDB only. No SDK node starts, user store opens,
// signatures are produced, or native testnet state is changed.
import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/syndtr/goleveldb/leveldb"
	"github.com/syndtr/goleveldb/leveldb/opt"
	"github.com/syndtr/goleveldb/leveldb/util"
)

func ownedNamespaceFixture(t *testing.T) (string, string) {
	t.Helper()
	root, err := filepath.EvalSymlinks(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	db := filepath.Join(root, "gg-financial-dag.leveldb")
	if err := os.Mkdir(db, 0700); err != nil {
		t.Fatal(err)
	}
	return root, db
}

func ownedNamespaceChangeTime(t *testing.T, path string) {
	t.Helper()
	info, err := os.Stat(path)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Chtimes(path, info.ModTime(), info.ModTime().Add(time.Second)); err != nil {
		t.Fatal(err)
	}
}

func TestOwnedNamespaceLiveActualCompactRangeRetriesThenVerifiesStableValues(t *testing.T) {
	root, path := ownedNamespaceFixture(t)
	db, err := leveldb.OpenFile(path, &opt.Options{ErrorIfExist: false, Compression: opt.NoCompression, WriteBuffer: 4 << 20, BlockCacheCapacity: 1 << 20, OpenFilesCacheCapacity: 8})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = db.Close() })
	write := func(value byte) {
		batch := new(leveldb.Batch)
		for i := 0; i < 64; i++ {
			batch.Put([]byte(fmt.Sprintf("public-%03d", i)), bytes.Repeat([]byte{value}, 32*1024))
		}
		if err := db.Write(batch, &opt.WriteOptions{Sync: true}); err != nil {
			t.Fatal(err)
		}
		if err := db.CompactRange(util.Range{}); err != nil {
			t.Fatal(err)
		}
	}
	write(1)
	const driftScans = 10
	opened, retries := 0, 0
	err = inventoryOwnedNativeNamespaceHook(context.Background(), root, func(step, relative string) error {
		if step == "RETRY" {
			retries++
		}
		if step == "OPENED_DIRECTORY" && relative == "gg-financial-dag.leveldb" {
			opened++
			if opened == 1 {
				write(2) // Real same-directory compaction, not a mocked drift.
			}
			if opened <= driftScans {
				ownedNamespaceChangeTime(t, path) // Exact timestamp boundary on coarse filesystems.
			}
		}
		return nil
	})
	if err != nil || retries < driftScans || opened < driftScans+1 {
		t.Fatal("actual compaction did not obtain a bounded stable view", err, opened, retries)
	}
	for i := 0; i < 64; i++ {
		value, err := db.Get([]byte(fmt.Sprintf("public-%03d", i)), nil)
		if err != nil || !bytes.Equal(value, bytes.Repeat([]byte{2}, 32*1024)) {
			t.Fatal("compaction changed public fixture value", i, err)
		}
	}
}

func TestOwnedNamespaceLiveImmutableOpenerStillRejectsDirectoryDrift(t *testing.T) {
	_, path := ownedNamespaceFixture(t)
	file, check, err := financialRecoveryOpenDirectory(path)
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	ownedNamespaceChangeTime(t, path)
	if err := check(); err == nil || errors.Is(err, errOwnedNamespaceDrift) {
		t.Fatal("immutable inventory became retryable", err)
	}
}

func TestOwnedNamespaceLiveCanonicalNumericRetirementRetriesOnly(t *testing.T) {
	for _, name := range []string{"000123.ldb", "000123.sst", "CURRENT", "000123.log", "123.ldb", "unknown"} {
		t.Run(name, func(t *testing.T) {
			root, path := ownedNamespaceFixture(t)
			file := filepath.Join(path, name)
			if err := os.WriteFile(file, []byte("public table fixture"), 0600); err != nil {
				t.Fatal(err)
			}
			removed, retries := false, 0
			err := inventoryOwnedNativeNamespaceHook(context.Background(), root, func(step, relative string) error {
				if step == "RETRY" {
					retries++
				}
				if step == "BEFORE_STAT" && filepath.Base(relative) == name && !removed {
					removed = true
					return os.Remove(file)
				}
				return nil
			})
			want := name == "000123.ldb" || name == "000123.sst"
			if (err == nil) != want || want && retries != 1 || !want && retries != 0 {
				t.Fatal("retirement classifier accepted another file or retried a fatal error", err, retries)
			}
		})
	}
}

func TestOwnedNamespaceLiveUnknownOrHardlinkDominatesEarlierDrift(t *testing.T) {
	for _, kind := range []string{"unknown", "hardlink", "symlink", "directory"} {
		t.Run(kind, func(t *testing.T) {
			root, path := ownedNamespaceFixture(t)
			target := filepath.Join(t.TempDir(), "public-original")
			if err := os.WriteFile(target, []byte("public fixture"), 0600); err != nil {
				t.Fatal(err)
			}
			name := filepath.Join(path, "000123.ldb")
			if kind == "unknown" {
				name = filepath.Join(path, "unexpected-private-input")
			}
			defer os.Remove(name)
			retries := 0
			err := inventoryOwnedNativeNamespaceHook(context.Background(), root, func(step, relative string) error {
				if step == "RETRY" {
					retries++
				}
				if step == "OPENED_DIRECTORY" && relative == "gg-financial-dag.leveldb" {
					ownedNamespaceChangeTime(t, path)
					switch kind {
					case "unknown":
						return os.WriteFile(name, []byte("unknown"), 0600)
					case "hardlink":
						return os.Link(target, name)
					case "symlink":
						if err := os.Symlink(target, name); err != nil {
							t.Skip("isolated host symlink creation unavailable")
						}
					case "directory":
						return os.Mkdir(name, 0700)
					}
				}
				return nil
			})
			if err == nil || retries != 0 {
				t.Fatal("observed layout/link failure was retried or ignored", kind, err, retries)
			}
		})
	}
}

func TestOwnedNamespaceLiveDirectoryReplacementBetweenRetriesIsFatal(t *testing.T) {
	root, path := ownedNamespaceFixture(t)
	retries, opened := 0, 0
	err := inventoryOwnedNativeNamespaceHook(context.Background(), root, func(step, relative string) error {
		if step == "OPENED_DIRECTORY" && relative == "gg-financial-dag.leveldb" {
			opened++
			ownedNamespaceChangeTime(t, path)
		}
		if step == "RETRY" {
			retries++
			if err := os.Rename(path, path+"-replaced"); err != nil {
				return err
			}
			return os.Mkdir(path, 0700)
		}
		return nil
	})
	if err == nil || errors.Is(err, errOwnedNamespaceDrift) || opened != 1 || retries != 1 {
		t.Fatal("replacement became a fresh anchor", err, opened, retries)
	}
}

func TestOwnedNamespaceLiveAttemptsAndCancellationStayBounded(t *testing.T) {
	root, path := ownedNamespaceFixture(t)
	opened, retries := 0, 0
	bounded, stop := context.WithTimeout(context.Background(), ownedNamespaceRetryWindow+2*time.Second)
	defer stop()
	began := time.Now()
	err := inventoryOwnedNativeNamespaceHook(bounded, root, func(step, relative string) error {
		if step == "OPENED_DIRECTORY" && relative == "gg-financial-dag.leveldb" {
			opened++
			ownedNamespaceChangeTime(t, path)
		}
		if step == "RETRY" {
			retries++
		}
		return nil
	})
	elapsed := time.Since(began)
	if err != errOwnedNamespaceLiveUnstable || !errors.Is(err, errFinancialHistory) ||
		opened < 10 || retries < 9 || elapsed < ownedNamespaceRetryWindow-ownedNamespaceRetryDelay {
		t.Fatal("sustained churn escaped finite retry window", err, opened, retries, elapsed)
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	err = inventoryOwnedNativeNamespaceHook(ctx, root, func(step, relative string) error {
		if step == "OPENED_DIRECTORY" && relative == "gg-financial-dag.leveldb" {
			ownedNamespaceChangeTime(t, path)
		}
		if step == "RETRY" {
			cancel()
		}
		return nil
	})
	if !errors.Is(err, context.Canceled) {
		t.Fatal("retry delay suppressed cancellation", err)
	}
}

func TestOwnedNamespaceLiveRootDataAndSafePVNeverGetRetryClassification(t *testing.T) {
	for _, relative := range []string{".", "data", "config", "gg-financial-history", "data/cs.wal"} {
		t.Run(relative, func(t *testing.T) {
			root, _ := ownedNamespaceFixture(t)
			path := filepath.Join(root, filepath.FromSlash(relative))
			if relative != "." {
				if err := os.MkdirAll(path, 0700); err != nil {
					t.Fatal(err)
				}
			}
			retries := 0
			err := inventoryOwnedNativeNamespaceHook(context.Background(), root, func(step, name string) error {
				if step == "RETRY" {
					retries++
				}
				if step == "OPENED_DIRECTORY" && name == filepath.FromSlash(relative) {
					ownedNamespaceChangeTime(t, path)
				}
				return nil
			})
			if err == nil || retries != 0 {
				t.Fatal("immutable namespace changed into a live DB", relative, err, retries)
			}
		})
	}
}

func TestOwnedNamespaceLiveImmutableParentReplacementPreservingDBAndTimesIsFatal(t *testing.T) {
	root, trigger := ownedNamespaceFixture(t)
	data := filepath.Join(root, "data")
	db := filepath.Join(data, "state.db")
	if err := os.MkdirAll(db, 0700); err != nil {
		t.Fatal(err)
	}
	canonical := filepath.Join(data, "priv_validator_state.json")
	if err := os.WriteFile(canonical, []byte(`{"height":"0"}`), 0600); err != nil {
		t.Fatal(err)
	}
	beforeRoot, _ := os.Stat(root)
	beforeData, _ := os.Stat(data)
	rootTime, dataTime := beforeRoot.ModTime(), beforeData.ModTime()
	beforeDB, err := financialRecoveryImmutableDirectoryState(root, db)
	if err != nil {
		t.Fatal(err)
	}
	old := filepath.Join(t.TempDir(), "original-data")
	retries, scans := 0, 0
	err = inventoryOwnedNativeNamespaceHook(context.Background(), root, func(step, relative string) error {
		if step == "OPENED_DIRECTORY" && relative == "." {
			scans++
		}
		if step == "OPENED_DIRECTORY" && relative == "gg-financial-dag.leveldb" {
			ownedNamespaceChangeTime(t, trigger)
		}
		if step != "RETRY" {
			return nil
		}
		retries++
		if err := os.Rename(data, old); err != nil {
			return err
		}
		if err := os.Mkdir(data, 0700); err != nil {
			return err
		}
		for _, name := range []string{"state.db", "priv_validator_state.json"} {
			if err := os.Rename(filepath.Join(old, name), filepath.Join(data, name)); err != nil {
				return err
			}
		}
		if err := os.Chtimes(data, dataTime, dataTime); err != nil {
			return err
		}
		if err := os.Chtimes(root, rootTime, rootTime); err != nil {
			return err
		}
		afterDB, err := financialRecoveryImmutableDirectoryState(root, db)
		if err != nil || beforeDB.identity != afterDB.identity {
			t.Fatal("test failed to preserve the original child DB full identity", err)
		}
		return nil
	})
	if err == nil || errors.Is(err, errOwnedNamespaceDrift) || scans != 1 || retries != 1 {
		t.Fatal("immutable replacement with restored times/child IDs became a fresh baseline", err, scans, retries)
	}
}

func TestOwnedNamespaceLiveImmutableMTimeBetweenRetriesIsFatal(t *testing.T) {
	for _, relative := range []string{".", "data", "config", "gg-financial-history", "data/cs.wal"} {
		t.Run(relative, func(t *testing.T) {
			root, trigger := ownedNamespaceFixture(t)
			path := filepath.Join(root, filepath.FromSlash(relative))
			if err := os.MkdirAll(path, 0700); err != nil {
				t.Fatal(err)
			}
			retries, scans := 0, 0
			err := inventoryOwnedNativeNamespaceHook(context.Background(), root, func(step, name string) error {
				if step == "OPENED_DIRECTORY" && name == "." {
					scans++
				}
				if step == "OPENED_DIRECTORY" && name == "gg-financial-dag.leveldb" {
					ownedNamespaceChangeTime(t, trigger)
				}
				if step == "RETRY" {
					retries++
					ownedNamespaceChangeTime(t, path)
				}
				return nil
			})
			if err == nil || errors.Is(err, errOwnedNamespaceDrift) || scans != 1 || retries != 1 {
				t.Fatal("immutable mtime was reset between retries", relative, err, scans, retries)
			}
		})
	}
}

func TestOwnedNamespaceLiveAbsentImmutableDirectoryCannotAppearBetweenRetries(t *testing.T) {
	root, trigger := ownedNamespaceFixture(t)
	beforeRoot, _ := os.Stat(root)
	rootTime := beforeRoot.ModTime()
	retries, scans := 0, 0
	err := inventoryOwnedNativeNamespaceHook(context.Background(), root, func(step, name string) error {
		if step == "OPENED_DIRECTORY" && name == "." {
			scans++
		}
		if step == "OPENED_DIRECTORY" && name == "gg-financial-dag.leveldb" {
			ownedNamespaceChangeTime(t, trigger)
		}
		if step == "RETRY" {
			retries++
			if err := os.Mkdir(filepath.Join(root, "config"), 0700); err != nil {
				return err
			}
			return os.Chtimes(root, rootTime, rootTime)
		}
		return nil
	})
	if err != ownedNamespaceFailure("GG_OWNED_NAMESPACE_CONFIG_GUARD") || !errors.Is(err, errFinancialHistory) || scans != 1 || retries != 1 {
		t.Fatal("an absent immutable directory became a fresh baseline", err, scans, retries)
	}
}
