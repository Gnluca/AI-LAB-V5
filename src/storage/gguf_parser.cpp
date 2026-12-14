#include "gguf_parser.h"

#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>

namespace ai_lab::storage {

namespace {
void LogInfo(const std::string& msg) {
    std::cout << "[INFO][GgufParser] " << msg << std::endl;
}

void LogError(const std::string& msg) {
    std::cerr << "[ERROR][GgufParser] " << msg << std::endl;
}

template <typename T>
bool ReadLittleEndian(const std::vector<uint8_t>& buf, size_t& offset, T& out) {
    if (offset + sizeof(T) > buf.size()) {
        return false;
    }
    std::memcpy(&out, buf.data() + offset, sizeof(T));
    offset += sizeof(T);
    return true;
}
} // namespace

GgufHeaderInfo GgufParser::ParseBufferHeader(const std::vector<uint8_t>& buffer) const {
    GgufHeaderInfo info;
    info.file_size_bytes = static_cast<uint64_t>(buffer.size());

    size_t offset = 0;
    uint32_t magic = 0;
    if (!ReadLittleEndian(buffer, offset, magic)) {
        info.error_message = "Buffer troppo corto per contenere il magic GGUF.";
        LogError(info.error_message);
        return info;
    }

    if (magic != kGgufMagic) {
        info.error_message = "Magic GGUF non valido.";
        LogError(info.error_message);
        return info;
    }

    if (!ReadLittleEndian(buffer, offset, info.version) ||
        !ReadLittleEndian(buffer, offset, info.tensor_count) ||
        !ReadLittleEndian(buffer, offset, info.metadata_kv_count)) {
        info.error_message = "Header GGUF troncato.";
        LogError(info.error_message);
        return info;
    }

    info.valid = true;
    LogInfo("Header GGUF valido (versione=" + std::to_string(info.version) +
            ", tensori=" + std::to_string(info.tensor_count) + ")");
    return info;
}

GgufHeaderInfo GgufParser::ParseFileHeader(const std::string& file_path) const {
    GgufHeaderInfo info;
    namespace fs = std::filesystem;

    try {
        const fs::path path(file_path);
        if (!fs::exists(path) || !fs::is_regular_file(path)) {
            info.error_message = "File GGUF inesistente o non regolare: " + file_path;
            LogError(info.error_message);
            return info;
        }

        info.file_size_bytes = static_cast<uint64_t>(fs::file_size(path));
        std::ifstream stream(path, std::ios::binary);
        if (!stream.is_open()) {
            info.error_message = "Impossibile aprire il file GGUF: " + file_path;
            LogError(info.error_message);
            return info;
        }

        constexpr size_t kHeaderBytes = 24; // 4 magic + 4 version + 8 tensor_count + 8 kv_count
        std::vector<uint8_t> header_buf(kHeaderBytes, 0);
        stream.read(reinterpret_cast<char*>(header_buf.data()), static_cast<std::streamsize>(kHeaderBytes));
        if (stream.gcount() < static_cast<std::streamsize>(kHeaderBytes)) {
            info.error_message = "File troppo corto per un header GGUF completo.";
            LogError(info.error_message);
            return info;
        }

        GgufHeaderInfo parsed = ParseBufferHeader(header_buf);
        parsed.file_size_bytes = info.file_size_bytes;
        return parsed;
    } catch (const std::exception& ex) {
        info.error_message = std::string("Eccezione durante il parsing GGUF: ") + ex.what();
        LogError(info.error_message);
        return info;
    }
}

} // namespace ai_lab::storage