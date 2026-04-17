# Dockerfile for VEIL smoke-testing on a clean Ubuntu.
#
# What this proves:
#   1. All Python imports resolve on a fresh system
#   2. The SKILL.md YAML frontmatter parses
#   3. `hermes chat --toolsets skills -q ...` can see the skill
#   4. Every veil.py subcommand works end-to-end
#   5. The privacy guarantee holds: after a seal, plaintext is not in MEMORY.md
#
# What this does NOT prove (by design):
#   - Whether the LLM actually triggers the skill on natural language.
#     That requires a real API key and human judgement. See trigger_test.md.

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    PYTHONUNBUFFERED=1

# Hermes installer needs: curl, python3, pip, node, ripgrep, ffmpeg, git.
# The official installer handles most of this, but we pre-install the basics
# so the image is deterministic.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl ca-certificates git \
        python3 python3-pip python3-venv \
        nodejs npm \
        ripgrep ffmpeg \
        sudo bash-completion \
    && rm -rf /var/lib/apt/lists/*

# A non-root user, because Hermes warns when run as root and the test should
# mirror real usage.
RUN useradd -m -s /bin/bash tester && \
    echo "tester ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/tester

USER tester
WORKDIR /home/tester

# Install Hermes Agent via the official installer.
# If the install script URL ever changes, this is the first line to update.
RUN curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash

# Hermes installs itself under ~/.local/bin or ~/.hermes/bin depending on version.
# Make sure both are on PATH for all subsequent layers and the final shell.
ENV PATH="/home/tester/.local/bin:/home/tester/.hermes/bin:${PATH}"

# VEIL runtime deps. --break-system-packages is required on Ubuntu 24.04's
# externally-managed Python; in a container this is fine.
RUN pip install --user --break-system-packages \
        pynacl pytest keyring

# The VEIL skill itself is copied in from the build context.
# Expected layout of the build context:
#   .
#   ├── Dockerfile
#   ├── smoke_test.sh
#   └── veil/            <-- the skill directory (unzip of hermes-veil.zip)
#       ├── SKILL.md
#       ├── scripts/
#       ├── tests/
#       └── ...
COPY --chown=tester:tester veil /home/tester/.hermes/skills/security/veil
COPY --chown=tester:tester smoke_test.sh /home/tester/smoke_test.sh

RUN chmod +x /home/tester/smoke_test.sh

# Default command runs the automated smoke test.
# For interactive trigger testing, override:  docker run -it ... bash
CMD ["/home/tester/smoke_test.sh"]
