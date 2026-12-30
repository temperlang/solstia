// @ts-check

/**
 * Microseconds since the epoch, from the host's wall clock, to the
 * millisecond.
 * @returns {number}
 */
export const hostEpochMicros = () => {
  return Date.now() * 1000;
};
