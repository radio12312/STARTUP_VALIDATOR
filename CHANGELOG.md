# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Initial release of Startup Agent System
- Multi-provider LLM routing (Ollama, Groq, Together AI, OpenRouter)
- 7-agent validation pipeline (Supervisor, Market Research, Pain Point Validator, Solution Fit Analyzer, Business Model Validator, GTM Strategist, Report Generator)
- A2A protocol implementation for agent communication
- MCP servers for web search, calculator, file operations, vector database
- Comprehensive audit pipeline (source verification, hallucination detection, confidence scoring, token tracking)
- Triple-store state management (File + SQLite + ChromaDB)
- CLI with slash command support (`startup-agent validate`, `serve`, `session`, `report`, `config`, `init`)

## [0.1.0] - 2024-01-15

### Added
- Core architecture with modular agent system
- Model router with intelligent fallback chain
- Agent factory pattern for extensibility
- Configuration system with YAML + environment variables
- Test suite with 123 tests (100% pass rate)
- Documentation and examples

### Fixed
- Dependency management for all required packages
- Cross-platform compatibility (Windows, Linux, macOS)

## [0.0.1] - 2024-01-01

### Added
- Initial project scaffolding
- Basic agent framework
- Model provider abstractions