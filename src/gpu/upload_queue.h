#pragma once

#include <cstddef>
#include <cstdint>
#include <mutex>
#include <queue>
#include <string>
#include <vector>

namespace ai_lab::gpu {

/**
 * @brief Rappresenta una richiesta di trasferimento dati/tensori verso la GPU.
 */
struct UploadRequest {
    std::string tensor_name;
    std::vector<uint8_t> data;
    uint64_t destination_offset = 0;
    bool high_priority = false;
};

/**
 * @brief Statistiche operative della coda di upload GPU.
 */
struct UploadQueueStats {
    size_t pending_items = 0;
    size_t completed_items = 0;
    uint64_t total_bytes_uploaded = 0;
    uint64_t failed_items = 0;
};

/**
 * @brief Coda thread-safe per la gestione degli upload verso GPU (compatibile Windows / DirectStorage).
 */
class UploadQueue {
public:
    explicit UploadQueue(size_t max_queue_size = 256);
    ~UploadQueue() = default;

    UploadQueue(const UploadQueue&) = delete;
    UploadQueue& operator=(const UploadQueue&) = delete;

    /**
     * @brief Accoda una richiesta di upload.
     * @return true se accodata con successo, false se la coda è piena o la richiesta non è valida.
     */
    bool Enqueue(UploadRequest request);

    /**
     * @brief Estrae la prossima richiesta disponibile.
     * @return true se è stata estratta una richiesta, false se la coda è vuota.
     */
    bool Dequeue(UploadRequest& out_request);

    /**
     * @brief Processa fino a `max_batch` richieste simulate/inviate alla GPU.
     */
    size_t ProcessBatch(size_t max_batch = 16);

    /**
     * @brief Svuota la coda in attesa.
     */
    void Clear();

    /**
     * @brief Restituisce uno snapshot thread-safe delle statistiche.
     */
    UploadQueueStats GetStats() const;

private:
    size_t max_queue_size_;
    mutable std::mutex mutex_;
    std::queue<UploadRequest> queue_;
    UploadQueueStats stats_;
};

} // namespace ai_lab::gpu