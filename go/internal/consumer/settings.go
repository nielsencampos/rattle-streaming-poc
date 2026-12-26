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
	// topicName is what Kafka accepts as the name of a topic.
	topicName = regexp.MustCompile(`^[a-zA-Z0-9._-]{1,249}$`)
)

// readSettings gives the settings, or an error that names the variable and never shows its value.
func readSettings(getenv func(string) string) (settings, error) {
	var s settings
	s.password = getenv("POSTGRES_CONSUMER_PASSWORD")
	if s.password == "" {
		return s, fmt.Errorf("POSTGRES_CONSUMER_PASSWORD is missing")
	}
	if !printable.MatchString(s.password) {
		return s, fmt.Errorf("POSTGRES_CONSUMER_PASSWORD has something outside printable ASCII")
	}
	s.topic = getenv("TREMOR_TOPIC")
	if s.topic == "" {
		s.topic = "earthquakes"
	}
	if !topicName.MatchString(s.topic) {
		return s, fmt.Errorf("TREMOR_TOPIC is not a name that Kafka accepts")
	}
	var err error
	if s.kafkaPort, err = readPort(getenv, "TREMOR_KAFKA_PORT", 9092); err != nil {
		return s, err
	}
	s.postgresPort, err = readPort(getenv, "TREMOR_POSTGRES_PORT", 5432)
	return s, err
}

// readPort gives a port, or the default one if the variable is missing or empty.
func readPort(getenv func(string) string, name string, otherwise uint16) (uint16, error) {
	text := getenv(name)
	if text == "" {
		return otherwise, nil
	}
	port, err := strconv.ParseUint(text, 10, 16)
	if err != nil || port == 0 {
		return 0, fmt.Errorf("%s is not a port", name)
	}
	return uint16(port), nil
}
