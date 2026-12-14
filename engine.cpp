// cpp/engine.cpp
#include <iostream>
#include <string>

namespace ai_lab::cpp {

class Engine {
public:
    bool Initialize(const std::string& config_path) {
        if (config_path.empty()) {
            std::cerr << "[ERROR][CppEngine] config_path vuoto\n";
            return false;
        }
        initialized_ = true;
        std::cout << "[INFO][CppEngine] Inizializzato con config: " << config_path << "\n";
        return true;
    }

    bool IsInitialized() const noexcept { return initialized_; }

private:
    bool initialized_ = false;
};

} // namespace ai_lab::cpp