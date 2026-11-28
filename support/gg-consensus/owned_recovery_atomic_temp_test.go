//go:build !js

package main

// Native filesystem/validator-load component tests. No SDK nodes start, no
// consensus votes are signed, and an atomic sibling never supplies authority.
import (
	"bytes"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	cmted "github.com/cometbft/cometbft/crypto/ed25519"
)

func TestOwnedRecoverySDKAtomicTempExactLayoutOnly(t *testing.T) {
	for _, item := range []struct {
		path string
		dir  bool
		want bool
	}{
		{"data/write-file-atomic-0", false, true},
		{"data/write-file-atomic-5108992997703934596", false, true},
		{"data/write-file-atomic-09223372036854775808", false, true},
		{"data/write-file-atomic-123", true, false},
		{"write-file-atomic-123", false, false},
		{"config/write-file-atomic-123", false, false},
		{"data/state.db/write-file-atomic-123", false, false},
		{"data/write-file-atomic-", false, false},
		{"data/write-file-atomic--1", false, false},
		{"data/write-file-atomic-+1", false, false},
		{"data/write-file-atomic-1.json", false, false},
		{"data/write-file-atomic-" + strings.Repeat("1", 21), false, false},
		{"data/write-file-atomic-１", false, false},
	} {
		t.Run(item.path, func(t *testing.T) {
			if got := ownedNativeLayout(filepath.FromSlash(item.path), item.dir); got != item.want {
				t.Fatal("unexpected SDK atomic-sibling namespace admission", got, item.want)
			}
		})
	}
}

func atomicTempRecoveryRoot(t *testing.T) (string, string) {
	t.Helper()
	root := t.TempDir()
	data := filepath.Join(root, "data")
	if err := os.Mkdir(data, 0700); err != nil {
		t.Fatal(err)
	}
	return root, filepath.Join(data, "write-file-atomic-5108992997703934596")
}

func TestOwnedRecoverySDKAtomicTempBoundedOpaqueBytesPreserveCanonicalAndOrphan(t *testing.T) {
	key := cmted.PrivKey(publicFixtureKey("opaque-atomic-temp-public-fixture"))
	for _, size := range []int{0, 440, ownedSDKAtomicWriteMax, ownedSDKAtomicWriteMax + 1} {
		t.Run(strconv.Itoa(size), func(t *testing.T) {
			root, orphan := atomicTempRecoveryRoot(t)
			canonical := filepath.Join(root, "data", "priv_validator_state.json")
			if _, err := initializeSafePV(key, canonical, "atomic-temp-fixture"); err != nil {
				t.Fatal(err)
			}
			beforeCanonical, err := os.ReadFile(canonical)
			if err != nil {
				t.Fatal(err)
			}
			beforeOrphan := bytes.Repeat([]byte{0x17}, size) // deliberately opaque, not parsed JSON
			if err = os.WriteFile(orphan, beforeOrphan, 0600); err != nil {
				t.Fatal(err)
			}
			ctx, _ := nativeRecoveryTestContext(t, io.Discard, "INVENTORY")
			for _, inventory := range []func() error{
				func() error { return inventoryOwnedNativeRoot(ctx, root) },
				func() error { return inventoryOwnedNativeNamespace(ctx, root) },
			} {
				err = inventory()
				if (err == nil) != (size <= ownedSDKAtomicWriteMax) {
					t.Fatal("atomic-sibling size/namespace check", size, err)
				}
			}
			if _, err = newSafePV(key, canonical, "atomic-temp-fixture"); err != nil {
				t.Fatal("canonical signer state stopped loading", err)
			}
			afterCanonical, ce := os.ReadFile(canonical)
			afterOrphan, oe := os.ReadFile(orphan)
			if ce != nil || oe != nil || !bytes.Equal(beforeCanonical, afterCanonical) || !bytes.Equal(beforeOrphan, afterOrphan) {
				t.Fatal("inventory or canonical load modified retained signer/opaque-sibling bytes", ce, oe)
			}
		})
	}
}

func TestOwnedRecoverySDKAtomicTempCannotSupplyMissingOrCorruptCanonicalSignerState(t *testing.T) {
	key := cmted.PrivKey(publicFixtureKey("opaque-atomic-temp-public-fixture"))
	for _, corrupt := range []bool{false, true} {
		root, orphan := atomicTempRecoveryRoot(t)
		canonical := filepath.Join(root, "data", "priv_validator_state.json")
		if _, err := initializeSafePV(key, canonical, "atomic-temp-fixture"); err != nil {
			t.Fatal(err)
		}
		valid, err := os.ReadFile(canonical)
		if err != nil {
			t.Fatal(err)
		}
		if err = os.WriteFile(orphan, valid, 0600); err != nil {
			t.Fatal(err)
		}
		var broken []byte
		if corrupt {
			broken = []byte("invalid canonical signer JSON; valid orphan is irrelevant")
			err = os.WriteFile(canonical, broken, 0600)
		} else {
			err = os.Remove(canonical)
		}
		if err != nil {
			t.Fatal(err)
		}
		ctx, _ := nativeRecoveryTestContext(t, io.Discard, "INVENTORY")
		if err = inventoryOwnedNativeRoot(ctx, root); err != nil {
			t.Fatal("opaque inventory cannot infer signer semantics", err)
		}
		if _, err = newSafePV(key, canonical, "atomic-temp-fixture"); err == nil {
			t.Fatal("valid atomic sibling supplied missing/corrupt canonical authority")
		}
		after, readErr := os.ReadFile(canonical)
		if corrupt && (readErr != nil || !bytes.Equal(after, broken)) || !corrupt && !os.IsNotExist(readErr) {
			t.Fatal("canonical state was recreated, repaired or promoted", readErr)
		}
		if after, err = os.ReadFile(orphan); err != nil || !bytes.Equal(after, valid) {
			t.Fatal("valid orphan moved/deleted/modified", err)
		}
	}
}

func TestOwnedRecoverySDKAtomicTempRejectsDirectoryHardlinkAndSymlink(t *testing.T) {
	for _, kind := range []string{"directory", "hardlink", "symlink"} {
		t.Run(kind, func(t *testing.T) {
			root, orphan := atomicTempRecoveryRoot(t)
			other := filepath.Join(t.TempDir(), "public-sibling-target")
			if err := os.WriteFile(other, []byte("opaque public policy fixture"), 0600); err != nil {
				t.Fatal(err)
			}
			var err error
			switch kind {
			case "directory":
				err = os.Mkdir(orphan, 0700)
			case "hardlink":
				err = os.Link(other, orphan)
			case "symlink":
				err = os.Symlink(other, orphan)
			}
			if err != nil {
				if kind == "directory" {
					t.Fatal(err)
				}
				t.Skip("host cannot create the isolated filesystem fixture")
			}
			ctx, _ := nativeRecoveryTestContext(t, io.Discard, "INVENTORY")
			if err = inventoryOwnedNativeRoot(ctx, root); err == nil {
				t.Fatal("opaque atomic sibling bypassed file identity/link policy", kind)
			}
			if err = inventoryOwnedNativeNamespace(ctx, root); err == nil {
				t.Fatal("final namespace accepted directory/link atomic sibling", kind)
			}
		})
	}
}
