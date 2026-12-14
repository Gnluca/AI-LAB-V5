// cpp/upload_queue.cpp
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <mutex>
#include <queue>
#include <string>
#include <vector>

namespace ai_lab::cpp {

struct GpuUploadJob {
    std::string name;
    std::vector<uint8_t> payload;
};

class UploadQueue {
public:
    bool Push(GpuUploadJob job) {
        if (job.payload.empty()) {
            std::cerr << "[ERROR][CppUploadQueue] Payload vuoto per " << job.name << "\n";
            return false;
        }
        std::lock_guard<std::mutex> lock(mu_);
        q_.push(std::move(job));
        return true;
    }

    size_t Drain(size_t max_items) {
        size_t count = 0;
        while (count < max_items) {
            GpuUploadJob job;
            {
                std::lock_guard<std::mutex> lock(mu_);
                if (q_.empty()) {
                    break;
                }
                job = std::move(q_.front());
                q_.pop();
            }
            uploaded_bytes_ += static_cast<uint64_t>(job.payload.size());
            ++count;
        }
        std::cout << "[INFO][CppUploadQueue] Drenati " << count << " job GPU\n";
        return count;
    }

    uint64_t TotalUploadedBytes() const noexcept { return uploaded_bytes_; }

private:
    mutable std::mutex mu_;
    std::queue<GpuUploadJob> q_;
    uint64_t uploaded_bytes_ = 0;
};

} // namespace ai_lab::cpp