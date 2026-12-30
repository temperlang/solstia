package solstia;

class SolstiaConnected {
    /** Microseconds since the epoch, from the host's wall clock. */
    static double hostEpochMicros() {
        java.time.Instant now = java.time.Instant.now();
        return now.getEpochSecond() * 1e6 + now.getNano() / 1000;
    }
}
