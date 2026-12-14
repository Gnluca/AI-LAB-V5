#include "llm/engine.h"

int wmain(int argc, wchar_t* argv[])
{
    if (argc < 2)
    {
        return -1;
    }

    Engine engine;

    if (!engine.Initialize())
        return -2;

    if (!engine.LoadModel(argv[1]))
        return -3;

    return 0;
}