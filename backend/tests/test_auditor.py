from pathlib import Path  # Resolves built-in sample_repos path
from app.auditor.engine import (
    audit_in_memory_files,  # Audits explicit list of (path, source) tuples
    audit_parsed_file,  # Runs language rules on one ParsedFile
    audit_repository,  # Walks a folder and audits all non-binary files
    parse_single_source,  # Parses a single file string into ParsedFile
)


def test_root_mind_exemplar_audit():
    """Verify AST rules catch memory leak, race condition, and Python/C++ anti-patterns."""
    sample_dir = Path(__file__).resolve().parents[2] / "sample_repos" / "root_mind_exemplar"
    assert sample_dir.exists()

    parsed_files, findings = audit_repository(sample_dir)

    assert len(parsed_files) == 4  # audio_buffer.h, audio_buffer.cpp, worker_pool.cpp, pipeline_loader.py
    rule_ids = {f.rule_id for f in findings}
    categories = {f.category for f in findings}

    assert "MEM002" in rule_ids  # Early return memory leak in audio_buffer.cpp
    assert "RACE001" in rule_ids  # Unsynchronized std::thread lambda in worker_pool.cpp
    assert "CPP001" in rule_ids  # `using namespace std;` in audio_buffer.h
    assert "CPP002" in rule_ids  # Unsafe `strcpy` in audio_buffer.cpp
    assert "PY001" in rule_ids  # Mutable default `items=[]`
    assert "PY002" in rule_ids  # Bare `except:`
    assert "PY003" in rule_ids  # `== None` comparison
    assert "PY004" in rule_ids  # Unused `import os`
    assert {"Memory Leak", "Race Condition", "Anti-Pattern"}.issubset(categories)


def test_clean_cpp_unique_ptr_has_no_memory_leak():
    """Verify RAII std::make_unique does not trigger false-positive memory leak alerts."""
    clean_cpp = """
#include <memory>

int process_clean(const float* input, int size) {
    auto scratch = std::make_unique<float[]>(1024);
    if (input == nullptr || size <= 0) {
        return -1;
    }
    scratch[0] = input[0];
    return 0;
}
"""
    parsed = parse_single_source("clean.cpp", clean_cpp)
    assert parsed is not None
    assert not parsed.parse_errors
    findings = audit_parsed_file(parsed)
    assert not any(f.category == "Memory Leak" for f in findings)


def test_universal_files_audit_js_json_and_sql():
    """Verify polyglot rules flag JS/TS XSS/debug/var mistakes and broken JSON syntax."""
    files = [
        ("frontend/app.js", "var x = 1;\nconsole.log(x);\ndocument.body.innerHTML = userInput;\n"),
        ("config/bad.json", '{ "port": 8000, }\n'),
    ]
    parsed_files, findings = audit_in_memory_files(files)
    assert len(parsed_files) == 2
    rule_ids = {f.rule_id for f in findings}
    assert "JS001" in rule_ids  # innerHTML XSS sink
    assert "JS002" in rule_ids  # console.log leftover
    assert "JS003" in rule_ids  # legacy var declaration
    assert "JSON001" in rule_ids  # trailing comma JSON syntax error
