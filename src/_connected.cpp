#include "_connected.hpp"

#include <chrono>

namespace solstia {
namespace _connected {

double hostEpochMicros() {
    using namespace std::chrono;
    return static_cast<double>(duration_cast<microseconds>(system_clock::now().time_since_epoch()).count());
}

} // namespace _connected
} // namespace solstia
