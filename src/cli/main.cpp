#include <iostream>

int main()
{
    std::cout << "AI-LAB Loader avviato" << std::endl;
    return 0;
}

int main(int argc, char* argv[])
{
    if (argc < 2)
    {
        std::cout << "Usage: AI_LAB_Loader <model.gguf>\n";
        return 1;
    }

    std::cout << "Opening: " << argv[1] << std::endl;
}