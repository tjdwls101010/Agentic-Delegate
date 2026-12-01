"""Writing a run's messages to its engine's stdin, for every engine whose messages go in that way (`STDIN = "pipe"`)."""

from __future__ import annotations

import threading


class StdinWriter:
    """Writes messages to the engine's stdin from a thread of its own, so a message bigger than the pipe, which the engine has not started reading, never holds up the supervisor's loop (its deadline and stop) or the run's lock. `on_written(uuid)` is called once a message is written and flushed in full. `close()` closes stdin once everything queued is written."""

    def __init__(self, stdin, on_error, on_written):
        import queue

        self.stdin = stdin
        self.on_error = on_error
        self.on_written = on_written
        self.queue = queue.Queue()
        self.lock = threading.Lock()
        self.pending = 0
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while True:
            item = self.queue.get()
            if item is None:
                break
            uuid, data = item
            try:
                self.stdin.write(data)
                self.stdin.flush()
            except (BrokenPipeError, OSError) as e:
                self.on_error(e)
                break
            finally:
                with self.lock:
                    self.pending -= 1
            self.on_written(uuid)
        try:
            self.stdin.close()
        except OSError:
            pass

    def put(self, uuid, data):
        with self.lock:
            self.pending += 1
        self.queue.put((uuid, data))

    def busy(self):
        """Whether a queued message is not yet fully written."""
        with self.lock:
            return self.pending > 0

    def close(self):
        self.queue.put(None)
