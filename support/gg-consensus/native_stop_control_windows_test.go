//go:build windows && !js

package main

import (
	"context"
	"errors"
	"os"
	"strconv"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"golang.org/x/sys/windows"
)

func nativeStopTestHandles(t *testing.T) (windows.Handle, windows.Handle) {
	t.Helper()
	parent, err := windows.CreateEvent(nil, 1, 0, nil)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = windows.CloseHandle(parent) })
	var child windows.Handle
	if err := windows.DuplicateHandle(windows.CurrentProcess(), parent, windows.CurrentProcess(), &child, windows.SYNCHRONIZE, true, 0); err != nil {
		t.Fatal(err)
	}
	return parent, child
}

func nativeStopTestAPI() nativeStopWindowsAPI {
	return nativeStopWindowsAPI{wait: windows.WaitForSingleObject, close: windows.CloseHandle,
		disinherit: func(handle windows.Handle) error {
			return windows.SetHandleInformation(handle, windows.HANDLE_FLAG_INHERIT, 0)
		}}
}

func TestNativeStopWindowsReadyEventRequestsStopWithoutCancellingLiveCommit(t *testing.T) {
	parent, child := nativeStopTestHandles(t)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	control, err := newNativeWindowsStopControl(ctx, cancel, strconv.FormatUint(uint64(child), 10), nativeStopTestAPI())
	if err != nil {
		t.Fatal(err)
	}
	defer control.close()
	if err = control.ready(); err != nil {
		t.Fatal(err)
	}
	if err = windows.SetEvent(parent); err != nil {
		t.Fatal(err)
	}
	select {
	case <-control.requests():
	case <-time.After(time.Second):
		t.Fatal("normal READY event did not request Stop")
	}
	if ctx.Err() != nil {
		t.Fatal("ordinary stop cancelled already-admitted ABCI work")
	}
	cancel()
	if ctx.Err() != context.Canceled {
		t.Fatal("hard lifetime cancellation no longer works")
	}
}

func TestNativeStopWindowsPendingEventCannotAcquireReady(t *testing.T) {
	parent, child := nativeStopTestHandles(t)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	control, err := newNativeWindowsStopControl(ctx, cancel, strconv.FormatUint(uint64(child), 10), nativeStopTestAPI())
	if err != nil {
		t.Fatal(err)
	}
	defer control.close()
	if windows.SetEvent(parent) != nil {
		t.Fatal("set pending event")
	}
	if err = control.ready(); err == nil || ctx.Err() != context.Canceled {
		t.Fatal("pending stop granted READY")
	}
}

func TestNativeStopWindowsWaitFailureAfterReadyStillHardCancels(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	fail := make(chan struct{})
	api := nativeStopWindowsAPI{disinherit: func(windows.Handle) error { return nil }, close: func(windows.Handle) error { return nil },
		wait: func(_ windows.Handle, timeout uint32) (uint32, error) {
			if timeout == 0 {
				return uint32(windows.WAIT_TIMEOUT), nil
			}
			select {
			case <-fail:
				return windows.WAIT_FAILED, windows.ERROR_INVALID_HANDLE
			case <-time.After(time.Millisecond):
				return uint32(windows.WAIT_TIMEOUT), nil
			}
		}}
	control, err := newNativeWindowsStopControl(ctx, cancel, "4096", api)
	if err != nil {
		t.Fatal(err)
	}
	defer control.close()
	if err = control.ready(); err != nil {
		t.Fatal(err)
	}
	close(fail)
	select {
	case <-ctx.Done():
	case <-time.After(time.Second):
		t.Fatal("READY wait failure did not hard cancel")
	}
	if control.failure() != errNativeStopControlFailed {
		t.Fatal("wait failure lost typed error")
	}
	select {
	case <-control.requests():
		t.Fatal("failure disguised as ordinary stop")
	default:
	}
}

func TestNativeStopWindowsActualWaitOnlyRightsSignalAndCloseOnce(t *testing.T) {
	parent, child := nativeStopTestHandles(t)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	control, err := newNativeWindowsStopControl(ctx, cancel, strconv.FormatUint(uint64(child), 10), nativeStopTestAPI())
	if err != nil {
		_ = windows.CloseHandle(child)
		t.Fatal(err)
	}
	defer control.close()
	if !errors.Is(windows.SetEvent(child), windows.ERROR_ACCESS_DENIED) {
		t.Fatal("wait-only duplicate could signal")
	}
	if err := windows.SetEvent(parent); err != nil {
		t.Fatal(err)
	}
	select {
	case <-ctx.Done():
	case <-time.After(time.Second):
		t.Fatal("event did not cancel")
	}
	if err := control.close(); err != nil {
		t.Fatal(err)
	}
	if err := control.close(); err != nil {
		t.Fatal(err)
	}
	if _, err := windows.WaitForSingleObject(child, 0); !errors.Is(err, windows.ERROR_INVALID_HANDLE) {
		t.Fatal("child duplicate remained open")
	}
	if state, err := windows.WaitForSingleObject(parent, 0); err != nil || state != windows.WAIT_OBJECT_0 {
		t.Fatal("parent event was closed/reset")
	}
}

func TestNativeStopWindowsInvalidCanonicalOrUnusableHandleNeverBinds(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	for _, raw := range []string{"", "0", "01", "+1", "-1", " 4", "4 ", "0x4", "18446744073709551615"} {
		if _, err := newNativeWindowsStopControl(ctx, cancel, raw, nativeStopTestAPI()); !errors.Is(err, errNativeStopControlInvalid) {
			t.Fatal("malformed handle accepted")
		}
	}
	parent, child := nativeStopTestHandles(t)
	_ = parent
	if err := windows.CloseHandle(child); err != nil {
		t.Fatal(err)
	}
	if _, err := newNativeWindowsStopControl(ctx, cancel, strconv.FormatUint(uint64(child), 10), nativeStopTestAPI()); !errors.Is(err, errNativeStopControlInvalid) {
		t.Fatal("closed handle accepted")
	}
}

func TestNativeStopWindowsWaitFailureCancelsAndReturnsTypedFailure(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	var closed atomic.Int32
	api := nativeStopWindowsAPI{disinherit: func(windows.Handle) error { return nil }, close: func(windows.Handle) error { closed.Add(1); return nil },
		wait: func(_ windows.Handle, timeout uint32) (uint32, error) {
			if timeout == 0 {
				return uint32(windows.WAIT_TIMEOUT), nil
			}
			return windows.WAIT_FAILED, windows.ERROR_INVALID_HANDLE
		}}
	control, err := newNativeWindowsStopControl(ctx, cancel, "4096", api)
	if err != nil {
		t.Fatal(err)
	}
	select {
	case <-ctx.Done():
	case <-time.After(time.Second):
		t.Fatal("wait failure did not cancel")
	}
	if !errors.Is(control.failure(), errNativeStopControlFailed) || !errors.Is(control.close(), errNativeStopControlFailed) || closed.Load() != 1 {
		t.Fatal("wait failure lost or handle not closed")
	}
}

func TestNativeStopWindowsContextShutdownNeverClosesDuringWaitAndIsOnce(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	entered := make(chan struct{})
	release := make(chan struct{})
	var once sync.Once
	var waiting, badClose atomic.Bool
	var closed atomic.Int32
	api := nativeStopWindowsAPI{disinherit: func(windows.Handle) error { return nil }, close: func(windows.Handle) error {
		if waiting.Load() {
			badClose.Store(true)
		}
		closed.Add(1)
		return nil
	}, wait: func(_ windows.Handle, timeout uint32) (uint32, error) {
		if timeout == 0 {
			return uint32(windows.WAIT_TIMEOUT), nil
		}
		waiting.Store(true)
		once.Do(func() { close(entered) })
		<-release
		waiting.Store(false)
		return uint32(windows.WAIT_TIMEOUT), nil
	}}
	control, err := newNativeWindowsStopControl(ctx, cancel, "4096", api)
	if err != nil {
		t.Fatal(err)
	}
	select {
	case <-entered:
	case <-time.After(time.Second):
		t.Fatal("wait never entered")
	}
	cancel()
	finished := make(chan error, 1)
	go func() { finished <- control.close() }()
	select {
	case <-finished:
		t.Fatal("closed while wait still blocked")
	case <-time.After(10 * time.Millisecond):
	}
	close(release)
	select {
	case err := <-finished:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(time.Second):
		t.Fatal("watcher not drained")
	}
	var callers sync.WaitGroup
	for i := 0; i < 8; i++ {
		callers.Add(1)
		go func() {
			defer callers.Done()
			if control.close() != nil {
				t.Error("repeat close failed")
			}
		}()
	}
	callers.Wait()
	if badClose.Load() || closed.Load() != 1 {
		t.Fatal("unsafe or duplicate close")
	}
}

func TestNativeStopWindowsLegacyBindsBeforeBlockedBootstrapWithoutStartingSDK(t *testing.T) {
	parent, child := nativeStopTestHandles(t)
	t.Setenv(nativeStopEventEnvName, strconv.FormatUint(uint64(child), 10))
	input, writer, err := os.Pipe()
	if err != nil {
		_ = windows.CloseHandle(child)
		t.Fatal(err)
	}
	defer input.Close()
	defer writer.Close()
	finished := make(chan error, 1)
	go func() { finished <- runLegacyPersistentNodeInput(input, os.Getppid()) }()
	if err := windows.SetEvent(parent); err != nil {
		t.Fatal(err)
	}
	select {
	case err := <-finished:
		if !errors.Is(err, context.Canceled) {
			t.Fatal("blocked startup did not cancel")
		}
	case <-time.After(time.Second):
		t.Fatal("legacy bootstrap remained blocked")
	}
	if _, present := os.LookupEnv(nativeStopEventEnvName); present {
		t.Fatal("per-child capability left in environment")
	}
}

func TestNativeStopWindowsMarkerOnlyAfterBindingAndInvalidBeforeFrames(t *testing.T) {
	t.Setenv(nativeStopEventEnvName, "not-a-handle")
	input, writer, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	defer input.Close()
	defer writer.Close()
	if _, _, _, _, err := ownedRecoveryLifetime(input, os.Getppid()); !errors.Is(err, errNativeStopControlInvalid) {
		t.Fatal("bad control consumed bootstrap")
	}
	parent, child := nativeStopTestHandles(t)
	_ = parent
	t.Setenv(nativeStopEventEnvName, strconv.FormatUint(uint64(child), 10))
	ctx, _, _, finish, err := ownedRecoveryLifetime(input, os.Getppid())
	if err != nil {
		t.Fatal(err)
	}
	defer finish()
	if nativeStopControlMarker(ctx) != nativeStopReadyMarker {
		t.Fatal("bound control not attested")
	}
	if err := finish(); err != nil {
		t.Fatal(err)
	}
}
