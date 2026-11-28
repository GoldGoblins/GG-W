//go:build windows && !js

package main

import (
	"errors"
	"testing"

	"golang.org/x/sys/windows"
)

func TestOwnedNamespaceLiveWindowsHigh128IdentityOrVolumeNeverBecomesMTimeRetry(t *testing.T) {
	for _, fault := range []string{"held-high128", "current-high128", "volume64"} {
		t.Run(fault, func(t *testing.T) {
			_, path := ownedNamespaceFixture(t)
			ops := financialHistoryDirectoryDefaultIO()
			inspect, open := ops.inspect, ops.open
			var held windows.Handle
			changed := false
			ops.open = func(path string) (windows.Handle, error) {
				handle, err := open(path)
				if held == 0 && err == nil {
					held = handle
				}
				return handle, err
			}
			ops.inspect = func(handle windows.Handle) (financialHistoryDirectoryIdentity, error) {
				identity, err := inspect(handle)
				if changed {
					switch fault {
					case "held-high128":
						if handle == held {
							identity.ID[15] ^= 1 // The low64 bits remain unchanged.
						}
					case "current-high128":
						if handle != held {
							identity.ID[15] ^= 1
						}
					case "volume64":
						identity.Volume ^= uint64(1) << 63
					}
				}
				return identity, err
			}
			file, check, err := financialRecoveryWindowsOpenLiveDirectory(path, ops)
			if err != nil {
				t.Fatal(err)
			}
			defer file.Close()
			ownedNamespaceChangeTime(t, path)
			changed = true
			if err := check(); err == nil || errors.Is(err, errOwnedNamespaceDrift) {
				t.Fatal("full identity failure was reduced to mtime-only churn", fault, err)
			}
		})
	}
}
