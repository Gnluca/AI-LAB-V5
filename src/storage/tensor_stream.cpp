#include "tensor_stream.h"

#include <algorithm>
#include <filesystem>
#include <iostream>

namespace ai_lab::storage {

namespace {
void LogInfo(const std::string& msg) {
    std::cout << "[INFO][TensorStream] " << msg << std::endl;
}

void LogError(const std::string& msg) {
    std::cerr << "[ERROR][TensorStream] " << msg << std::endl;
}
} // namespace

TensorStream::TensorStream(size_t chunk_size)
    : chunk_size_(chunk_size == 0 ? 1024 : chunk_size) {}

TensorStream::~TensorStream() {
    Close();
}

bool TensorStream::Open(const std::string& file_path, uint64_t start_offset, uint64_t byte_length) {
    Close();
    namespace fs = std::filesystem;

    try {
        const fs::path path(file_path);
        if (!fs::exists(path) || !fs::is_regular_file(path)) {
            LogError("File non valido per TensorStream: " + file_path);
            return false;
        }

        const uint64_t total_size = static_cast<uint64_t>(fs::file_size(path));
        if (start_offset >= total_size) {
            LogError("start_offset oltre la dimensione del file: " + file_path);
            return false;
        }

        stream_.open(path, std::ios::binary);
        if (!stream_.is_open()) {
            LogError("Impossibile aprire lo stream su: " + file_path);
            return false;
        }

        stream_.seekg(static_cast<std::streamoff>(start_offset), std::ios::beg);
        if (!stream_.good()) {
            LogError("Seek fallito su: " + file_path);
            Close();
            return false;
        }

        const uint64_t available = total_size - start_offset;
        remaining_bytes_ = (byte_length == 0) ? available : std::min(byte_length, available);
        current_path_ = file_path;

        LogInfo("Aperto TensorStream su '" + current_path_ + "' (byte disponibili: " +
                std::to_string(remaining_bytes_) + ")");
        return true;
    } catch (const std::exception& ex) {
        LogError("Eccezione in TensorStream::Open: " + std::string(ex.what()));
        Close();
        return false;
    }
}

void TensorStream::Close() {
    if (stream_.is_open()) {
        stream_.close();
    }
    remaining_bytes_ = 0;
    current_path_.clear();
}

size_t TensorStream::ReadNextChunk(std::vector<uint8_t>& out_chunk) {
    if (!stream_.is_open() || remaining_bytes_ == 0) {
        out_chunk.clear();
        return 0;
    }

    try {
        const size_t to_read = static_cast<size_t>(
            std::min<uint64_t>(remaining_bytes_, static_cast<uint64_t>(chunk_size_)));
        out_chunk.resize(to_read);

        stream_.read(reinterpret_cast<char*>(out_chunk.data()), static_cast<std::streamsize>(to_read));
        const size_t actual_read = static_cast<size_t>(stream_.gcount());
        out_chunk.resize(actual_read);

        if (actual_read > 0) {
            remaining_bytes_ -= actual_read;
        } else {
            remaining_bytes_ = 0;
        }
        return actual_read;
    } catch (const std::exception& ex) {
        LogError("Errore durante ReadNextChunk: " + std::string(ex.what()));
        out_chunk.clear();
        remaining_bytes_ = 0;
        return 0;
    }
}

} // namespace ai_lab::storage