#include <cstddef>
#include <cstdint>


extern "C" std::int64_t calculate_order_total(
    const std::int64_t* prices,
    const std::int64_t* quantities,
    std::size_t count
) {
    if (count > 0 && (prices == nullptr || quantities == nullptr)) return -1;

    std::int64_t total = 0;
    for (std::size_t i = 0; i < count; ++i) {
        if (prices[i] < 0 || quantities[i] < 0) return -1;
        if (prices[i] != 0 && quantities[i] > INT64_MAX / prices[i]) return -1;
        const std::int64_t line_total = prices[i] * quantities[i];
        if (total > INT64_MAX - line_total) return -1;
        total += line_total;
    }
    return total;
}
