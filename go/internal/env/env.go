// Package env has the rules that the settings of all the programs share (docs/consumer.md,
// docs/mcp.md). They come from the environment.
package env

import (
	"fmt"
	"os"
	"regexp"
	"strconv"
	"strings"
)

var (
	// printable is what a password may have (ADR 3).
	printable = regexp.MustCompile(`^[ -~]+$`)
	// portDigits is how a port is written. ParseUint alone takes any number of zeros before it.
	portDigits = regexp.MustCompile(`^[0-9]{1,5}$`)
)

// Password reads a password of PostgreSQL.
//
// Args:
//
//	getenv: Gives the value of a variable, or an empty text if it is missing.
//	name: The variable.
//
// Returns:
//
//	The password.
//
// Raises:
//
//	An error that names the variable, if it is missing or not in printable ASCII. It never
//	    shows the value.
func Password(getenv func(string) string, name string) (string, error) {
	password := getenv(name)
	if password == "" {
		return "", fmt.Errorf("%s is missing or empty", name)
	}
	if !printable.MatchString(password) {
		return "", fmt.Errorf("%s has a character that is not printable ASCII", name)
	}
	return password, nil
}

// Port reads the port of one variable.
//
// Args:
//
//	getenv: As in Password.
//	name: The variable.
//	otherwise: The port if the variable is missing or empty.
//
// Returns:
//
//	A port from 1 to 65535, or the one of otherwise.
//
// Raises:
//
//	An error that names the variable, if its value is not such a port, written in 1 to 5
//	    digits.
func Port(getenv func(string) string, name string, otherwise uint16) (uint16, error) {
	text := getenv(name)
	if text == "" {
		return otherwise, nil
	}
	port, err := strconv.ParseUint(text, 10, 16)
	if err != nil || port == 0 || !portDigits.MatchString(text) {
		return 0, fmt.Errorf("%s is not a port", name)
	}
	return uint16(port), nil
}

// ForgetPostgres takes out the variables of PostgreSQL itself, such as PGSERVICE and PGOPTIONS:
// pgx would read them, and only the settings of our pages may change the connection.
func ForgetPostgres() {
	for _, variable := range os.Environ() {
		if name, _, _ := strings.Cut(variable, "="); strings.HasPrefix(name, "PG") {
			_ = os.Unsetenv(name)
		}
	}
}
