# Build/introspection image for MCP directories such as Glama.
# The server drives Windows apps (Win32, UI Automation), so it only WORKS on Windows 10/11.
# In this Linux image it starts in introspection mode: `initialize` and `tools/list` return the real
# tools and schemas, and every tool call returns a clear "Windows 10/11 only" error.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install .

ENTRYPOINT ["windows-computer-use-mcp"]
