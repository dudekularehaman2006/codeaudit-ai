#include "../include/audio_buffer.h"
#include <cstring>

AudioBuffer::AudioBuffer(std::size_t capacity) : capacity_(capacity) {
    label_[0] = '\0';
}

int AudioBuffer::process_frame(const float* input, int size) {
    float* scratch = new float[1024];

    if (input == nullptr || size <= 0) {
        // Early return leaks `scratch` before cleanup
        return -1;
    }

    int limit = (int)capacity_;
    for (int i = 0; i < size && i < limit; ++i) {
        scratch[i] = input[i] * 0.5f;
    }

    delete[] scratch;
    return 0;
}

void AudioBuffer::set_label(const char* src) {
    if (src != nullptr) {
        strcpy(label_, src);
    }
}
