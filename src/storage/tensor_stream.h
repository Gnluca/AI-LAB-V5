#pragma once

#include <cstddef>
#include <cstdint>
#include <fstream>
#include <string>
#include <vector>

namespace ai_lab::storage {

/**
 * @brief Stream sequenziale/a chunk per la lettura di dati tensoriali da file su disco.
 */
class TensorStream {
public:
    explicit TensorStream(size_t chunk_size = 4 * 1024 * 1024);
    ~TensorStream();

    TensorStream(const TensorStream&) = delete;
    TensorStream& operator=(const TensorStream&) = delete;

    bool Open(const std::string& file_path, uint64_t start_offset = 0, uint64_t byte_length = 0);
    void Close();

    bool IsOpen() const noexcept { return stream_.is_open(); }
    bool HasMore() const noexcept { return remaining_bytes_ > 0; }

    /**
     * @brief Legge il prossimo chunk di dati tensoriali.
     * @return numero di byte letti (0 se terminato o in errore).
     */
    size_t ReadNextChunk(std::vector<uint8_t>& out_chunk);

private:
    size_t chunk_size_;
    uint64_t remaining_bytes_ = 0;
    std::ifstream stream_;
    std::string current_path_;
};

} // namespace ai_lab::storage