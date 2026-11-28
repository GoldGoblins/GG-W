//go:build !js

package main

// These are local observations of the client's encrypted TCP stream. They
// attest no payment, certificate, memory peak, packet overhead or remote fact.
import (
	"encoding/json"
	"io"
	"net"
	"strconv"
	"sync/atomic"
	"time"
)

const protocolTransportTrafficSchema = "gg.protocol.transport-traffic.v1"

type protocolTransportTrafficConn struct {
	net.Conn
	sent     atomic.Uint64
	received atomic.Uint64
}

func (connection *protocolTransportTrafficConn) Read(raw []byte) (int, error) {
	n, err := connection.Conn.Read(raw)
	if n > 0 {
		connection.received.Add(uint64(n))
	}
	return n, err
}

func (connection *protocolTransportTrafficConn) Write(raw []byte) (int, error) {
	n, err := connection.Conn.Write(raw)
	if n > 0 {
		connection.sent.Add(uint64(n))
	}
	return n, err
}

func (connection *protocolTransportTrafficConn) snapshot(requests uint64) map[string]string {
	return map[string]string{"schema": protocolTransportTrafficSchema, "scope": "ENCRYPTED_TCP_STREAM",
		"sent_bytes":     strconv.FormatUint(connection.sent.Load(), 10),
		"received_bytes": strconv.FormatUint(connection.received.Load(), 10),
		"requests":       strconv.FormatUint(requests, 10)}
}

func runProtocolTransportClientRequests(reader io.Reader, emit func(any) error, connection io.ReadWriter, traffic *protocolTransportTrafficConn, genesis string) error {
	counter := uint64(0)
	for {
		raw, err := readProtocolTransportFrame(reader)
		if err == io.EOF {
			return nil
		}
		if err != nil {
			return errProtocolTransport
		}
		request, err := decodeProtocolTransportFrame(raw)
		if err != nil || request.Genesis != genesis {
			return errProtocolTransport
		}
		if request.Event == "LOCAL_TRAFFIC" {
			var fields map[string]json.RawMessage
			if json.Unmarshal(raw, &fields) != nil || len(fields) != 4 || fields["schema"] == nil || fields["event"] == nil || fields["genesis_hash"] == nil || fields["id"] == nil || string(fields["id"]) != "0" || request.Peer != "" || request.Error != "" || request.Payload != nil || request.ID != 0 {
				return errProtocolTransport
			}
			// A map retains explicit id:0 without altering legacy wire omitempty.
			response := map[string]any{"schema": "gg.protocol.transport-frame.v1", "event": "TRAFFIC",
				"genesis_hash": genesis, "id": 0, "payload": traffic.snapshot(counter)}
			if emit(response) != nil {
				return errProtocolTransport
			}
			continue
		}
		if counter == ^uint64(0) || request.ID != counter+1 || request.Event != "REQUEST" || request.Peer != "" || request.Error != "" || len(request.Payload) == 0 || len(request.Payload) > 65536 {
			return errProtocolTransport
		}
		counter = request.ID
		_ = traffic.SetDeadline(time.Now().Add(30 * time.Second))
		if writeProtocolTransportFrame(connection, request) != nil {
			return errProtocolTransport
		}
		raw, err = readProtocolTransportFrame(connection)
		if err != nil {
			return errProtocolTransport
		}
		reply, err := decodeProtocolTransportFrame(raw)
		if err != nil || reply.Event != "RESPONSE" || reply.ID != counter || reply.Genesis != genesis || reply.Peer != "" {
			return errProtocolTransport
		}
		if emit(reply) != nil {
			return errProtocolTransport
		}
	}
}
