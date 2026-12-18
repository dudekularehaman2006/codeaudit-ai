#include <iostream>
#include <thread>
#include <vector>
#include <queue>

class WorkerPool {
public:
    void enqueue_task(int task_id) {
        task_queue_.push(task_id);
    }

    void run_workers(int num_threads) {
        std::vector<std::thread> workers;
        for (int i = 0; i < num_threads; ++i) {
            workers.emplace_back([this]() {
                while (!task_queue_.empty()) {
                    int task = task_queue_.front();
                    task_queue_.pop();
                    processed_count_ += task > 0 ? 1 : 0;
                }
            });
        }
        for (auto& t : workers) {
            t.join();
        }
    }

private:
    std::queue<int> task_queue_;
    int processed_count_ = 0;
};
