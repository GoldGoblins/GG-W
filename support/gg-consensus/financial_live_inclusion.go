//go:build !js

package main

import (
	"context"
	"encoding/json"
	"errors"
	"time"

	abci "github.com/cometbft/cometbft/abci/types"
	cmtstore "github.com/cometbft/cometbft/store"
)

var (
	errFinancialLiveHistoryUnavailable = errors.New("GG_FINANCIAL_LIVE_HISTORY_UNAVAILABLE")
	errFinancialLiveHistoryCertificate = errors.New("GG_FINANCIAL_LIVE_HISTORY_CERTIFICATE")
)

type financialLiveInclusionRequest struct {
	CertificateHash string                            `json:"certificate_hash"`
	Selector        financialHistoryInclusionSelector `json:"selector"`
	StateRoot       string                            `json:"state_root"`
}

func (app *Ledger) enableFinancialLiveInclusion(owner context.Context, blocks *cmtstore.BlockStore) {
	backend, ok := app.financial.(*financialNativeApplication)
	if !ok || blocks == nil || !publicFinancialProtocol(app.genesis) || app.genesis.Protocol.Environment != "TESTNET" {
		return
	}
	// One bounded walk at a time keeps these larger reads from consuming all
	// the receipt-query credit in the process serving the running validator.
	active := make(chan struct{}, 1)
	app.mu.Lock()
	app.liveFinancialInclusion = func(ctx context.Context, request *abci.RequestQuery, state State) *abci.ResponseQuery {
		fail := func(err error) *abci.ResponseQuery {
			return &abci.ResponseQuery{Code: 3, Log: err.Error(), Height: request.Height}
		}
		if owner.Err() != nil || ctx.Err() != nil {
			return fail(errFinancialLiveHistoryUnavailable)
		}
		var query financialLiveInclusionRequest
		if request.Prove || request.Height < 1 || request.Height >= int64(dagSegmentCounterMax) || len(request.Data) > 1024 ||
			!decodeFinancialLiveInclusion(request.Data, &query) {
			return fail(errFinancialHistoryQuery)
		}
		select {
		case active <- struct{}{}:
			defer func() { <-active }()
		default:
			return fail(errFinancialLiveHistoryUnavailable)
		}
		work, cancel := context.WithTimeout(ctx, 12*time.Second)
		stop := context.AfterFunc(owner, cancel)
		defer cancel()
		defer stop()
		certificate, err := backend.financialLiveInclusionCertificate(work, blocks, state, request.Height, query)
		var page financialHistoryInclusionPage
		if err == nil {
			page, err = backend.store.historyInclusion(work, "", certificate, query.Selector, blocks)
		}
		if work.Err() != nil || errors.Is(err, errDagCandidateCredit) {
			return fail(errFinancialLiveHistoryUnavailable)
		}
		if err != nil {
			return fail(err)
		}
		return &abci.ResponseQuery{Height: page.Height, Value: canonical(page)}
	}
	app.mu.Unlock()
}

func decodeFinancialLiveInclusion(raw []byte, query *financialLiveInclusionRequest) bool {
	if decodeStrictLimited(raw, query, 5, 4) != nil || !pubPattern.MatchString(query.CertificateHash) || !pubPattern.MatchString(query.StateRoot) ||
		query.Selector.Start < 1 || query.Selector.Limit < 1 || query.Selector.Limit > 16 {
		return false
	}
	// encoding/json accepts alternate casing for struct field names. Require
	// the wire member names and supplied option types used by the CLI.
	var fields, selector map[string]json.RawMessage
	if json.Unmarshal(raw, &fields) != nil || len(fields) != 3 || fields["certificate_hash"] == nil || fields["state_root"] == nil ||
		json.Unmarshal(fields["selector"], &selector) != nil || selector["start"] == nil || selector["limit"] == nil {
		return false
	}
	for name, value := range selector {
		switch name {
		case "start", "limit":
		case "include_sdk_window":
			if string(value) != "true" && string(value) != "false" {
				return false
			}
		case "route_wallets":
			if query.Selector.RouteWallets == nil {
				return false
			}
		default:
			return false
		}
	}
	_, err := financialHistoryWalletIndex(query.Selector.RouteWallets)
	return err == nil
}

func (backend *financialNativeApplication) financialLiveInclusionCertificate(ctx context.Context, blocks *cmtstore.BlockStore,
	state State, height int64, query financialLiveInclusionRequest) (dagArchiveCertificate, error) {
	if state.Height == height && state.StateRoot != query.StateRoot {
		return dagArchiveCertificate{}, errFinancialLiveHistoryCertificate
	}
	if !backend.store.mu.TryLock() {
		return dagArchiveCertificate{}, errFinancialLiveHistoryUnavailable
	}
	recovery := backend.store.head.Recovery
	backend.store.mu.Unlock()
	var retained *dagArchiveCertificate
	if recovery != nil && recovery.Complete {
		retained = recovery.Certificate
	}
	var certificate dagArchiveCertificate
	genesis, anchor := backend.app.genesis, backend.app.anchor
	if retained != nil && retained.State.Height == height {
		certificate = *retained
	} else {
		signedHeight := height + 1
		if state.Height != height || blocks.Base() > signedHeight || blocks.Height() < signedHeight {
			return dagArchiveCertificate{}, errFinancialLiveHistoryUnavailable
		}
		signed := liveCheckpointSignedHeader(blocks, state, genesis)
		if signed == nil {
			return dagArchiveCertificate{}, errFinancialLiveHistoryCertificate
		}
		certificate = dagArchiveCertificate{Genesis: genesis, GenesisHash: anchor, State: state,
			Schema: "gg.consensus.proof.v1", SignedHeader: signed}
		var transitions []financialCommitteeTransition
		if retained != nil {
			transitions = retained.CommitteeTransitions
		}
		// Preserve slot/timeout failures from the journal while refusing a bad
		// committee witness as a certificate conflict.
		var readErr error
		readDecision := func(ctx context.Context, epoch uint64) (State, error) {
			decision, err := backend.CommitteeState(ctx, epoch)
			readErr = err
			return decision, err
		}
		if !attachFinancialCommitteeTransitions(ctx, &certificate, blocks, readDecision, transitions) {
			if readErr != nil {
				return dagArchiveCertificate{}, readErr
			}
			return dagArchiveCertificate{}, errFinancialLiveHistoryCertificate
		}
	}
	if certificate.State.StateRoot != query.StateRoot {
		return dagArchiveCertificate{}, errFinancialLiveHistoryCertificate
	}
	checked, _, err := checkedFinancialArchiveCertificate(certificate, financialArchiveCommand{
		Genesis: genesis, GenesisHash: anchor, MinimumCertificateHeight: height + 1, MinimumCertificateBlock: query.CertificateHash,
	})
	if err != nil {
		return dagArchiveCertificate{}, errFinancialLiveHistoryCertificate
	}
	return checked, nil
}
