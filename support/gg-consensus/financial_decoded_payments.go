package main

// Each use of a decoded payment checks its exact canonical wire. Prepare may
// carry static authentication from admission into the merge of that proposal.
import (
	"context"
	"crypto/sha256"
	"errors"
	"sync"
)

type financialDecodedPayment struct {
	value     Envelope
	wireHash  [32]byte
	wireBytes int
}

type financialProposalAuthentication struct {
	anchor string
	inputs [32]byte
}

// Only detached payment authentication is retained. Each original's mining
// work and state-dependent admission are checked again on every use.
type financialPaymentAuthenticationEntry struct {
	core  string
	value financialProposalAuthentication
}

type financialPaymentAuthenticationCache struct {
	mu     sync.Mutex
	values map[string]financialProposalAuthentication
	order  [DagMaxBatchBlocks]string
	next   int
}

func (cache *financialPaymentAuthenticationCache) lookup(core string) financialProposalAuthentication {
	cache.mu.Lock()
	defer cache.mu.Unlock()
	return cache.values[core]
}

func (cache *financialPaymentAuthenticationCache) remember(ctx context.Context, entries []financialPaymentAuthenticationEntry) error {
	cache.mu.Lock()
	defer cache.mu.Unlock()
	if err := ctx.Err(); err != nil {
		return err
	}
	for _, entry := range entries {
		if entry.value.anchor == "" {
			continue
		}
		if cache.values == nil {
			cache.values = make(map[string]financialProposalAuthentication)
		}
		if _, exists := cache.values[entry.core]; !exists {
			delete(cache.values, cache.order[cache.next])
			cache.order[cache.next] = entry.core
			cache.next = (cache.next + 1) % len(cache.order)
		}
		cache.values[entry.core] = entry.value
	}
	return nil
}

type financialDecodedPayments struct {
	values   []financialDecodedPayment
	proposal *financialProposalAuthentication
}

type financialPreparedPayments struct {
	core    string
	inputs  [][]byte
	decoded *financialDecodedPayments
}

func (decoded *financialDecodedPayments) orderedWireDigest() [32]byte {
	digest := sha256.New()
	for _, value := range decoded.values {
		digest.Write(value.wireHash[:])
	}
	var result [32]byte
	copy(result[:], digest.Sum(nil))
	return result
}

func ownedFinancialEnvelope(value Envelope) Envelope {
	if value.Body.MaxFee != nil {
		fee := *value.Body.MaxFee
		value.Body.MaxFee = &fee
	}
	return value
}

func prepareFinancialDecodedPayments(values []Envelope) ([][]byte, *financialDecodedPayments, error) {
	if len(values) > financialMaxTransactions {
		return nil, nil, errors.New("GG_FINANCIAL_BATCH_LIMIT")
	}
	inputs := make([][]byte, len(values))
	decoded := &financialDecodedPayments{values: make([]financialDecodedPayment, len(values))}
	remaining := financialMaxInputBytes
	for index, value := range values {
		value = ownedFinancialEnvelope(value)
		raw := canonical(value)
		if len(raw) == 0 || len(raw) > MaxTxBytes || len(raw) > remaining {
			return nil, nil, errors.New("GG_FINANCIAL_BATCH_LIMIT")
		}
		remaining -= len(raw)
		inputs[index] = raw
		decoded.values[index] = financialDecodedPayment{value: value, wireHash: sha256.Sum256(raw), wireBytes: len(raw)}
	}
	return inputs, decoded, nil
}

func (decoded *financialDecodedPayments) envelope(index int, raw []byte) (Envelope, error) {
	if decoded == nil || index < 0 || index >= len(decoded.values) {
		return Envelope{}, errors.New("GG_FINANCIAL_BATCH_INVALID_TRANSACTION")
	}
	value := decoded.values[index]
	if len(raw) != value.wireBytes || sha256.Sum256(raw) != value.wireHash {
		return Envelope{}, errors.New("GG_FINANCIAL_BATCH_INVALID_TRANSACTION")
	}
	// A consumer cannot mutate the binding's private MaxFee through a returned
	// pointer. Strings and all other Body fields are immutable values.
	return ownedFinancialEnvelope(value.value), nil
}
