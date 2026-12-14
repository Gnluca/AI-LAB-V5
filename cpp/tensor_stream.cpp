// cpp/tensor_stream.cpp
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

namespace ai_lab::cpp {

class TensorStream {
public:
    explicit TensorStream(size_t chunk_bytes = 1024 * 1024)
        : chunk_bytes_(chunk_bytes == 0 ? 4096 : chunk_bytes) {}

    bool Open(const std::string& file_path) {
        namespace fs = std::filesystem;
        const fs::path p(file_path);
        if (!fs::exists(p) || !fs::is_regular_file(p)) {
            std::cerr << "[ERROR][CppTensorStream] File non valido: " << file_path << "\n";
            return false;
        }
        stream_.open(p, std::ios::binary | std::ios::ate);
        if (!stream_.is_open()) {
            std::cerr << "[ERROR][CppTensorStream] Apertura fallita: " << file_path << "\n";
            return false;
        }
        remaining_ = static_cast<uint64_t>(stream_.tellg());
        stream_.seekg(0, std::ios::beg);
        return true;
    }

    size_t NextChunk(std::vector<uint8_t>& out) {
        if (!stream_.is_open() || remaining_ == 0) {
            out.clear();
            return 0;
        }
        const size_t n = static_cast<size_t>(std::min<uint64_t>(remaining_, chunk_bytes_));
        out.resize(n);
        stream_.read(reinterpret_cast<char*>(out.data()), static_cast<std::streamsize>(n));
        const auto got = static_cast<size_t>(stream_.gcount());
        out.resize(got);
        remaining_ = got > remaining_ ? 0 : remaining_ - got;
        return got;
    }

private:
    size_t chunk_bytes_;
    uint64_t remaining_ = 0;
    std::ifstream stream_;
};

} // namespace ai_lab::cpp