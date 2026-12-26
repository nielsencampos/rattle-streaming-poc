// Tests of the settings, with the values that the three consumers share.

package consumer

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
)

// TestTheSharedSettings gives the settings or the error of each case of testdata/settings-v1.json.
func TestTheSharedSettings(t *testing.T) {
	t.Parallel()
	text, err := os.ReadFile(filepath.Join(servers.Root("testdata"), "settings-v1.json"))
	if err != nil {
		t.Fatal(err)
	}
	var file struct {
		Cases []struct {
			Name      string
			Variables map[string]string
			Settings  struct {
				Password     string
				Topic        string
				KafkaPort    uint16 `json:"kafka_port"`
				PostgresPort uint16 `json:"postgres_port"`
			}
			Error string
		}
	}
	if err := json.Unmarshal(text, &file); err != nil || len(file.Cases) == 0 {
		t.Fatalf("%d cases, %v", len(file.Cases), err)
	}
	for _, c := range file.Cases {
		got, err := readSettings(func(name string) string { return c.Variables[name] })
		if c.Error != "" {
			if err == nil || err.Error() != c.Error {
				t.Errorf("%s: %v, and not %s", c.Name, err, c.Error)
			}
		} else if want := (settings{c.Settings.Password, c.Settings.Topic,
			c.Settings.KafkaPort, c.Settings.PostgresPort}); err != nil || got != want {
			t.Errorf("%s: %+v, %v", c.Name, got, err)
		}
	}
}
