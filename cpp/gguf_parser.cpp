// cpp/gguf_parser.cpp
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>

namespace ai_lab::cpp {

struct GgufSummary {
    bool ok = false;
    uint32_t version = 0;
    uint64_t tensors = 0;
};

class GgufParser {
public:
    static constexpr uint32_t kMagic = 0x46554747u; // "GGUF"

    GgufSummary ParseHeader(const std::string& path_str) const {
        GgufSummary summary{};
        namespace fs = std::filesystem;
        const fs::path p(path_str);
        if (!fs::exists(p) || !fs::is_regular_file(p)) {
            std::cerr << "[ERROR][CppGgufParser] File non trovato: " << path_str << "\n";
            return summary;
        }
        std::ifstream file(p, std::ios::binary);
        if (!file.is_open()) {
            std::cerr << "[ERROR][CppGgufParser] Impossibile aprire: " << path_str << "\n";
            return summary;
        }
        uint32_t magic = 0;
        file.read(reinterpret_cast<char*>(&magic), sizeof(magic));
        if (magic != kMagic) {
            std::cerr << "[ERROR][CppGgufParser] Magic GGUF non valido in: " << path_str << "\n";
            return summary;
        }
        file.read(reinterpret_cast<char*>(&summary.version), sizeof(summary.version));
        file.read(reinterpret_cast<char*>(&summary.tensors), sizeof(summary.tensors));
        summary.ok = file.good();
        return summary;
    }
};

} // namespace ai_lab::cpp