#include "model_registry.h"

#include <iostream>

namespace ai_lab::llm {

namespace {
void LogInfo(const std::string& msg) {
    std::cout << "[INFO][ModelRegistry] " << msg << std::endl;
}

void LogError(const std::string& msg) {
    std::cerr << "[ERROR][ModelRegistry] " << msg << std::endl;
}
} // namespace

bool ModelRegistry::RegisterModel(const ModelDescriptor& descriptor) {
    if (descriptor.model_id.empty()) {
        LogError("Impossibile registrare un modello con model_id vuoto.");
        return false;
    }
    if (descriptor.file_path.empty()) {
        LogError("Impossibile registrare il modello '" + descriptor.model_id + "' con file_path vuoto.");
        return false;
    }

    std::lock_guard<std::mutex> lock(mutex_);
    models_[descriptor.model_id] = descriptor;
    LogInfo("Modello registrato: " + descriptor.model_id + " (" + descriptor.file_path + ")");
    return true;
}

bool ModelRegistry::UnregisterModel(const std::string& model_id) {
    std::lock_guard<std::mutex> lock(mutex_);
    const auto erased = models_.erase(model_id);
    if (erased == 0) {
        LogError("Modello non trovato per rimozione: " + model_id);
        return false;
    }
    LogInfo("Modello rimosso dal registro: " + model_id);
    return true;
}

std::optional<ModelDescriptor> ModelRegistry::GetModel(const std::string& model_id) const {
    std::lock_guard<std::mutex> lock(mutex_);
    const auto it = models_.find(model_id);
    if (it == models_.end()) {
        return std::nullopt;
    }
    return it->second;
}

std::vector<ModelDescriptor> ModelRegistry::ListModels() const {
    std::lock_guard<std::mutex> lock(mutex_);
    std::vector<ModelDescriptor> result;
    result.reserve(models_.size());
    for (const auto& [_, desc] : models_) {
        result.push_back(desc);
    }
    return result;
}

bool ModelRegistry::SetLoaded(const std::string& model_id, bool is_loaded) {
    std::lock_guard<std::mutex> lock(mutex_);
    const auto it = models_.find(model_id);
    if (it == models_.end()) {
        LogError("Impossibile aggiornare stato loaded: modello '" + model_id + "' non trovato.");
        return false;
    }
    it->second.loaded = is_loaded;
    LogInfo("Stato loaded per '" + model_id + "' impostato a: " + (is_loaded ? "true" : "false"));
    return true;
}

} // namespace ai_lab::llm