// The settings of the consumer, from the environment (docs/consumer.md).

package consumer

import (
	"fmt"
	"regexp"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/env"
)

// settings are checked before anything opens.
type settings struct {
	password     string
	topic        string
	kafkaPort    uint16
	postgresPort uint16
}

// topicName is what Kafka accepts as the name of a topic, but for "." and "..".
var topicName = regexp.MustCompile(`^[a-zA-Z0-9._-]{1,249}$`)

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
	var err error
	if s.password, err = env.Password(getenv, "POSTGRES_CONSUMER_PASSWORD"); err != nil {
		return s, err
	}
	s.topic = getenv("TREMOR_TOPIC")
	if s.topic == "" {
		s.topic = "earthquakes"
	}
	if !topicName.MatchString(s.topic) || s.topic == "." || s.topic == ".." {
		return s, fmt.Errorf("TREMOR_TOPIC is not a name of a topic")
	}
	if s.kafkaPort, err = env.Port(getenv, "TREMOR_KAFKA_PORT", 9092); err != nil {
		return s, err
	}
	s.postgresPort, err = env.Port(getenv, "TREMOR_POSTGRES_PORT", 5432)
	return s, err
}
