#pragma once

#include <cstdint>
#include <memory>
#include <string>
#include <vector>
#include <windows.h>

class GGUFLoader
{
public:

    struct ModelBuffer
    {
        std::vector<std::uint8_t> data;
        std::uint64_t size = 0;
    };

    GGUFLoader();
    ~GGUFLoader();

    bool Initialize();

    std::unique_ptr<ModelBuffer>
    LoadGGUF(const std::wstring& path);

private:

    bool m_initialized;
};