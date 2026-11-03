# Startup Agent System - Contributing Guide

Thank you for your interest in contributing! This document provides guidelines for contributing to the project.

## Code of Conduct

By participating, you agree to abide by our [Code of Conduct](CODE_OF_CONDUCT.md).

## Getting Started

1. Fork the repository
2. Clone your fork: `git clone https://github.com/your-username/startup-agent-system.git`
3. Create a branch: `git checkout -b feature/your-feature-name`
4. Install dependencies: `pip install -e ".[dev]"`
5. Make your changes
6. Run tests: `pytest tests/ -v`
7. Submit a pull request

## Development Setup

```bash
# Clone and setup
git clone https://github.com/your-username/startup-agent-system.git
cd startup-agent-system

# Install in development mode
pip install -e ".[dev]"

# Copy environment template
cp .env.example .env
# Edit .env with your API keys

# Run tests
pytest tests/ -v
```

## Project Structure

```
startup_agent_system/
├── startup_agent.py          # Main CLI entry point
├── config/                   # Configuration management
├── models/                   # LLM provider abstractions
├── agents/                   # Agent implementations
│   ├── base.py              # Base agent class
│   ├── supervisor.py        # Pipeline orchestrator
│   └── research/            # Research agents
├── a2a/                     # Agent-to-Agent protocol
├── mcp_servers/             # Model Context Protocol servers
├── audit/                   # Audit pipeline
├── state/                   # State management
├── tools/                   # MCP client tools
└── tests/                   # Test suite
```

## Adding New Agents

1. Create agent in `agents/research/` or `agents/`
2. Inherit from `BaseAgent`
3. Implement `execute()` and `validate_output()`
4. Register in `agents/__init__.py`
5. Add to supervisor's `DEPTH_STAGES` if needed

## Adding New Providers

1. Create provider in `models/providers/`
2. Inherit from `BaseProvider`
3. Implement `complete()`, `complete_stream()`, `health_check()`
4. Add to `PROVIDER_MAP` in `models/providers/__init__.py`
5. Register in `ModelRouter._initialize_providers()`

## Testing Guidelines

- Write tests for new functionality
- Maintain >90% coverage for critical paths
- Use mocks for external services
- Run `pytest tests/ -v --cov` before submitting

## Code Style

- Follow PEP 8
- Use type hints everywhere
- Run `ruff check .` and `mypy .` before committing
- Keep functions small and focused

## Commit Messages

Use conventional commits:
- `feat: add new agent for X`
- `fix: resolve issue with Y`
- `docs: update README`
- `refactor: simplify Z`

## Pull Request Process

1. Ensure all tests pass
2. Update documentation if needed
3. Add entry to CHANGELOG.md
4. Request review from maintainers
5. Address feedback promptly

## Reporting Issues

Use GitHub Issues with:
- Clear title and description
- Steps to reproduce
- Expected vs actual behavior
- Environment details (OS, Python version)
- Relevant logs/error messages

## Security

Report security vulnerabilities privately to the maintainers. Do not open public issues for security concerns.

## License

By contributing, you agree that your contributions will be licensed under the MIT License.