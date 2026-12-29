// Package mcpserver is the MCP server: it answers an assistant from PostgreSQL, and never changes
// anything. docs/mcp.md has what it takes, what it answers and what it writes in its log.
package mcpserver

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"time"

	"github.com/modelcontextprotocol/go-sdk/jsonrpc"
	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/env"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/logline"
)

const (
	largestAnswer = 1 << 20 // bytes
	// lastLimit is how long the answers may take to go out after the end of the input.
	lastLimit = 5 * time.Second

	tooLarge = refusal("the answer is too large: ask for fewer with limit")
	noEvent  = "there is no event with this event_id"
)

// Server has what the program gets from outside.
type Server struct {
	Getenv func(string) string
	Log    *logline.Log
	Input  io.Reader
	Output io.WriteCloser
}

// Run answers until the input ends or the signal comes. If nobody reads the answers that are left
// when the input ends, it leaves without them.
//
// Args:
//
//	ctx: The signal: it is cancelled when one comes. The answers that are being made are lost.
//
// Returns:
//
//	The exit code: 1 if a setting is wrong, and 0 for everything else.
func (s *Server) Run(ctx context.Context) int {
	asked, server, err := s.prepare()
	if err != nil {
		s.Log.Error("stopped: %v", err)
		return 1
	}
	s.Log.Info("started: waiting for questions")
	inputEnds, endInput := context.WithCancel(context.Background())
	defer endInput()
	ended := make(chan struct{})
	go func() {
		defer close(ended)
		// Its error says only how the conversation ended, which is the end for us too.
		_ = server.Run(context.Background(),
			&mcp.IOTransport{Reader: newLines(s.Input, endInput), Writer: s.Output})
	}()
	var late <-chan time.Time
	for over := inputEnds.Done(); ; {
		select {
		case <-ctx.Done():
			// At once: the library would wait for the questions, and for who reads the answers.
			// The end of the program closes the rest, and nothing is lost: the server only reads.
			s.Log.Info("stopped: a signal asked for it")
			return 0
		case <-over:
			over, late = nil, time.After(lastLimit)
		case <-late:
			s.Log.Info("stopped: the input ended")
			return 0
		case <-ended:
			asked.close()
			s.Log.Info("stopped: the input ended")
			return 0
		}
	}
}

// prepare reads the settings and the contract.
//
// Returns:
//
//	The database, with no connection yet.
//	The server of the library, with the tools.
//
// Raises:
//
//	An error that names the first setting that is wrong.
func (s *Server) prepare() (*database, *mcp.Server, error) {
	password, err := env.Password(s.Getenv, "POSTGRES_MCP_PASSWORD")
	if err != nil {
		return nil, nil, err
	}
	port, err := env.Port(s.Getenv, "TREMOR_POSTGRES_PORT", 5432)
	if err != nil {
		return nil, nil, err
	}
	asked, err := newDatabase(port, password, s.Log)
	if err != nil {
		return nil, nil, err
	}
	instructions, tools, err := readContract()
	if err != nil {
		return nil, nil, err
	}
	// The version is the one of the contract, testdata/mcp-v1/. The tools never change.
	server := mcp.NewServer(&mcp.Implementation{Name: "tremor-go", Version: "1"},
		&mcp.ServerOptions{Instructions: instructions,
			Capabilities: &mcp.ServerCapabilities{Tools: &mcp.ToolCapabilities{}}})
	for _, one := range tools {
		server.AddTool(one.announced, handler(one, asked, s.Log))
	}
	return asked, server, nil
}

// handler makes what the library calls for a tool.
//
// Args:
//
//	one: The tool.
//	asked: Who answers.
//	log: Where the lines go.
//
// Returns:
//
//	The handler. It gives an error of the protocol if the arguments are not an object, and after
//	    a panic. The text of that one stays here.
func handler(one tool, asked *database, log *logline.Log) mcp.ToolHandler {
	return func(ctx context.Context, request *mcp.CallToolRequest) (
		result *mcp.CallToolResult, err error) {
		defer func() {
			if value := recover(); value != nil {
				log.Broke(value)
				result, err = nil, &jsonrpc.Error{
					Code: jsonrpc.CodeInternalError, Message: "the server broke"}
			}
		}()
		came, err := decode(request.Params.Arguments)
		if err != nil {
			return nil, err
		}
		return answer(ctx, one, came, asked, log)
	}
}

// decode reads the arguments. Each number stays as it was written.
//
// Args:
//
//	text: The JSON. Nothing and null are no arguments.
//
// Returns:
//
//	The arguments by name.
//
// Raises:
//
//	An error of the protocol, if it is not an object.
func decode(text []byte) (map[string]any, error) {
	if len(text) == 0 {
		return nil, nil
	}
	var came map[string]any
	decoder := json.NewDecoder(bytes.NewReader(text))
	decoder.UseNumber()
	if err := decoder.Decode(&came); err != nil {
		return nil, &jsonrpc.Error{
			Code: jsonrpc.CodeInvalidParams, Message: "arguments must be an object"}
	}
	return came, nil
}

// answer checks the arguments, asks PostgreSQL, and tells the log.
//
// Args:
//
//	ctx: It is cancelled when nobody waits for the answer any more.
//	one: The tool.
//	came: Its arguments.
//	asked: Who answers.
//	log: Where the lines go.
//
// Returns:
//
//	The answer, or an error of the tool.
//
// Raises:
//
//	The error of the context, if it was cancelled. The log says nothing.
func answer(ctx context.Context, one tool, came map[string]any, asked *database,
	log *logline.Log) (*mcp.CallToolResult, error) {
	start, name := time.Now(), one.announced.Name
	var text []byte
	asking, err := one.ask(came)
	if err == nil {
		text, err = asked.ask(ctx, asking)
	}
	if err == nil && len(text) > largestAnswer {
		err = tooLarge
	}
	if refused, ok := errors.AsType[refusal](err); ok {
		log.Warning("refused: %s, %v", name, refused)
		return result(string(refused), true), nil
	}
	if failed, ok := errors.AsType[*failure](err); ok {
		log.Error("failed: %s, %v", name, failed)
		return result(failed.sentence, true), nil
	}
	if err != nil {
		return nil, err
	}
	log.Info("answered: %s, %d ms", name, time.Since(start).Milliseconds())
	if text == nil {
		return result(noEvent, true), nil
	}
	return result(string(text), false), nil
}

// result makes the answer of a tool.
//
// Args:
//
//	text: Its only text.
//	isError: Whether it is an error.
//
// Returns:
//
//	The answer.
func result(text string, isError bool) *mcp.CallToolResult {
	return &mcp.CallToolResult{
		Content: []mcp.Content{&mcp.TextContent{Text: text}}, IsError: isError}
}
