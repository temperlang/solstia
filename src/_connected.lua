local _connected = {}

do
  ---Microseconds since the epoch, from the host's wall clock, to the
  ---second: `os.time()` counts from the epoch on POSIX and Windows.
  ---@return number
  function _connected.hostEpochMicros()
    return os.time() * 1e6
  end
end
