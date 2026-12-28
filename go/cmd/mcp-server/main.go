// Mcp-server is the MCP server in Go. An assistant starts it, and talks to it through its standard
// input and output. docs/mcp.md has its settings, its answers and what it writes.
package main

import (
	"context"
	"os"
	"os/signal"
	"syscall"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/env"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/logline"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/mcpserver"
)

// main hears the signals before anything else, and leaves with the code of the server.
func main() {
	ctx, _ := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	// If not, an assistant that leaves before it reads an answer would end the program with it.
	signal.Ignore(syscall.SIGPIPE)
	env.ForgetPostgres()
	server := mcpserver.Server{
		Getenv: os.Getenv,
		Log:    logline.NewLog(logline.NewHandler(logline.WriteStderr)),
		Input:  os.Stdin,
		Output: os.Stdout,
	}
	os.Exit(server.Run(ctx))
}
