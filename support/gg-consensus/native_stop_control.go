//go:build !js

package main

import (
	"context"
	"errors"
)

// This local process-lifetime channel is not a protocol, signer or recovery grant.
const nativeStopEventEnvName = "GG_NATIVE_STOP_EVENT_HANDLE"
const nativeStopReadyMarker = "WINDOWS_EVENT_V1"

var errNativeStopControlInvalid = errors.New("GG_NATIVE_STOP_CONTROL_INVALID")
var errNativeStopControlFailed = errors.New("GG_NATIVE_STOP_CONTROL_FAILED")

type nativeStopControl interface {
	close() error
	failure() error
}

type nativeStopContextKey struct{}

type nativeReadyStopControl interface {
	ready() error
	requests() <-chan struct{}
}

func nativeStopControlReady(ctx context.Context) error {
	if control, ok := ctx.Value(nativeStopContextKey{}).(nativeReadyStopControl); ok {
		return control.ready()
	}
	return nil
}

func nativeStopControlRequests(ctx context.Context) <-chan struct{} {
	if control, ok := ctx.Value(nativeStopContextKey{}).(nativeReadyStopControl); ok {
		return control.requests()
	}
	return nil
}

func bindNativeStopControl(ctx context.Context, cancel context.CancelFunc) (context.Context, nativeStopControl, error) {
	control, err := openNativeStopControl(ctx, cancel)
	if err != nil || control == nil {
		return ctx, control, err
	}
	return context.WithValue(ctx, nativeStopContextKey{}, control), control, nil
}

func nativeStopControlMarker(ctx context.Context) string {
	if control, ok := ctx.Value(nativeStopContextKey{}).(nativeStopControl); ok && control != nil && control.failure() == nil {
		return nativeStopReadyMarker
	}
	return ""
}

func nativeStopControlFailure(ctx context.Context) error {
	if control, ok := ctx.Value(nativeStopContextKey{}).(nativeStopControl); ok && control != nil {
		return control.failure()
	}
	return nil
}
