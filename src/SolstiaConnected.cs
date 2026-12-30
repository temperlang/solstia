namespace Solstia
{
    static class SolstiaConnected
    {
        /// <summary>Microseconds since the epoch, from the host's wall clock.</summary>
        internal static double HostEpochMicros()
        {
            // Ticks are 100 ns, from 0001-01-01; the epoch is 621,355,968,000,000,000 of them.
            return (System.DateTime.UtcNow.Ticks - 621355968000000000L) / 10;
        }
    }
}
