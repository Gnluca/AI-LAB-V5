cmake_minimum_required(VERSION 3.20)

project(AI_LAB_Studio)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_executable(
    AI_LAB_Loader

    src/cli/main.cpp

    src/llm/model_registry.cpp

    src/storage/directstorage_loader.cpp
)
