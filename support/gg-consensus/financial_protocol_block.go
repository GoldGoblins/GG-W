package main

// The producer signs an immutable payment core. A bounded mining wrapper may
// change when the epoch/target changes without changing the block identity,
// account signatures, causal sequence or user payment intent.
import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
)

type financialProtocolBlockBody struct {
	CreatedAtNs uint64     `json:"created_at_ns,string"`
	Epoch       uint64     `json:"epoch,string"`
	GenesisHash string     `json:"genesis_hash"`
	Parents     []string   `json:"parents"`
	PaymentRoot string     `json:"payment_root"`
	Payments    []Envelope `json:"payments"`
	ProducerKey string     `json:"producer_key"`
	Rank        uint64     `json:"rank,string"`
	Schema      string     `json:"schema"`
	Sequence    uint64     `json:"sequence,string"`
	SourceHash  string     `json:"source_hash"`
}

type financialProtocolBlock struct {
	Body      financialProtocolBlockBody `json:"body"`
	Signature string                     `json:"signature"`
	Work      miningWorkSolution         `json:"work"`
}

type financialProtocolCore struct {
	Body      financialProtocolBlockBody `json:"body"`
	Signature string                     `json:"signature"`
}

type financialBlockWorkContext uint8

const (
	financialBlockWorkEpochMismatch financialBlockWorkContext = iota + 1
	financialBlockWorkAnchorMismatch
)

func (financialBlockWorkContext) Error() string { return errMiningWork.Error() }
func (financialBlockWorkContext) Unwrap() error { return errMiningWork }

func financialProtocolBlockID(block financialProtocolBlock) string {
	return hashHex(append([]byte(financialDomain+"DAG-BLOCK-CORE-v2\x00"), canonical(financialProtocolCore{Body: block.Body, Signature: block.Signature})...))
}

func (protocol *financialProtocolExecution) expectedBlockWork(ctx context.Context, block financialProtocolBlock, anchor string) (miningWorkJob, error) {
	return protocol.expectedBlockWorkForID(ctx, block, anchor, financialProtocolBlockID(block))
}

func (protocol *financialProtocolExecution) expectedBlockWorkForID(ctx context.Context, block financialProtocolBlock, anchor, id string) (miningWorkJob, error) {
	producer, err := protocol.producer(ctx, block.Body.ProducerKey, protocol.genesis)
	if err != nil {
		return miningWorkJob{}, err
	}
	epoch := protocol.state.Economics.NextEpoch
	height, root, target := protocol.state.WorkAnchorHeight, protocol.state.WorkAnchorRoot, protocol.state.WorkTarget
	if prior := protocol.state.PreviousProducerWork; prior != nil && block.Work.Job.Epoch == prior.Epoch &&
		protocol.state.validPreviousProducerWork(protocol.genesis, protocol.height) {
		epoch, height, root, target = prior.Epoch, prior.AnchorHeight, prior.AnchorRoot, prior.Target
	}
	if height > dagSegmentCounterMax-protocol.genesis.Protocol.MaxWorkHeights {
		return miningWorkJob{}, errFinancialProtocol
	}
	job := miningWorkJob{Epoch: epoch, ExpiresHeight: height + protocol.genesis.Protocol.MaxWorkHeights,
		Genesis: anchor, JobNonce: hashHex([]byte("GG-FINANCIAL-WORK-NONCE-v1\x00" + id + producer.Invite.Body.Nonce)), NetworkTarget: target,
		PayloadRoot: id, RewardAccount: producer.Invite.Body.RewardAccount, Schema: "gg.financial.mining-job.v1", ShareTarget: block.Work.Job.ShareTarget,
		StateHeight: height, StateRoot: root, WorkerKey: block.Work.Job.WorkerKey}
	if !job.valid() {
		return job, errMiningWork
	}
	return job, nil
}

func decodeFinancialProtocolBlock(ctx context.Context, raw []byte, source financialDagSource, anchor string, epoch uint64, when int64, protocols ...*financialProtocolExecution) (financialDagRecord, error) {
	if err := ctx.Err(); err != nil {
		return financialDagRecord{}, err
	}
	var block financialProtocolBlock
	if !source.hasProtocol() || len(raw) == 0 || len(raw) > DagMaxWire || decodeStrictLimited(raw, &block, financialMaxTransactions, 64) != nil {
		return financialDagRecord{}, errFinancialProtocol
	}
	body := block.Body
	start, _ := dagDecimalNs(source.StartedAtNs)
	if body.Schema != "gg.financial-dag.block.v2" || body.GenesisHash != anchor || body.SourceHash != source.hash() || !financialAccountAddress(body.ProducerKey) ||
		body.Epoch == 0 || body.Epoch > epoch || body.Sequence == 0 || body.Sequence > dagSegmentCounterMax || body.Rank == 0 || body.Rank > dagSegmentCounterMax ||
		body.CreatedAtNs < uint64(start) || body.CreatedAtNs > dagSegmentCounterMax-5000000000 || when < 0 || when > int64(dagSegmentCounterMax)-5000000000 ||
		when > 0 && body.CreatedAtNs > uint64(when)+5000000000 || body.Payments == nil || len(body.Payments) > financialMaxTransactions ||
		len(body.Parents) == 0 || len(body.Parents) > DagMaxParents || body.PaymentRoot != financialDagPaymentRoot(body.Payments) {
		return financialDagRecord{}, errFinancialProtocol
	}
	for index, parent := range body.Parents {
		if !pubPattern.MatchString(parent) || index > 0 && parent <= body.Parents[index-1] {
			return financialDagRecord{}, errFinancialProtocol
		}
	}
	key, _ := hex.DecodeString(body.ProducerKey)
	signature, err := hex.DecodeString(block.Signature)
	if err != nil || len(block.Signature) != 128 || hex.EncodeToString(signature) != block.Signature {
		return financialDagRecord{}, errFinancialProtocol
	}
	const signDomain = financialDomain + "DAG-BLOCK-SIGN-v2\x00"
	message := streamCanonicalDomainBytes(signDomain, body)
	bodyWire := message[len(signDomain):]
	const header = `{"body":`
	const signatureField = `,"signature":`
	signatureWire := canonical(block.Signature)
	tail, matched := bytes.CutPrefix(raw, []byte(header))
	if !matched {
		return financialDagRecord{}, errFinancialProtocol
	}
	tail, matched = bytes.CutPrefix(tail, bodyWire)
	if !matched {
		return financialDagRecord{}, errFinancialProtocol
	}
	expected := append([]byte(signatureField), signatureWire...)
	expected = append(expected, `,"work":`...)
	expected = append(expected, canonical(block.Work)...)
	expected = append(expected, '}')
	if !bytes.Equal(tail, expected) || !verifyTransactionSignature(key, message, signature) {
		return financialDagRecord{}, errFinancialProtocol
	}
	id := sha256.New()
	id.Write([]byte(financialDomain + "DAG-BLOCK-CORE-v2\x00" + header))
	id.Write(bodyWire)
	id.Write([]byte(signatureField))
	id.Write(signatureWire)
	id.Write([]byte("}"))
	record := financialDagRecord{Hash: hex.EncodeToString(id.Sum(nil)), Raw: raw, Protocol: &block,
		Block: financialDagBlock{Body: financialDagBlockBody{CreatedAtNs: body.CreatedAtNs, Epoch: body.Epoch, GenesisHash: body.GenesisHash, Parents: body.Parents,
			PaymentRoot: body.PaymentRoot, Payments: body.Payments, Producer: -1, Rank: body.Rank, Schema: body.Schema, Sequence: body.Sequence, SourceHash: body.SourceHash}, Signature: block.Signature}}
	if len(protocols) > 1 {
		return financialDagRecord{}, errFinancialProtocol
	}
	if len(protocols) == 1 && protocols[0] != nil {
		if err := record.verifyProtocolWork(ctx, protocols[0], anchor); err != nil {
			return financialDagRecord{}, err
		}
	}
	// Core-only decoding is used for already authenticated historical receipts.
	// Admission always requires the separately verified owned protocol context.
	return record, ctx.Err()
}

// Bind an authenticated core to the actual execution context. A previous
// candidate's verified share does not authorize work under the merged state.
func (record *financialDagRecord) verifyProtocolWork(ctx context.Context, protocol *financialProtocolExecution, anchor string) error {
	record.workShare = nil
	if record.Protocol == nil || protocol == nil {
		return errFinancialProtocol
	}
	block := *record.Protocol
	expected, err := protocol.expectedBlockWorkForID(ctx, block, anchor, record.Hash)
	if err != nil {
		return err
	}
	share, err := verifyMiningWork(expected, block.Work, protocol.height)
	if err != nil || !share.networkWork {
		// Keep the public validation error. Local inspection can distinguish
		// a claimed context mismatch from other invalid network work.
		if block.Work.Job.Epoch != expected.Epoch {
			return financialBlockWorkEpochMismatch
		}
		if block.Work.Job.StateHeight != expected.StateHeight || block.Work.Job.StateRoot != expected.StateRoot {
			return financialBlockWorkAnchorMismatch
		}
		return errMiningWork
	}
	if expected.Epoch != protocol.state.Economics.NextEpoch {
		// The old job proves ownership and binds the immutable core. The
		// digest also has to clear the target of the inclusion epoch.
		current := protocol.state.WorkTarget
		if share.identifier > current {
			return errMiningWork
		}
		target, err := hex.DecodeString(current)
		if err != nil {
			return errMiningWork
		}
		share.networkWeight = miningTargetWeight(target)
		share.overlapping = true
	}
	record.workShare = &share
	return nil
}
