// Mcp-client asks an MCP server a few things, as an assistant would, with the official library.
// Only scripts/capture_mcp.py runs it, to keep what the library writes. No image has it.
//
//	mcp-client VERSION COMMAND [ARGUMENT ...] < calls.json
//
// VERSION is the one of the protocol, and COMMAND starts the server. The standard input has the
// calls of tools, as a list of JSON objects with a name and arguments.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"

	"github.com/modelcontextprotocol/go-sdk/jsonrpc"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// call is a call of a tool, with the arguments as they were written.
type call struct {
	Name      string          `json:"name"`
	Arguments json.RawMessage `json:"arguments"`
}

// main leaves with 1 if something fails, and says what on the standard error.
func main() {
	if len(os.Args) < 3 {
		fmt.Fprintln(os.Stderr, "mcp-client VERSION COMMAND [ARGUMENT ...] < calls.json")
		os.Exit(2)
	}
	server := &mcp.CommandTransport{Command: exec.Command(os.Args[2], os.Args[3:]...)}
	if err := ask(context.Background(), os.Args[1], server, os.Stdin); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

// ask opens a conversation, lists the tools, makes the calls and, in the version that has it, sends
// a ping. The name of the client is an example, so nothing of who runs it goes out.
//
// Args:
//
//	ctx: It ends the conversation if it is cancelled.
//	version: The version of the protocol.
//	server: The server.
//	calls: The calls, as JSON.
//
// Raises:
//
//	An error of the calls, if they are not JSON, or of the conversation. An error that the server
//	    gives to a call is an answer like the others.
func ask(ctx context.Context, version string, server mcp.Transport, calls io.Reader) error {
	var wanted []call
	if err := json.NewDecoder(calls).Decode(&wanted); err != nil {
		return err
	}
	client := mcp.NewClient(&mcp.Implementation{Name: "example", Version: "1"}, nil)
	session, err := client.Connect(ctx, server, &mcp.ClientSessionOptions{ProtocolVersion: version})
	if err != nil {
		return err
	}
	defer session.Close()
	if _, err := session.ListTools(ctx, nil); err != nil {
		return err
	}
	for _, one := range wanted {
		params := &mcp.CallToolParams{Name: one.Name, Arguments: one.Arguments}
		_, err := session.CallTool(ctx, params)
		if _, answered := errors.AsType[*jsonrpc.Error](err); err != nil && !answered {
			return err
		}
	}
	if version < "2026-07-28" {
		return session.Ping(ctx, nil)
	}
	return nil
}
