#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <mutex>
#include <queue>
#include <string>
#include <vector>

namespace ai_lab::storage {

namespace {
void LogInfo(const std::string& msg) {
    std::cout << "[INFO][IoQueue] " << msg << std::endl;
}

void LogError(const std::string& msg) {
    std::cerr << "[ERROR][IoQueue] " << msg << std::endl;
}
} // namespace

/**
 * @brief Operazione di lettura a blocchi da file su disco.
 */
struct IoReadJob {
    std::string file_path;
    uint64_t offset = 0;
    size_t length = 0;
};

/**
 * @brief Coda I/O sincrona/thread-safe per letture da storage locale.
 */
class IoQueue {
public:
    void Enqueue(const IoReadJob& job) {
        std::lock_guard<std::mutex> lock(mutex_);
        jobs_.push(job);
    }

    bool ExecuteNext(std::vector<uint8_t>& out_buffer) {
        IoReadJob job;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            if (jobs_.empty()) {
                return false;
            }
            job = jobs_.front();
            jobs_.pop();
        }

        try {
            namespace fs = std::filesystem;
            const fs::path p(job.file_path);
            if (!fs::exists(p) || !fs::is_regular_file(p)) {
                LogError("File non trovato per IoQueue: " + job.file_path);
                return false;
            }

            std::ifstream file(p, std::ios::binary);
            if (!file.is_open()) {
                LogError("Impossibile aprire il file per IoQueue: " + job.file_path);
                return false;
            }

            file.seekg(static_cast<std::streamoff>(job.offset), std::ios::beg);
            if (!file.good()) {
                LogError("Seek non riuscito all'offset " + std::to_string(job.offset));
                return false;
            }

            out_buffer.resize(job.length);
            file.read(reinterpret_cast<char*>(out_buffer.data()), static_cast<std::streamsize>(job.length));
            const auto bytes_read = static_cast<size_t>(file.gcount());
            out_buffer.resize(bytes_read);

            LogInfo("Letti " + std::to_string(bytes_read) + " byte da " + job.file_path);
            return bytes_read > 0;
        } catch (const std::exception& ex) {
            LogError("Errore durante ExecuteNext: " + std::string(ex.what()));
            return false;
        }
    }

private:
    std::mutex mutex_;
    std::queue<IoReadJob> jobs_;
};

} // namespace ai_lab::storage