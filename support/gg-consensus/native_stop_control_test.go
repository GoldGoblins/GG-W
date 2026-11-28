//go:build !js

package main

import (
	"bytes"
	"context"
	"os"
	"testing"
	"time"
)

type nativeStopCountClose struct {
	financialApplication
	count int
}

func (app *nativeStopCountClose) Close() error { app.count++; return app.financialApplication.Close() }

func TestNativeStopPreparedLedgerCancelledEntryClosesActualDBOnce(t *testing.T) {
	for _, missing := range []bool{false, true} {
		t.Run(map[bool]string{false: "cancelled", true: "nil_context"}[missing], func(t *testing.T) {
			model, _, _ := publicProtocolFixture(t)
			root := t.TempDir()
			app, err := newFinancialLedger(model.genesis, model.anchor, root, true)
			if err != nil {
				t.Fatal(err)
			}
			backend := app.financial.(*financialNativeApplication)
			want := canonical(app.state)
			counted := &nativeStopCountClose{financialApplication: app.financial}
			app.financial = counted
			ctx, cancel := context.WithCancel(context.Background())
			cancel()
			if missing {
				ctx = nil
			}
			if err = runNodeWithOwnedLedger([]byte("invalid unused bootstrap"), os.Getppid(), app, ctx, nil); err != errOwnedRecovery {
				t.Fatal("cancelled ownership entry lost primary error", err)
			}
			if counted.count != 1 || backend.store.db != nil {
				t.Fatal("transferred ledger not closed exactly once")
			}
			cold, err := newFinancialLedger(model.genesis, model.anchor, root, false)
			if err != nil {
				t.Fatal("actual LevelDB lease remained held", err)
			}
			defer cold.Close()
			if !bytes.Equal(canonical(cold.state), want) {
				t.Fatal("cancelled startup changed exact ledger")
			}
		})
	}
}

func TestNativeStopLifetimeNormalCancelUnblocksInputAndFinishesOnce(t *testing.T) {
	input, writer, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	defer input.Close()
	defer writer.Close()
	ctx, cancel, done, finish, err := ownedRecoveryLifetime(input, os.Getppid())
	if err != nil {
		t.Fatal(err)
	}
	defer finish()
	if nativeStopControlMarker(ctx) != "" {
		t.Fatal("absent event claimed")
	}
	readDone := make(chan error, 1)
	go func() { var value [1]byte; _, err := input.Read(value[:]); readDone <- err }()
	cancel()
	select {
	case err := <-readDone:
		if err == nil {
			t.Fatal("cancelled input remained readable")
		}
	case <-time.After(time.Second):
		t.Fatal("cancel did not release bootstrap read")
	}
	if ctx.Err() != context.Canceled || finish() != nil || finish() != nil {
		t.Fatal("lifetime not once-finished")
	}
	select {
	case <-done:
	default:
		t.Fatal("lifetime remained open")
	}
}
