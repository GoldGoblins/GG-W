//go:build !windows && !js

package main

import "context"

// POSIX signal/session/parent-loss behavior is unchanged.
func nativeStopControlRequested() bool { return false }
func openNativeStopControl(context.Context, context.CancelFunc) (nativeStopControl, error) {
	return nil, nil
}
