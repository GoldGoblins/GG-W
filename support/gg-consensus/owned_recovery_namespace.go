//go:build !js

package main

// The SDK owns live LevelDB files during the final namespace audit. A bounded
// retry may observe a new stable namespace; it never accepts a drifted scan or
// replaces the immutable pre-open inventory, ledger replay or SafePV checks.
import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

var errOwnedNamespaceDrift = errors.New("GG_OWNED_NAMESPACE_DRIFT")
var ownedLiveTableName = regexp.MustCompile(`^[0-9]{6,20}\.(ldb|sst)$`)

const ownedNamespaceRetryWindow = 5 * time.Second
const ownedNamespaceRetryDelay = 25 * time.Millisecond
const ownedNamespaceAnchors = 9

func ownedLiveDBDirectory(relative string) bool {
	switch filepath.ToSlash(relative) {
	case "gg-financial-dag.leveldb", financialObserverIntentDB,
		"data/blockstore.db", "data/state.db", "data/tx_index.db", "data/block_index.db", "data/evidence.db":
		return true
	}
	return false
}

func ownedLiveNumericTable(relative string) bool {
	name := filepath.Base(relative)
	if !ownedLiveDBDirectory(filepath.Dir(relative)) || !ownedLiveTableName.MatchString(name) {
		return false
	}
	number, err := strconv.ParseUint(strings.SplitN(name, ".", 2)[0], 10, 64)
	return err == nil && number > 0
}

type ownedNamespaceAnchor struct {
	path  string
	check func() error
	close func() error
}

// Eager kernel facts, never lazy FileInfo or a persisted verification flag.
// Windows retains volume64/file-ID128 and raw FILETIME; POSIX retains dev/ino
// and exact seconds/nanoseconds. Absent fixed directories stay absent.
type ownedNamespaceDirectoryState struct {
	present  bool
	identity [24]byte
	modified [16]byte
}

type ownedNamespaceImmutable struct {
	path   string
	state  ownedNamespaceDirectoryState
	reason ownedNamespaceFailure
}

// Public recovery errors report a fixed category without disclosing a path.
// Keep the original history error for internal fail-closed classification.
type ownedNamespaceFailure string

func (reason ownedNamespaceFailure) Error() string { return string(reason) }
func (reason ownedNamespaceFailure) Unwrap() error { return errFinancialHistory }

const (
	errOwnedNamespaceRootGuard    ownedNamespaceFailure = "GG_OWNED_NAMESPACE_ROOT_GUARD"
	errOwnedNamespaceEntryGuard   ownedNamespaceFailure = "GG_OWNED_NAMESPACE_ENTRY_GUARD"
	errOwnedNamespaceLiveUnstable ownedNamespaceFailure = "GG_OWNED_NAMESPACE_LIVE_DB_UNSTABLE"
)

type ownedNamespaceScan struct {
	anchors   []ownedNamespaceAnchor
	immutable []ownedNamespaceImmutable
	root      string
	// Native test seam only. No persisted document or caller JSON can supply it.
	hook func(string, string) error
}

func (scan *ownedNamespaceScan) event(step, relative string) error {
	if scan.hook != nil {
		return scan.hook(step, relative)
	}
	return nil
}

func (scan *ownedNamespaceScan) pin(path string) error {
	for _, anchor := range scan.anchors {
		if anchor.path == path {
			return anchor.check()
		}
	}
	if len(scan.anchors) >= ownedNamespaceAnchors {
		return errOwnedRecovery
	}
	check, close, err := financialRecoveryRootAnchor(path)
	if err != nil {
		return err
	}
	scan.anchors = append(scan.anchors, ownedNamespaceAnchor{path, check, close})
	return nil
}

func (scan *ownedNamespaceScan) check() error {
	for _, anchor := range scan.anchors {
		if err := anchor.check(); err != nil {
			if err == errFinancialHistory {
				if anchor.path == scan.root {
					return errOwnedNamespaceRootGuard
				}
				return errOwnedNamespaceEntryGuard
			}
			return err
		}
	}
	for _, original := range scan.immutable {
		current, err := financialRecoveryImmutableDirectoryState(scan.root, original.path)
		if err != nil || current != original.state {
			return original.reason
		}
	}
	return nil
}

func (scan *ownedNamespaceScan) close() error {
	var failure error
	for i := len(scan.anchors) - 1; i >= 0; i-- {
		if err := scan.anchors[i].close(); err != nil {
			failure = err
		}
	}
	scan.anchors = nil
	return failure
}

func inventoryOwnedNativeNamespace(ctx context.Context, root string) error {
	return inventoryOwnedNativeNamespaceHook(ctx, root, nil)
}

func inventoryOwnedNativeNamespaceHook(ctx context.Context, root string, hook func(string, string) error) (failure error) {
	scan := &ownedNamespaceScan{root: root, hook: hook}
	defer func() {
		if err := scan.close(); err != nil {
			failure = err
		}
	}()
	if err := scan.pin(root); err != nil {
		if err == errFinancialHistory {
			return errOwnedNamespaceRootGuard
		}
		return err
	}
	for _, guard := range []struct {
		relative string
		reason   ownedNamespaceFailure
	}{
		{".", errOwnedNamespaceRootGuard},
		{"data", "GG_OWNED_NAMESPACE_DATA_GUARD"},
		{"config", "GG_OWNED_NAMESPACE_CONFIG_GUARD"},
		{"gg-financial-history", "GG_OWNED_NAMESPACE_ARCHIVE_GUARD"},
		{"data/cs.wal", "GG_OWNED_NAMESPACE_WAL_GUARD"},
	} {
		path := filepath.Join(root, filepath.FromSlash(guard.relative))
		state, err := financialRecoveryImmutableDirectoryState(root, path)
		if err != nil {
			return guard.reason
		}
		scan.immutable = append(scan.immutable, ownedNamespaceImmutable{path, state, guard.reason})
	}
	var retryUntil time.Time
	for {
		if err := ctx.Err(); err != nil {
			return err
		}
		if err := scan.check(); err != nil {
			return err
		}
		if !retryUntil.IsZero() && !time.Now().Before(retryUntil) {
			return errOwnedNamespaceLiveUnstable
		}
		err := inventoryOwnedNativeView(ctx, root, false, scan)
		// The original full identities survive every attempt, including a table
		// disappearance. A replaced ancestor can never become a fresh baseline.
		if anchorErr := scan.check(); anchorErr != nil {
			return anchorErr
		}
		if !errors.Is(err, errOwnedNamespaceDrift) {
			if err == errFinancialHistory {
				return errOwnedNamespaceEntryGuard
			}
			return err
		}
		if retryUntil.IsZero() {
			// A stable initial scan does not spend the live-churn allowance.
			retryUntil = time.Now().Add(ownedNamespaceRetryWindow)
		}
		if time.Until(retryUntil) < ownedNamespaceRetryDelay {
			return errOwnedNamespaceLiveUnstable
		}
		if err := scan.event("RETRY", ""); err != nil {
			return err
		}
		timer := time.NewTimer(ownedNamespaceRetryDelay)
		select {
		case <-ctx.Done():
			timer.Stop()
			return ctx.Err()
		case <-timer.C:
		}
	}
}

// Only an already enumerated canonical numeric table in a pinned live DB may
// disappear. Reparse/layout/link/identity errors never enter this classifier.
func (scan *ownedNamespaceScan) missing(relative string, err error) error {
	if !os.IsNotExist(err) || !ownedLiveNumericTable(relative) {
		return errOwnedRecovery
	}
	if err := scan.check(); err != nil {
		return err
	}
	return errOwnedNamespaceDrift
}
