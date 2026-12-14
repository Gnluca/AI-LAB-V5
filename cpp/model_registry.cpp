// cpp/model_registry.cpp
#include <iostream>
#include <mutex>
#include <string>
#include <unordered_map>

namespace ai_lab::cpp {

class ModelRegistry {
public:
    bool Register(const std::string& id, const std::string& path) {
        if (id.empty() || path.empty()) {
            std::cerr << "[ERROR][CppModelRegistry] id o path vuoto\n";
            return false;
        }
        std::lock_guard<std::mutex> lock(mu_);
        entries_[id] = path;
        std::cout << "[INFO][CppModelRegistry] Registrato " << id << "\n";
        return true;
    }

    bool Contains(const std::string& id) const {
        std::lock_guard<std::mutex> lock(mu_);
        return entries_.find(id) != entries_.end();
    }

private:
    mutable std::mutex mu_;
    std::unordered_map<std::string, std::string> entries_;
};

} // namespace ai_lab::cpp