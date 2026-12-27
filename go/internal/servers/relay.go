// What stands between the consumer and a server, and breaks what passes.

package servers

import (
	"fmt"
	"io"
	"net"
	"sync/atomic"
	"testing"
)

// Verdict is what a relay does with what the client has just sent.
type Verdict int

const (
	// Pass sends it on.
	Pass Verdict = iota
	// Drop closes both sides, and the server never gets it.
	Drop
	// Deafen sends it on, but the client is closed first and never hears the answer. The side of
	// the server stays open until the end of the test.
	Deafen
	// Hold sends it on, and keeps every answer of this connection until Release.
	Hold
)

// Relay passes connections on to a server, whose port may change.
type Relay struct {
	Port    uint16
	target  atomic.Uint32
	judge   func(sent []byte) Verdict
	release chan struct{}
}

// NewRelay starts a relay, which works until the test ends.
//
// Args:
//
//	target: The port of the server.
//	judge: What to do with each piece that a client sends, or nil to let all of them pass.
//
// Returns:
//
//	The relay, with a port of its own.
func NewRelay(t *testing.T, target uint16, judge func(sent []byte) Verdict) *Relay {
	t.Helper()
	r := &Relay{judge: judge, release: make(chan struct{})}
	r.Target(target)
	r.Port = Serve(t, func(client net.Conn) { r.pass(t, client) })
	return r
}

// Target changes the server, for the next connections.
//
// Args:
//
//	port: The new port of the server.
func (r *Relay) Target(port uint16) { r.target.Store(uint32(port)) }

// Release lets every answer that was held go, and holds no other.
func (r *Relay) Release() { close(r.release) }

// Serve starts a server, which takes connections until the test ends.
//
// Args:
//
//	handle: What to do with each connection, in a goroutine of its own.
//
// Returns:
//
//	The port of the server.
func Serve(t *testing.T, handle func(net.Conn)) uint16 {
	t.Helper()
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	Must(t, err)
	t.Cleanup(func() { listener.Close() })
	go func() {
		for {
			client, err := listener.Accept()
			if err != nil {
				return
			}
			go handle(client)
		}
	}()
	return uint16(listener.Addr().(*net.TCPAddr).Port)
}

// pass copies one connection, both ways, until it breaks or ends.
//
// Args:
//
//	client: The connection of the client. The one to the server is made here.
func (r *Relay) pass(t *testing.T, client net.Conn) {
	defer client.Close()
	server, err := net.Dial("tcp4", fmt.Sprintf("127.0.0.1:%d", r.target.Load()))
	if err != nil {
		return
	}
	t.Cleanup(func() { server.Close() })
	var held atomic.Bool
	go r.answers(client, server, &held)
	buffer := make([]byte, 1<<16)
	for {
		size, err := client.Read(buffer)
		if err != nil {
			server.Close()
			return
		}
		verdict := Pass
		if r.judge != nil {
			verdict = r.judge(buffer[:size])
		}
		switch verdict {
		case Drop:
			server.Close()
			return
		case Deafen:
			client.Close()
			_, _ = server.Write(buffer[:size])
			return
		case Hold:
			held.Store(true)
		}
		if _, err := server.Write(buffer[:size]); err != nil {
			return
		}
	}
}

// answers copies what the server says, and waits while it is held.
//
// Args:
//
//	client: Where to write.
//	server: Where to read.
//	held: True from the moment that the answers have to wait for Release.
func (r *Relay) answers(client, server net.Conn, held *atomic.Bool) {
	defer client.Close()
	buffer := make([]byte, 1<<16)
	for {
		size, err := server.Read(buffer)
		if err == nil && held.Load() {
			<-r.release
		}
		if size > 0 {
			if _, err := client.Write(buffer[:size]); err != nil {
				_, _ = io.Copy(io.Discard, server)
				return
			}
		}
		if err != nil {
			return
		}
	}
}
