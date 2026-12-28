// The tests of the client, with a server in the same process.

package main

import (
	"context"
	"encoding/json"
	"slices"
	"strings"
	"testing"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// talk lets the client ask a server that has one tool, `echo`.
//
// Args:
//
//	version: The version of the protocol.
//	calls: The calls, as JSON.
//
// Returns:
//
//	The methods that the server got, in their order.
//	The arguments that `echo` got.
//
// Raises:
//
//	The error of the client.
func talk(t *testing.T, version, calls string) (methods, arguments []string, err error) {
	t.Helper()
	server := mcp.NewServer(&mcp.Implementation{Name: "server", Version: "1"}, nil)
	server.AddTool(&mcp.Tool{Name: "echo", InputSchema: json.RawMessage(`{"type":"object"}`)},
		func(_ context.Context, request *mcp.CallToolRequest) (*mcp.CallToolResult, error) {
			arguments = append(arguments, string(request.Params.Arguments))
			return &mcp.CallToolResult{}, nil
		})
	server.AddReceivingMiddleware(func(next mcp.MethodHandler) mcp.MethodHandler {
		return func(ctx context.Context, method string, request mcp.Request) (mcp.Result, error) {
			methods = append(methods, method)
			return next(ctx, method, request)
		}
	})
	near, far := mcp.NewInMemoryTransports()
	ctx, cancel := context.WithCancel(t.Context())
	ended := make(chan struct{})
	go func() {
		defer close(ended)
		_ = server.Run(ctx, far)
	}()
	err = ask(ctx, version, near, strings.NewReader(calls))
	cancel()
	<-ended
	return methods, arguments, err
}

// TestEachVersionAsksInItsWay looks at the methods of each version, and at the arguments, which
// have to be the bytes that came. A tool that does not exist does not stop the client.
func TestEachVersionAsksInItsWay(t *testing.T) {
	t.Parallel()
	for version, wanted := range map[string][]string{
		"2026-07-28": {"server/discover", "tools/list", "tools/call", "tools/call"},
		"2025-11-25": {"initialize", "notifications/initialized", "tools/list", "tools/call",
			"tools/call", "ping"},
	} {
		methods, arguments, err := talk(t, version,
			`[{"name":"nothing","arguments":{}},{"name":"echo","arguments":{"b":2.0,"a":null}}]`)
		if err != nil || !slices.Equal(methods, wanted) {
			t.Errorf("%s: %v, %v", version, methods, err)
		}
		if !slices.Equal(arguments, []string{`{"b":2.0,"a":null}`}) {
			t.Errorf("%s: %v", version, arguments)
		}
	}
}

// TestWhatEndsIt gives it calls that are not JSON, and a server that is not there any more.
func TestWhatEndsIt(t *testing.T) {
	t.Parallel()
	if _, _, err := talk(t, "2026-07-28", "calls"); err == nil {
		t.Error("it took calls that are not JSON")
	}
	near, far := mcp.NewInMemoryTransports()
	connection, err := far.Connect(t.Context())
	if err != nil {
		t.Fatal(err)
	}
	if err := connection.Close(); err != nil {
		t.Fatal(err)
	}
	if err := ask(t.Context(), "2025-11-25", near, strings.NewReader("[]")); err == nil {
		t.Error("it talked to nobody")
	}
}
