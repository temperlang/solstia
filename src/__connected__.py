class _connected:
    def host_epoch_micros() -> float:
        """Microseconds since the epoch, from the host's wall clock."""
        import time

        return float(time.time_ns() // 1000)
