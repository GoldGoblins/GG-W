//go:build !js

package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"
)

// Public deterministic fixtures only; no listener, node or real wallet.
type protocolTrafficFixtureConn struct {
	read       io.Reader
	written    bytes.Buffer
	readError  bool
	writeError bool
}

func (connection *protocolTrafficFixtureConn) Read(raw []byte) (int, error) {
	if connection.readError {
		copy(raw, []byte("abc"))
		return 3, io.ErrUnexpectedEOF
	}
	return connection.read.Read(raw)
}
func (connection *protocolTrafficFixtureConn) Write(raw []byte) (int, error) {
	if connection.writeError {
		return 2, io.ErrClosedPipe
	}
	return connection.written.Write(raw)
}
func (*protocolTrafficFixtureConn) Close() error                     { return nil }
func (*protocolTrafficFixtureConn) LocalAddr() net.Addr              { return nil }
func (*protocolTrafficFixtureConn) RemoteAddr() net.Addr             { return nil }
func (*protocolTrafficFixtureConn) SetDeadline(time.Time) error      { return nil }
func (*protocolTrafficFixtureConn) SetReadDeadline(time.Time) error  { return nil }
func (*protocolTrafficFixtureConn) SetWriteDeadline(time.Time) error { return nil }

func TestProtocolTransportTrafficCountsPartialErrorsWithoutChangingResults(t *testing.T) {
	raw := &protocolTrafficFixtureConn{readError: true, writeError: true}
	counted := &protocolTransportTrafficConn{Conn: raw}
	buffer := make([]byte, 8)
	if n, err := counted.Read(buffer); n != 3 || !errors.Is(err, io.ErrUnexpectedEOF) || string(buffer[:3]) != "abc" {
		t.Fatal("partial read changed", n, err)
	}
	if n, err := counted.Write(buffer); n != 2 || !errors.Is(err, io.ErrClosedPipe) {
		t.Fatal("partial write changed", n, err)
	}
	view := counted.snapshot(0)
	if view["received_bytes"] != "3" || view["sent_bytes"] != "2" || view["requests"] != "0" {
		t.Fatal("partial bytes disappeared", view)
	}
}

func TestProtocolTransportTrafficLocalSamplesDoNotSendOrConsumeRemoteSequence(t *testing.T) {
	genesis := strings.Repeat("a", 64)
	local := map[string]any{"schema": "gg.protocol.transport-frame.v1", "event": "LOCAL_TRAFFIC", "genesis_hash": genesis, "id": 0}
	request := func(id uint64) protocolTransportFrame {
		return protocolTransportFrame{Schema: "gg.protocol.transport-frame.v1", Event: "REQUEST", Genesis: genesis, ID: id, Payload: json.RawMessage(`{"method":"state"}`)}
	}
	reply := func(id uint64) protocolTransportFrame {
		return protocolTransportFrame{Schema: "gg.protocol.transport-frame.v1", Event: "RESPONSE", Genesis: genesis, ID: id, Payload: json.RawMessage(`{"public":"fixture"}`)}
	}
	var input, remoteReplies, wanted bytes.Buffer
	for _, id := range []uint64{1, 2} {
		input.Write(transportWire(canonical(local)))
		input.Write(transportWire(canonical(request(id))))
		remoteReplies.Write(transportWire(canonical(reply(id))))
		wanted.Write(transportWire(canonical(request(id))))
	}
	input.Write(transportWire(canonical(local)))
	raw := &protocolTrafficFixtureConn{read: &remoteReplies}
	counted := &protocolTransportTrafficConn{Conn: raw}
	var samples []map[string]string
	var remoteIDs []uint64
	emit := func(value any) error {
		if frame, ok := value.(protocolTransportFrame); ok {
			remoteIDs = append(remoteIDs, frame.ID)
			return nil
		}
		var frame struct {
			ID      *uint64           `json:"id"`
			Event   string            `json:"event"`
			Payload map[string]string `json:"payload"`
		}
		if json.Unmarshal(canonical(value), &frame) != nil || frame.ID == nil || *frame.ID != 0 || frame.Event != "TRAFFIC" {
			t.Fatal("missing explicit local identity")
		}
		samples = append(samples, frame.Payload)
		return nil
	}
	if err := runProtocolTransportClientRequests(&input, emit, counted, counted, genesis); err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(raw.written.Bytes(), wanted.Bytes()) || len(remoteIDs) != 2 || remoteIDs[0] != 1 || remoteIDs[1] != 2 || len(samples) != 3 {
		t.Fatal("local sample leaked to peer or consumed remote ID")
	}
	for i, sample := range samples {
		if len(sample) != 5 || sample["schema"] != protocolTransportTrafficSchema || sample["scope"] != "ENCRYPTED_TCP_STREAM" || sample["requests"] != strconv.Itoa(i) {
			t.Fatal("wrong sample identity", sample)
		}
		expectedSent := i * len(transportWire(canonical(request(1))))
		expectedReceived := i * len(transportWire(canonical(reply(1))))
		if sample["sent_bytes"] != strconv.Itoa(expectedSent) || sample["received_bytes"] != strconv.Itoa(expectedReceived) {
			t.Fatal("local pipe bytes counted as remote stream", sample)
		}
	}
}

func TestProtocolTransportTrafficMalformedLocalSampleFailsBeforeNetwork(t *testing.T) {
	genesis := strings.Repeat("a", 64)
	for _, change := range []string{"genesis", "id", "missing-id", "payload-null", "peer-empty", "schema", "case-alias"} {
		t.Run(change, func(t *testing.T) {
			request := map[string]any{"schema": "gg.protocol.transport-frame.v1", "event": "LOCAL_TRAFFIC", "genesis_hash": genesis, "id": 0}
			switch change {
			case "genesis":
				request["genesis_hash"] = strings.Repeat("b", 64)
			case "id":
				request["id"] = 1
			case "missing-id":
				delete(request, "id")
			case "payload-null":
				request["payload"] = nil
			case "peer-empty":
				request["peer_key"] = ""
			case "schema":
				request["schema"] = "gg.protocol.transport-frame.v0"
			case "case-alias":
				for _, key := range []string{"schema", "event", "genesis_hash"} {
					request[strings.ToUpper(key)] = request[key]
					delete(request, key)
				}
			}
			raw := &protocolTrafficFixtureConn{read: bytes.NewReader(nil)}
			counted := &protocolTransportTrafficConn{Conn: raw}
			emitted := false
			err := runProtocolTransportClientRequests(bytes.NewReader(transportWire(canonical(request))), func(any) error { emitted = true; return nil }, counted, counted, genesis)
			if err == nil || emitted || raw.written.Len() != 0 || counted.received.Load() != 0 {
				t.Fatal("malformed local command escaped its pipe")
			}
		})
	}
	for _, event := range []string{"HELLO", "REQUEST", "RESPONSE", "TRAFFIC"} {
		value := protocolTransportFrame{Schema: "gg.protocol.transport-frame.v1", Event: event, TrafficSchema: protocolTransportTrafficSchema}
		if _, err := decodeProtocolTransportFrame(canonical(value)); err == nil {
			t.Fatal("traffic capability accepted outside local READY", event)
		}
	}
}

func TestProtocolTransportTrafficActualSDKCiphertextIncludesHandshakeAndOverhead(t *testing.T) {
	serverKey, clientKey := publicTransportKey("traffic-server"), publicTransportKey("traffic-client")
	serverPublic, clientPublic := hex.EncodeToString(serverKey.PubKey().Bytes()), hex.EncodeToString(clientKey.PubKey().Bytes())
	genesis := strings.Repeat("c", 64)
	serverSocket, clientSocket := net.Pipe()
	serverCount := &protocolTransportTrafficConn{Conn: serverSocket}
	clientCount := &protocolTransportTrafficConn{Conn: clientSocket}
	defer serverCount.Close()
	defer clientCount.Close()
	done := make(chan error, 1)
	go func() {
		connection, _, _, err := protocolTransportConnectionUsing(serverCount, serverKey, "", genesis, true, map[string]bool{clientPublic: true}, nil)
		if err != nil {
			done <- err
			return
		}
		raw, err := readProtocolTransportFrame(connection)
		if err == nil {
			var request protocolTransportFrame
			request, err = decodeProtocolTransportFrame(raw)
			if err == nil {
				err = writeProtocolTransportFrame(connection, protocolTransportFrame{Schema: "gg.protocol.transport-frame.v1", Event: "RESPONSE", Genesis: genesis, ID: request.ID, Payload: json.RawMessage(`{"public":"fixture"}`)})
			}
		}
		done <- err
	}()
	connection, _, _, err := protocolTransportConnectionUsing(clientCount, clientKey, serverPublic, genesis, false, nil, nil)
	if err != nil {
		t.Fatal(err)
	}
	beforeSent, beforeReceived := clientCount.sent.Load(), clientCount.received.Load()
	if beforeSent == 0 || beforeReceived == 0 {
		t.Fatal("SDK handshake was not counted")
	}
	if err = clientCount.SetDeadline(time.Now().Add(3 * time.Second)); err != nil {
		t.Fatal(err)
	}
	request := protocolTransportFrame{Schema: "gg.protocol.transport-frame.v1", Event: "REQUEST", Genesis: genesis, ID: 1, Payload: json.RawMessage(`{"method":"state"}`)}
	if err = writeProtocolTransportFrame(connection, request); err != nil {
		t.Fatal(err)
	}
	if _, err = readProtocolTransportFrame(connection); err != nil {
		t.Fatal(err)
	}
	select {
	case err = <-done:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(3 * time.Second):
		t.Fatal("public fixture did not terminate")
	}
	if clientCount.sent.Load()-beforeSent <= uint64(len(transportWire(canonical(request)))) || clientCount.received.Load() <= beforeReceived {
		t.Fatal("ciphertext overhead was replaced with payload size")
	}
	if clientCount.sent.Load() != serverCount.received.Load() || clientCount.received.Load() != serverCount.sent.Load() {
		t.Fatal("actual endpoint stream counts disagree")
	}
}

func TestProtocolTransportTrafficAtomicSnapshotsDuringBothDirections(t *testing.T) {
	// Both directions below use public partial-error fixtures without shared
	// buffer mutation; atomic increments must retain every returned byte.
	counted := &protocolTransportTrafficConn{Conn: &protocolTrafficFixtureConn{readError: true, writeError: true}}
	var group sync.WaitGroup
	for i := 0; i < 64; i++ {
		group.Add(1)
		go func() {
			defer group.Done()
			buffer := make([]byte, 8)
			counted.Read(buffer)
			counted.Write(buffer)
			counted.snapshot(0)
		}()
	}
	group.Wait()
	if counted.received.Load() != 64*3 || counted.sent.Load() != 64*2 {
		t.Fatal("concurrent socket bytes lost")
	}
}
