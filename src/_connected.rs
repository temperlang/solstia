use std::time::{SystemTime, UNIX_EPOCH};

/// Microseconds since the epoch, from the host's wall clock.
pub(crate) fn host_epoch_micros() -> f64 {
    match SystemTime::now().duration_since(UNIX_EPOCH) {
        Ok(after) => after.as_micros() as f64,
        Err(before) => -(before.duration().as_micros() as f64),
    }
}
