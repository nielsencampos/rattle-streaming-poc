// Package servers has what the tests need around the consumer: a real PostgreSQL and a real Kafka
// for each test, that can be stopped and killed, and a relay that breaks connections. No program
// uses it.
package servers

import (
	"bytes"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"testing"
	"time"
)

const (
	// ConsumerPassword is the one of tremor_consumer in the tests.
	ConsumerPassword = "example-consumer-password"
	// Patience is for what should come much sooner: a test that waits so long has failed.
	Patience = 90 * time.Second
	// asleep is the pause between two looks at something that has no event to wait for.
	asleep = 5 * time.Millisecond
)

// container is one service of docker-compose.yml, with a name, a port and a volume of its own.
type container struct {
	project string
	service string
	inside  int
}

// Root finds a path of the project, whatever the folder of the test is.
//
// Args:
//
//	path: The path from the root of the project.
//
// Returns:
//
//	The same path, from the place of this file.
func Root(path string) string {
	_, file, _, _ := runtime.Caller(0)
	return filepath.Join(filepath.Dir(file), "../../..", path)
}

// environment has what docker-compose.yml and the migrations ask for.
//
// Args:
//
//	postgresPort: The port of PostgreSQL on this computer, for the migrations.
//
// Returns:
//
//	The variables of this program, with the ones of the project after them.
func environment(postgresPort uint16) []string {
	return append(os.Environ(), "TREMOR_KAFKA_PORT=9092",
		fmt.Sprintf("TREMOR_POSTGRES_PORT=%d", postgresPort),
		"POSTGRES_ADMIN_PASSWORD=example-admin-password",
		"POSTGRES_OWNER_PASSWORD=example-owner-password",
		"POSTGRES_CONSUMER_PASSWORD="+ConsumerPassword,
		"POSTGRES_MCP_PASSWORD=example-mcp-password")
}

// start starts a service, and takes it away with its data when the test ends. If the test failed,
// it says before that how the container is, and shows the end of its log.
//
// Args:
//
//	service: Its name in docker-compose.yml.
//	inside: The port of the server inside the container.
//
// Returns:
//
//	The container, when it answers.
func start(t *testing.T, service string, inside int) *container {
	t.Helper()
	name := strings.ToLower(strings.ReplaceAll(t.Name(), "/", "-"))
	c := &container{service: service, inside: inside,
		project: fmt.Sprintf("tremor-go-%d-%s-%s", os.Getpid(), name, service)}
	t.Cleanup(func() {
		if t.Failed() {
			t.Log(c.compose(t, "ps", "--all") + c.compose(t, "logs", "--tail=60"))
		}
		c.compose(t, "down", "--volumes", "--timeout", "1")
	})
	c.compose(t, "up", "--detach", "--wait", service)
	return c
}

// compose runs a command of Docker Compose for this container, and stops the test if it fails.
//
// Args:
//
//	arguments: The command and its options.
//
// Returns:
//
//	What it printed.
func (c *container) compose(t *testing.T, arguments ...string) string {
	t.Helper()
	all := []string{"compose", "-p", c.project, "-f", Root("docker/docker-compose.yml"),
		"-f", Root("go/internal/servers/bridge.yml")}
	return Run(t, "", environment(0), "docker", append(all, arguments...)...)
}

// published asks for the port of this computer, which changes when the container starts again.
//
// Returns:
//
//	The port.
func (c *container) published(t *testing.T) uint16 {
	t.Helper()
	answer := c.compose(t, "port", c.service, strconv.Itoa(c.inside))
	_, text, _ := strings.Cut(strings.TrimSpace(answer), ":")
	port, err := strconv.ParseUint(text, 10, 16)
	Must(t, err)
	return uint16(port)
}

// Stop asks the server to end, and waits until it does.
func (c *container) Stop(t *testing.T) {
	t.Helper()
	c.compose(t, "stop", "--timeout", "30", c.service)
}

// Kill ends the server with no warning.
func (c *container) Kill(t *testing.T) {
	t.Helper()
	c.compose(t, "kill", c.service)
}

// Again starts the server with the same data, and waits until it answers. Docker may list it as
// running for a moment after its end, and Compose would then not start it: so it waits for that
// first.
//
// Returns:
//
//	Its new port.
func (c *container) Again(t *testing.T) uint16 {
	t.Helper()
	Eventually(t, "the end of the container", func() bool {
		return c.compose(t, "ps", "--quiet", "--status", "running", c.service) == ""
	})
	c.compose(t, "up", "--detach", "--wait", c.service)
	return c.published(t)
}

// Log asks for all that the server wrote.
//
// Returns:
//
//	The lines, as Docker Compose prints them.
func (c *container) Log(t *testing.T) string {
	t.Helper()
	return c.compose(t, "logs", c.service)
}

// Run runs a command, and stops the test if it fails.
//
// Args:
//
//	dir: The folder to run it in, or an empty text for the one of the test.
//	env: All of its variables.
//	name: The program.
//	arguments: The ones of the program.
//
// Returns:
//
//	What it printed on the standard output.
func Run(t *testing.T, dir string, env []string, name string, arguments ...string) string {
	t.Helper()
	command := exec.Command(name, arguments...)
	command.Dir, command.Env = dir, env
	var problems bytes.Buffer
	command.Stderr = &problems
	output, err := command.Output()
	if err != nil {
		t.Fatalf("%s %v: %v\n%s", name, arguments, err, problems.String())
	}
	return string(output)
}

// Must stops the test if there is an error.
//
// Args:
//
//	err: The error, or nil.
func Must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

// Eventually waits for something to be true, and stops the test if it takes too long.
//
// Args:
//
//	what: The words for it, if it never comes.
//	true: Looks at it once more, each time.
func Eventually(t *testing.T, what string, true func() bool) {
	t.Helper()
	for start := time.Now(); !true(); time.Sleep(asleep) {
		if time.Since(start) > Patience {
			t.Fatalf("it never came: %s", what)
		}
	}
}
