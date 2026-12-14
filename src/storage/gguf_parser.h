#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace ai_lab::storage {

/**
 * @brief Informazioni essenziali estratte da un file GGUF.
 */
struct GgufHeaderInfo {
    bool valid = false;
    uint32_t version = 0;
    uint64_t tensor_count = 0;
    uint64_t metadata_kv_count = 0;
    uint64_t file_size_bytes = 0;
    std::string error_message;
};

/**
 * @brief Parser per validare e leggere i metadati principali di file GGUF.
 */
class GgufParser {
public:
    static constexpr uint32_t kGgufMagic = 0x46554747u; // "GGUF" in little-endian

    GgufParser() = default;
    ~GgufParser() = default;

    /**
     * @brief Legge e valida l'header di un file GGUF su disco.
     */
    GgufHeaderInfo ParseFileHeader(const std::string& file_path) const;

    /**
     * @brief Valida l'header GGUF da un buffer in memoria.
     */
    GgufHeaderInfo ParseBufferHeader(const std::vector<uint8_t>& buffer) const;
};

} // namespace ai_lab::storage