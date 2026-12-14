#pragma once

#include <cstdint>
#include <mutex>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>

namespace ai_lab::llm {

/**
 * @brief Metadati e stato di un modello LLM locale (es. formato GGUF / Ollama).
 */
struct ModelDescriptor {
    std::string model_id;
    std::string display_name;
    std::string file_path;
    std::string format = "gguf";
    uint64_t file_size_bytes = 0;
    uint32_t context_length = 4096;
    bool supports_tools = false;
    bool loaded = false;
};

/**
 * @brief Registro thread-safe dei modelli LLM locali disponibili per il sistema.
 */
class ModelRegistry {
public:
    ModelRegistry() = default;
    ~ModelRegistry() = default;

    /**
     * @brief Registra o aggiorna un modello nel registro.
     */
    bool RegisterModel(const ModelDescriptor& descriptor);

    /**
     * @brief Rimuove un modello tramite `model_id`.
     */
    bool UnregisterModel(const std::string& model_id);

    /**
     * @brief Recupera un modello tramite `model_id`.
     */
    std::optional<ModelDescriptor> GetModel(const std::string& model_id) const;

    /**
     * @brief Restituisce l'elenco completo dei modelli registrati.
     */
    std::vector<ModelDescriptor> ListModels() const;

    /**
     * @brief Imposta lo stato di caricamento in memoria/VRAM di un modello.
     */
    bool SetLoaded(const std::string& model_id, bool is_loaded);

private:
    mutable std::mutex mutex_;
    std::unordered_map<std::string, ModelDescriptor> models_;
};

} // namespace ai_lab::llm