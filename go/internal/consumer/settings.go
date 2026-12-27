// The settings of the consumer, from the environment (docs/consumer.md).

package consumer

import (
	"fmt"
	"regexp"
	"strconv"
)

// settings are checked before anything opens.
type settings struct {
	password     string
	topic        string
	kafkaPort    uint16
	postgresPort uint16
}

var (
	// printable is what a password may have (ADR 3).
	printable = regexp.MustCompile(`^[ -~]+$`)
	// topicName is what Kafka accepts as the name of a topic, but for "." and "..".
	topicName = regexp.MustCompile(`^[a-zA-Z0-9._-]{1,249}$`)
	// portDigits is how a port is written. ParseUint alone takes any number of zeros before it.
	portDigits = regexp.MustCompile(`^[0-9]{1,5}$`)
)

// readSettings reads the settings, and checks them in the order of docs/consumer.md.
//
// Args:
//
//	getenv: Gives the value of a variable, or an empty text if it is missing.
//
// Returns:
//
//	The settings, which only count if there is no error.
//
// Raises:
//
//	An error that names the first variable that is wrong, and never shows its value.
func readSettings(getenv func(string) string) (settings, error) {
	var s settings
	s.password = getenv("POSTGRES_CONSUMER_PASSWORD")
	if s.password == "" {
		return s, fmt.Errorf("POSTGRES_CONSUMER_PASSWORD is missing or empty")
	}
	if !printable.MatchString(s.password) {
		return s, fmt.Errorf(
			"POSTGRES_CONSUMER_PASSWORD has a character that is not printable ASCII")
	}
	s.topic = getenv("TREMOR_TOPIC")
	if s.topic == "" {
		s.topic = "earthquakes"
	}
	if !topicName.MatchString(s.topic) || s.topic == "." || s.topic == ".." {
		return s, fmt.Errorf("TREMOR_TOPIC is not a name of a topic")
	}
	var err error
	if s.kafkaPort, err = readPort(getenv, "TREMOR_KAFKA_PORT", 9092); err != nil {
		return s, err
	}
	s.postgresPort, err = readPort(getenv, "TREMOR_POSTGRES_PORT", 5432)
	return s, err
}

// readPort reads the port of one variable.
//
// Args:
//
//	getenv: As in readSettings.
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
func readPort(getenv func(string) string, name string, otherwise uint16) (uint16, error) {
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
