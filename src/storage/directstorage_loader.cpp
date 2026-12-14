#include "directstorage_loader.h"

#include <fstream>
#include <iostream>

GGUFLoader::GGUFLoader()
    : m_initialized(false)
{
}

GGUFLoader::~GGUFLoader()
{
}

bool GGUFLoader::Initialize()
{
    m_initialized = true;
    return true;
}

std::unique_ptr<GGUFLoader::ModelBuffer>
GGUFLoader::LoadGGUF(const std::wstring& path)
{
    HANDLE hFile = CreateFileW(
        path.c_str(),
        GENERIC_READ,
        FILE_SHARE_READ,
        nullptr,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        nullptr);

    if (hFile == INVALID_HANDLE_VALUE)
    {
        std::wcerr << L"Errore apertura: " << path << std::endl;
        return nullptr;
    }

    LARGE_INTEGER fileSize;

    if (!GetFileSizeEx(hFile, &fileSize))
    {
        CloseHandle(hFile);
        return nullptr;
    }

    auto buffer =
        std::make_unique<ModelBuffer>();

    buffer->size =
        static_cast<uint64_t>(fileSize.QuadPart);

    buffer->data.resize(buffer->size);

    DWORD bytesRead = 0;

    BOOL result =
        ReadFile(
            hFile,
            buffer->data.data(),
            static_cast<DWORD>(buffer->size),
            &bytesRead,
            nullptr);

    CloseHandle(hFile);

    if (!result)
        return nullptr;

    return buffer;
}