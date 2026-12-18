#pragma once

#include <cstddef>
#include <string>

using namespace std;

class AudioBuffer {
public:
    explicit AudioBuffer(std::size_t capacity);
    int process_frame(const float* input, int size);
    void set_label(const char* src);

private:
    std::size_t capacity_;
    char label_[32];
};
