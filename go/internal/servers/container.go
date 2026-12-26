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

// Root gives a path of the project, whatever the folder of the test is.
func Root(path string) string {
	_, file, _, _ := runtime.Caller(0)
	return filepath.Join(filepath.Dir(file), "../../..", path)
}

// environment has what docker-compose.yml and the migrations ask for.
func environment(postgresPort uint16) []string {
	return append(os.Environ(), "TREMOR_KAFKA_PORT=9092",
		fmt.Sprintf("TREMOR_POSTGRES_PORT=%d", postgresPort),
		"POSTGRES_ADMIN_PASSWORD=example-admin-password",
		"POSTGRES_OWNER_PASSWORD=example-owner-password",
		"POSTGRES_CONSUMER_PASSWORD="+ConsumerPassword,
		"POSTGRES_MCP_PASSWORD=example-mcp-password")
}

// start starts a service, and takes it away with its data when the test ends.
func start(t *testing.T, service string, inside int) *container {
	t.Helper()
	name := strings.ToLower(strings.ReplaceAll(t.Name(), "/", "-"))
	c := &container{service: service, inside: inside,
		project: fmt.Sprintf("tremor-go-%d-%s-%s", os.Getpid(), name, service)}
	t.Cleanup(func() { c.compose(t, "down", "--volumes", "--timeout", "1") })
	c.compose(t, "up", "--detach", "--wait", service)
	return c
}

// compose runs a command of Docker Compose for this container.
func (c *container) compose(t *testing.T, arguments ...string) string {
	t.Helper()
	all := []string{"compose", "-p", c.project, "-f", Root("docker/docker-compose.yml"),
		"-f", Root("go/internal/servers/bridge.yml")}
	return Run(t, "", environment(0), "docker", append(all, arguments...)...)
}

// published gives the port of this computer, which changes when the container starts again.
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

// Again starts the server with the same data, and gives its new port when it answers.
func (c *container) Again(t *testing.T) uint16 {
	t.Helper()
	c.compose(t, "up", "--detach", "--wait", c.service)
	return c.published(t)
}

// Log gives all that the server wrote.
func (c *container) Log(t *testing.T) string {
	t.Helper()
	return c.compose(t, "logs", c.service)
}

// Run runs a command, gives what it printed, and stops the test if it fails.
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
func Must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

// Eventually waits for something to be true, and stops the test if it takes too long.
func Eventually(t *testing.T, what string, true func() bool) {
	t.Helper()
	for start := time.Now(); !true(); time.Sleep(asleep) {
		if time.Since(start) > Patience {
			t.Fatalf("it never came: %s", what)
		}
	}
}
