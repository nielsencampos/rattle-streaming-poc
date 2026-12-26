// The way out: the standard error, with no wait.

package logline

import "golang.org/x/sys/unix"

// stderr is the descriptor of the standard error.
const stderr = 2

// WriteStderr writes a line on the standard error in one call, and says whether Linux took it
// whole. It asks for room first, without waiting, since a pipe that is full would hold the program.
//
// It does not use os.Stderr: there, a pipe that nobody reads ends the program with SIGPIPE.
func WriteStderr(line []byte) bool {
	ready := []unix.PollFd{{Fd: stderr, Events: unix.POLLOUT}}
	if _, err := unix.Poll(ready, 0); err != nil || ready[0].Revents&unix.POLLOUT == 0 {
		return false
	}
	written, err := unix.Write(stderr, line)
	return err == nil && written == len(line)
}
