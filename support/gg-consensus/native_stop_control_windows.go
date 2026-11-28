//go:build windows && !js

package main

import (
	"context"
	"os"
	"strconv"
	"sync"
	"sync/atomic"
	"time"

	"golang.org/x/sys/windows"
)

const nativeStopWaitMilliseconds = 50
const nativeStopWatchCloseWait = 500 * time.Millisecond

type nativeStopWindowsAPI struct {
	wait       func(windows.Handle, uint32) (uint32, error)
	disinherit func(windows.Handle) error
	close      func(windows.Handle) error
}

func nativeStopControlRequested() bool {
	_, present := os.LookupEnv(nativeStopEventEnvName)
	return present
}

func openNativeStopControl(ctx context.Context, cancel context.CancelFunc) (nativeStopControl, error) {
	raw, present := os.LookupEnv(nativeStopEventEnvName)
	if !present {
		return nil, nil
	}
	// Never forward this per-child capability to another process or command.
	if os.Unsetenv(nativeStopEventEnvName) != nil {
		return nil, errNativeStopControlInvalid
	}
	api := nativeStopWindowsAPI{wait: windows.WaitForSingleObject, close: windows.CloseHandle,
		disinherit: func(handle windows.Handle) error {
			return windows.SetHandleInformation(handle, windows.HANDLE_FLAG_INHERIT, 0)
		}}
	return newNativeWindowsStopControl(ctx, cancel, raw, api)
}

type nativeWindowsStopControl struct {
	mu         sync.Mutex
	ctx        context.Context
	cancel     context.CancelFunc
	readyState bool
	request    chan struct{}
	handle     windows.Handle
	api        nativeStopWindowsAPI
	stop       chan struct{}
	stopped    chan struct{}
	failed     atomic.Bool
	closeOnce  sync.Once
	closeError error
}

func newNativeWindowsStopControl(ctx context.Context, cancel context.CancelFunc, raw string, api nativeStopWindowsAPI) (*nativeWindowsStopControl, error) {
	value, err := strconv.ParseUint(raw, 10, strconv.IntSize)
	if err != nil || value == 0 || value >= uint64(^uintptr(0))-1 || strconv.FormatUint(value, 10) != raw {
		return nil, errNativeStopControlInvalid
	}
	handle := windows.Handle(value)
	// The trusted foreground launcher creates the unnamed manual-reset event
	// and duplicates SYNCHRONIZE-only rights. Native never opens a PID/name or
	// acquires extra rights; it adopts exactly this inherited duplicate.
	if api.disinherit(handle) != nil {
		_ = api.close(handle)
		return nil, errNativeStopControlInvalid
	}
	state, waitErr := api.wait(handle, 0)
	if waitErr != nil || (state != windows.WAIT_OBJECT_0 && state != uint32(windows.WAIT_TIMEOUT)) {
		_ = api.close(handle)
		return nil, errNativeStopControlInvalid
	}
	control := &nativeWindowsStopControl{ctx: ctx, cancel: cancel, request: make(chan struct{}), handle: handle, api: api, stop: make(chan struct{}), stopped: make(chan struct{})}
	go func() {
		defer close(control.stopped)
		if state == windows.WAIT_OBJECT_0 {
			control.signal()
			return
		}
		for {
			select {
			case <-ctx.Done():
				return
			case <-control.stop:
				return
			default:
			}
			state, waitErr := api.wait(handle, nativeStopWaitMilliseconds)
			if waitErr != nil || (state != windows.WAIT_OBJECT_0 && state != uint32(windows.WAIT_TIMEOUT)) {
				control.failed.Store(true)
				cancel()
				return
			}
			if state == windows.WAIT_OBJECT_0 {
				control.signal()
				return
			}
		}
	}()
	return control, nil
}

func (control *nativeWindowsStopControl) signal() {
	control.mu.Lock()
	defer control.mu.Unlock()
	if !control.readyState {
		control.cancel()
		return
	}
	close(control.request) // the event watcher delivers exactly once
}

func (control *nativeWindowsStopControl) ready() error {
	control.mu.Lock()
	defer control.mu.Unlock()
	if err := control.ctx.Err(); err != nil {
		return err
	}
	if err := control.failure(); err != nil {
		return err
	}
	state, err := control.api.wait(control.handle, 0)
	if err != nil || (state != windows.WAIT_OBJECT_0 && state != uint32(windows.WAIT_TIMEOUT)) {
		control.failed.Store(true)
		control.cancel()
		return errNativeStopControlFailed
	}
	if state == windows.WAIT_OBJECT_0 {
		control.cancel()
		return control.ctx.Err()
	}
	control.readyState = true
	return nil
}

func (control *nativeWindowsStopControl) requests() <-chan struct{} { return control.request }

func (control *nativeWindowsStopControl) failure() error {
	if control.failed.Load() {
		return errNativeStopControlFailed
	}
	return nil
}

func (control *nativeWindowsStopControl) close() error {
	control.closeOnce.Do(func() {
		close(control.stop)
		timer := time.NewTimer(nativeStopWatchCloseWait)
		defer timer.Stop()
		select {
		case <-control.stopped:
			// Close only after no thread can still be waiting on this handle.
			if control.api.close(control.handle) != nil {
				control.failed.Store(true)
			}
		case <-timer.C:
			// Keep the handle alive until process exit; never close under a wait.
			control.failed.Store(true)
		}
		control.closeError = control.failure()
	})
	return control.closeError
}
