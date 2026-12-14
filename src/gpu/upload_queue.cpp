#include "upload_queue.h"

#include <iostream>
#include <utility>

namespace ai_lab::gpu {

namespace {
void LogInfo(const std::string& msg) {
    std::cout << "[INFO][UploadQueue] " << msg << std::endl;
}

void LogError(const std::string& msg) {
    std::cerr << "[ERROR][UploadQueue] " << msg << std::endl;
}
} // namespace

UploadQueue::UploadQueue(size_t max_queue_size)
    : max_queue_size_(max_queue_size == 0 ? 1 : max_queue_size) {
    LogInfo("Inizializzata UploadQueue con capacita' massima: " + std::to_string(max_queue_size_));
}

bool UploadQueue::Enqueue(UploadRequest request) {
    if (request.data.empty()) {
        LogError("Tentativo di accodare un buffer vuoto per il tensore: " + request.tensor_name);
        std::lock_guard<std::mutex> lock(mutex_);
        ++stats_.failed_items;
        return false;
    }

    std::lock_guard<std::mutex> lock(mutex_);
    if (queue_.size() >= max_queue_size_) {
        LogError("UploadQueue piena (" + std::to_string(queue_.size()) + "/" + std::to_string(max_queue_size_) + ")");
        ++stats_.failed_items;
        return false;
    }

    queue_.push(std::move(request));
    stats_.pending_items = queue_.size();
    return true;
}

bool UploadQueue::Dequeue(UploadRequest& out_request) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (queue_.empty()) {
        stats_.pending_items = 0;
        return false;
    }

    out_request = std::move(queue_.front());
    queue_.pop();
    stats_.pending_items = queue_.size();
    return true;
}

size_t UploadQueue::ProcessBatch(size_t max_batch) {
    size_t processed = 0;
    for (size_t i = 0; i < max_batch; ++i) {
        UploadRequest req;
        if (!Dequeue(req)) {
            break;
        }

        try {
            // Punto di estensione per submit reale verso DirectStorage / Command Queue GPU
            const uint64_t bytes = static_cast<uint64_t>(req.data.size());
            std::lock_guard<std::mutex> lock(mutex_);
            ++stats_.completed_items;
            stats_.total_bytes_uploaded += bytes;
            ++processed;
        } catch (const std::exception& ex) {
            LogError("Errore durante l'upload del tensore '" + req.tensor_name + "': " + ex.what());
            std::lock_guard<std::mutex> lock(mutex_);
            ++stats_.failed_items;
        }
    }
    return processed;
}

void UploadQueue::Clear() {
    std::lock_guard<std::mutex> lock(mutex_);
    while (!queue_.empty()) {
        queue_.pop();
    }
    stats_.pending_items = 0;
    LogInfo("Coda GPU svuotata.");
}

UploadQueueStats UploadQueue::GetStats() const {
    std::lock_guard<std::mutex> lock(mutex_);
    UploadQueueStats snapshot = stats_;
    snapshot.pending_items = queue_.size();
    return snapshot;
}

} // namespace ai_lab::gpu